import pytest


def test_index_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"GeFilmes" in res.data


def test_create_and_get(client, make_movie):
    res = make_movie(synopsis="  Neo descobre a verdade. ", in_theaters=True)
    assert res.status_code == 201
    body = res.get_json()
    assert body["synopsis"] == "Neo descobre a verdade."
    assert body["in_theaters"] is True
    assert body["avg_rating"] is None
    assert body["my_status"] is None
    got = client.get(f"/movies/{body['id']}")
    assert got.status_code == 200
    assert got.get_json()["title"] == "Matrix"


@pytest.mark.parametrize(
    "overrides",
    [
        {"year": "abc"},
        {"year": 1500},
        {"year": True},
        {"title": "   "},
        {"title": "x" * 151},
        {"poster_url": "javascript:alert(1)"},
        {"in_theaters": "sim"},
        {"synopsis": "x" * 1001},
    ],
)
def test_create_validation(make_movie, overrides):
    res = make_movie(**overrides)
    assert res.status_code == 400
    assert res.get_json()["error"] == "Bad Request"


def test_create_missing_field(client, logged_in):
    assert client.post("/movies", json={"title": "A"}).status_code == 400


def test_create_malformed_json(client, logged_in):
    res = client.post("/movies", data="{oops", content_type="application/json")
    assert res.status_code == 400
    assert "message" in res.get_json()


def test_create_without_json_content_type(client, logged_in):
    assert client.post("/movies", data="x", content_type="text/plain").status_code == 400


def test_catalog_writes_require_login(client):
    payload = {"title": "A", "director": "B", "year": 2000, "genre": "C"}
    for res in (
        client.post("/movies", json=payload),
        client.put("/movies/1", json=payload),
        client.patch("/movies/1", json={"title": "X"}),
        client.delete("/movies/1"),
    ):
        assert res.status_code == 401
        assert res.get_json()["error"] == "Unauthorized"


def test_not_found(client, logged_in):
    for method in (client.get, client.delete):
        res = method("/movies/999")
        assert res.status_code == 404
        assert res.get_json()["error"] == "Not Found"
    assert client.patch("/movies/999", json={"title": "x"}).status_code == 404
    assert client.put("/me/movies/999", json={"status": "watched"}).status_code == 404


def test_method_not_allowed_is_json(client):
    res = client.put("/movies")
    assert res.status_code == 405
    assert res.get_json()["error"] == "Method Not Allowed"


def test_patch_and_put(client, make_movie):
    mid = make_movie(in_theaters=True, synopsis="s").get_json()["id"]
    body = client.patch(f"/movies/{mid}", json={"title": "Matrix 2"}).get_json()
    assert body["title"] == "Matrix 2"
    assert body["in_theaters"] is True

    res = client.put(f"/movies/{mid}", json={"title": "Novo", "director": "D", "year": 2000, "genre": "Drama"})
    body = res.get_json()
    assert res.status_code == 200
    assert (body["title"], body["in_theaters"], body["synopsis"]) == ("Novo", False, None)
    assert client.put(f"/movies/{mid}", json={"title": "só isso"}).status_code == 400


def test_delete_removes_entries(client, make_movie):
    mid = make_movie().get_json()["id"]
    client.put(f"/me/movies/{mid}", json={"rating": 8})
    assert client.delete(f"/movies/{mid}").status_code == 200
    assert client.get(f"/movies/{mid}").status_code == 404
    assert client.get("/me/stats").get_json()["rated"] == 0


# ------------------------------------------------------------------ autenticação

def test_register_login_logout(client, register):
    res = register("Bia", "123456")
    assert res.status_code == 201
    assert res.get_json()["user"]["username"] == "Bia"
    assert client.get("/auth/me").get_json()["user"]["username"] == "Bia"

    assert client.post("/auth/logout").status_code == 200
    assert client.get("/auth/me").get_json()["user"] is None

    assert client.post("/auth/login", json={"username": "bia", "password": "errada"}).status_code == 401
    res = client.post("/auth/login", json={"username": "bia", "password": "123456"})
    assert res.status_code == 200
    assert client.get("/auth/me").get_json()["user"]["username"] == "Bia"


@pytest.mark.parametrize(
    "username,password",
    [("ab", "123456"), ("com espaço", "123456"), ("valido", "123"), ("x" * 31, "123456")],
)
def test_register_validation(register, username, password):
    assert register(username, password).status_code == 400


def test_register_duplicate_case_insensitive(register):
    assert register("Carlos").status_code == 201
    res = register("carlos")
    assert res.status_code == 409
    assert "uso" in res.get_json()["message"]


def test_password_is_hashed(app, register):
    from models import User

    register("dani", "minhasenha")
    with app.app_context():
        user = User.query.filter_by(username="dani").one()
        assert user.password_hash != "minhasenha"


# ------------------------------------------------------------------ lista e notas

def test_entries_require_login(client):
    assert client.put("/me/movies/1", json={"status": "watched"}).status_code == 401
    assert client.get("/me/stats").status_code == 401
    assert client.get("/movies?mine=1").status_code == 401
    assert client.get("/movies?status=watched").status_code == 401


def test_set_status_and_rating(client, make_movie):
    mid = make_movie().get_json()["id"]

    body = client.put(f"/me/movies/{mid}", json={"status": "plan_to_watch"}).get_json()
    assert (body["my_status"], body["my_rating"]) == ("plan_to_watch", None)

    body = client.put(f"/me/movies/{mid}", json={"status": "watched", "rating": 8.5}).get_json()
    assert (body["my_status"], body["my_rating"], body["avg_rating"]) == ("watched", 8.5, 8.5)

    body = client.put(f"/me/movies/{mid}", json={"rating": None}).get_json()
    assert body["my_rating"] is None
    assert body["my_status"] == "watched"

    body = client.delete(f"/me/movies/{mid}").get_json()
    assert body["my_status"] is None


def test_rating_without_status_marks_watched(client, make_movie):
    mid = make_movie().get_json()["id"]
    body = client.put(f"/me/movies/{mid}", json={"rating": 7}).get_json()
    assert body["my_status"] == "watched"


@pytest.mark.parametrize("payload", [{}, {"status": "x"}, {"rating": 11}, {"rating": "dez"}, {"rating": True}])
def test_entry_validation(client, make_movie, payload):
    mid = make_movie().get_json()["id"]
    assert client.put(f"/me/movies/{mid}", json=payload).status_code == 400


def test_entries_are_per_user(client, make_movie, register):
    mid = make_movie().get_json()["id"]
    client.put(f"/me/movies/{mid}", json={"rating": 10})
    client.post("/auth/logout")

    register("outro")
    body = client.get(f"/movies/{mid}").get_json()
    assert body["my_rating"] is None
    assert body["avg_rating"] == 10.0
    client.put(f"/me/movies/{mid}", json={"rating": 6})
    body = client.get(f"/movies/{mid}").get_json()
    assert (body["my_rating"], body["avg_rating"], body["ratings_count"]) == (6.0, 8.0, 2)


# ------------------------------------------------------------------ listagem

@pytest.fixture
def catalog(client, make_movie):
    ids = {}
    for title, director, year, genre, theaters in [
        ("Alien", "Ridley Scott", 1979, "Horror", False),
        ("Blade Runner", "Ridley Scott", 1982, "Sci-Fi", False),
        ("Casablanca", "Curtiz", 1942, "Drama", False),
        ("Dune", "Villeneuve", 2021, "Sci-Fi", True),
    ]:
        ids[title] = make_movie(
            title=title, director=director, year=year, genre=genre, in_theaters=theaters
        ).get_json()["id"]
    client.put(f"/me/movies/{ids['Alien']}", json={"rating": 9})
    client.put(f"/me/movies/{ids['Blade Runner']}", json={"rating": 8})
    client.put(f"/me/movies/{ids['Dune']}", json={"status": "watching"})
    return ids


def titles(res):
    body = res.get_json()
    items = body["items"] if isinstance(body, dict) else body
    return [m["title"] for m in items]


def test_filters(client, catalog):
    assert titles(client.get("/movies?genre=sci")) == ["Blade Runner", "Dune"]
    assert titles(client.get("/movies?year=1942")) == ["Casablanca"]
    assert titles(client.get("/movies?q=ridley")) == ["Alien", "Blade Runner"]
    assert titles(client.get("/movies?q=dun")) == ["Dune"]
    assert titles(client.get("/movies?in_theaters=1")) == ["Dune"]


def test_my_list_filters(client, catalog):
    assert titles(client.get("/movies?status=watched")) == ["Alien", "Blade Runner"]
    assert titles(client.get("/movies?status=watching")) == ["Dune"]
    assert titles(client.get("/movies?mine=1")) == ["Alien", "Blade Runner", "Dune"]
    assert client.get("/movies?status=bogus").status_code == 400


def test_sorting(client, catalog):
    assert titles(client.get("/movies?sort=year&order=desc")) == ["Dune", "Blade Runner", "Alien", "Casablanca"]
    assert titles(client.get("/movies?sort=title&order=desc"))[0] == "Dune"
    # Filmes sem nota vão para o fim
    assert titles(client.get("/movies?sort=rating&order=desc"))[:2] == ["Alien", "Blade Runner"]
    assert client.get("/movies?sort=bogus").status_code == 400
    assert client.get("/movies?order=sideways").status_code == 400


def test_pagination(client, catalog):
    body = client.get("/movies?page=2&per_page=3").get_json()
    assert body["total"] == 4
    assert body["page"] == 2
    assert [m["title"] for m in body["items"]] == ["Dune"]
    assert isinstance(client.get("/movies").get_json(), list)
    assert client.get("/movies?page=0").status_code == 400
    assert client.get("/movies?per_page=1000").status_code == 400


def test_stats(client, catalog):
    body = client.get("/movies/stats").get_json()
    assert body["total"] == 4
    assert body["in_theaters"] == 1
    assert body["by_genre"]["Sci-Fi"] == 2
    assert body["average_rating"] == 8.5
    assert body["ratings_count"] == 2

    mine = client.get("/me/stats").get_json()
    assert mine["by_status"] == {"plan_to_watch": 0, "watching": 1, "watched": 2}
    assert mine["rated"] == 2
    assert mine["average_rating"] == 8.5


def test_stats_empty(client):
    body = client.get("/movies/stats").get_json()
    assert body["total"] == 0
    assert body["average_rating"] is None


def test_seed_is_idempotent(app):
    from seed import SAMPLE_MOVIES, seed_movies

    with app.app_context():
        assert seed_movies() == len(SAMPLE_MOVIES)
        assert seed_movies() == 0
