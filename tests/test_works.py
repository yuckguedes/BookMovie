import pytest


def test_index_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"BookMovie" in res.data


# ------------------------------------------------------------------ catálogo

def test_create_and_get_movie(client, make_work):
    res = make_work(synopsis="  Neo descobre a verdade. ", in_theaters=True)
    assert res.status_code == 201
    body = res.get_json()
    assert body["kind"] == "movie"
    assert body["synopsis"] == "Neo descobre a verdade."
    assert body["in_theaters"] is True
    assert body["avg_rating"] is None
    assert body["my_status"] is None
    assert client.get(f"/works/{body['id']}").get_json()["title"] == "Matrix"


def test_create_book_with_optional_fields_empty(make_work):
    res = make_work(kind="book", title="Dom Casmurro", creator="Machado de Assis", year=None, genre="", pages=256)
    assert res.status_code == 201
    body = res.get_json()
    assert (body["kind"], body["year"], body["genre"], body["pages"]) == ("book", None, None, 256)


def test_kind_rules(make_work):
    # Livro nunca fica "em cartaz"; filme não tem páginas
    assert make_work(kind="book", in_theaters=True).get_json()["in_theaters"] is False
    assert make_work(kind="movie", pages=100).get_json()["pages"] is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"kind": "serie"},
        {"year": "abc"},
        {"year": 9999},
        {"year": True},
        {"title": "   "},
        {"creator": ""},
        {"title": "x" * 201},
        {"cover_url": "javascript:alert(1)"},
        {"in_theaters": "sim"},
        {"pages": 0},
        {"pages": "100"},
        {"synopsis": "x" * 2001},
    ],
)
def test_create_validation(make_work, overrides):
    res = make_work(**overrides)
    assert res.status_code == 400
    assert res.get_json()["error"] == "Bad Request"


def test_create_missing_field(client, logged_in):
    assert client.post("/works", json={"title": "A", "creator": "B"}).status_code == 400


def test_create_malformed_json(client, logged_in):
    res = client.post("/works", data="{oops", content_type="application/json")
    assert res.status_code == 400
    assert "message" in res.get_json()


def test_create_without_json_content_type(client, logged_in):
    assert client.post("/works", data="x", content_type="text/plain").status_code == 400


def test_catalog_writes_require_login(client):
    payload = {"kind": "movie", "title": "A", "creator": "B"}
    for res in (
        client.post("/works", json=payload),
        client.put("/works/1", json=payload),
        client.patch("/works/1", json={"title": "X"}),
        client.delete("/works/1"),
        client.post("/works/import", json={"source": "openlibrary", "external_id": "/works/OL1W"}),
    ):
        assert res.status_code == 401
        assert res.get_json()["error"] == "Unauthorized"


def test_not_found(client, logged_in):
    for method in (client.get, client.delete):
        res = method("/works/999")
        assert res.status_code == 404
        assert res.get_json()["error"] == "Not Found"
    assert client.patch("/works/999", json={"title": "x"}).status_code == 404
    assert client.put("/me/works/999", json={"status": "done"}).status_code == 404


def test_method_not_allowed_is_json(client):
    res = client.put("/works")
    assert res.status_code == 405
    assert res.get_json()["error"] == "Method Not Allowed"


def test_patch_and_put(client, make_work):
    wid = make_work(in_theaters=True, synopsis="s").get_json()["id"]
    body = client.patch(f"/works/{wid}", json={"title": "Matrix 2"}).get_json()
    assert body["title"] == "Matrix 2"
    assert body["in_theaters"] is True

    # Trocar o tipo para livro desliga "em cartaz"
    assert client.patch(f"/works/{wid}", json={"kind": "book"}).get_json()["in_theaters"] is False

    res = client.put(f"/works/{wid}", json={"kind": "movie", "title": "Novo", "creator": "D"})
    body = res.get_json()
    assert res.status_code == 200
    assert (body["title"], body["year"], body["synopsis"], body["genre"]) == ("Novo", None, None, None)
    assert client.put(f"/works/{wid}", json={"title": "só isso"}).status_code == 400


def test_delete_removes_entries(client, make_work):
    wid = make_work().get_json()["id"]
    client.put(f"/me/works/{wid}", json={"rating": 8})
    assert client.delete(f"/works/{wid}").status_code == 200
    assert client.get(f"/works/{wid}").status_code == 404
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
    assert client.post("/auth/login", json={"username": "bia", "password": "123456"}).status_code == 200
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
        assert User.query.filter_by(username="dani").one().password_hash != "minhasenha"


# ------------------------------------------------------------------ lista e notas

def test_entries_require_login(client):
    assert client.put("/me/works/1", json={"status": "done"}).status_code == 401
    assert client.get("/me/stats").status_code == 401
    assert client.get("/works?mine=1").status_code == 401
    assert client.get("/works?status=done").status_code == 401


def test_set_status_and_rating(client, make_work):
    wid = make_work().get_json()["id"]

    body = client.put(f"/me/works/{wid}", json={"status": "want"}).get_json()
    assert (body["my_status"], body["my_rating"]) == ("want", None)

    body = client.put(f"/me/works/{wid}", json={"status": "done", "rating": 8.5}).get_json()
    assert (body["my_status"], body["my_rating"], body["avg_rating"]) == ("done", 8.5, 8.5)

    body = client.put(f"/me/works/{wid}", json={"rating": None}).get_json()
    assert body["my_rating"] is None
    assert body["my_status"] == "done"

    assert client.delete(f"/me/works/{wid}").get_json()["my_status"] is None


def test_rating_without_status_marks_done(client, make_work):
    wid = make_work().get_json()["id"]
    assert client.put(f"/me/works/{wid}", json={"rating": 7}).get_json()["my_status"] == "done"


@pytest.mark.parametrize("payload", [{}, {"status": "watched"}, {"rating": 11}, {"rating": "dez"}, {"rating": True}])
def test_entry_validation(client, make_work, payload):
    wid = make_work().get_json()["id"]
    assert client.put(f"/me/works/{wid}", json=payload).status_code == 400


def test_entries_are_per_user(client, make_work, register):
    wid = make_work().get_json()["id"]
    client.put(f"/me/works/{wid}", json={"rating": 10})
    client.post("/auth/logout")

    register("outro")
    body = client.get(f"/works/{wid}").get_json()
    assert body["my_rating"] is None
    assert body["avg_rating"] == 10.0
    client.put(f"/me/works/{wid}", json={"rating": 6})
    body = client.get(f"/works/{wid}").get_json()
    assert (body["my_rating"], body["avg_rating"], body["ratings_count"]) == (6.0, 8.0, 2)


# ------------------------------------------------------------------ listagem

@pytest.fixture
def catalog(client, make_work):
    ids = {}
    for kind, title, creator, year, genre, theaters in [
        ("movie", "Alien", "Ridley Scott", 1979, "Horror", False),
        ("movie", "Blade Runner", "Ridley Scott", 1982, "Sci-Fi", False),
        ("movie", "Dune", "Villeneuve", 2021, "Sci-Fi", True),
        ("book", "Duna", "Frank Herbert", 1965, "Sci-Fi", False),
        ("book", "Dom Casmurro", "Machado de Assis", 1899, None, False),
    ]:
        ids[title] = make_work(
            kind=kind, title=title, creator=creator, year=year, genre=genre, in_theaters=theaters
        ).get_json()["id"]
    client.put(f"/me/works/{ids['Alien']}", json={"rating": 9})
    client.put(f"/me/works/{ids['Blade Runner']}", json={"rating": 8})
    client.put(f"/me/works/{ids['Dune']}", json={"status": "in_progress"})
    client.put(f"/me/works/{ids['Duna']}", json={"rating": 10})
    client.put(f"/me/works/{ids['Dom Casmurro']}", json={"status": "want"})
    return ids


def titles(res):
    body = res.get_json()
    items = body["items"] if isinstance(body, dict) else body
    return [w["title"] for w in items]


def test_filters(client, catalog):
    assert titles(client.get("/works?kind=movie&genre=sci")) == ["Blade Runner", "Dune"]
    assert titles(client.get("/works?genre=sci")) == ["Blade Runner", "Dune", "Duna"]
    assert titles(client.get("/works?kind=book")) == ["Duna", "Dom Casmurro"]
    assert titles(client.get("/works?year=1899")) == ["Dom Casmurro"]
    assert titles(client.get("/works?q=ridley")) == ["Alien", "Blade Runner"]
    assert titles(client.get("/works?q=machado")) == ["Dom Casmurro"]
    assert titles(client.get("/works?in_theaters=1")) == ["Dune"]
    assert client.get("/works?kind=serie").status_code == 400


def test_my_list_filters(client, catalog):
    assert titles(client.get("/works?status=done")) == ["Alien", "Blade Runner", "Duna"]
    assert titles(client.get("/works?status=done&kind=book")) == ["Duna"]
    assert titles(client.get("/works?status=in_progress")) == ["Dune"]
    assert titles(client.get("/works?mine=1&kind=book")) == ["Duna", "Dom Casmurro"]
    assert client.get("/works?status=bogus").status_code == 400


def test_sorting(client, catalog):
    assert titles(client.get("/works?kind=movie&sort=year&order=desc")) == ["Dune", "Blade Runner", "Alien"]
    assert titles(client.get("/works?sort=title&order=desc"))[0] == "Dune"
    # Obras sem nota vão para o fim
    assert titles(client.get("/works?sort=rating&order=desc"))[:3] == ["Duna", "Alien", "Blade Runner"]
    assert client.get("/works?sort=bogus").status_code == 400
    assert client.get("/works?order=sideways").status_code == 400


def test_pagination(client, catalog):
    body = client.get("/works?page=2&per_page=3").get_json()
    assert body["total"] == 5
    assert body["page"] == 2
    assert [w["title"] for w in body["items"]] == ["Duna", "Dom Casmurro"]
    assert isinstance(client.get("/works").get_json(), list)
    assert client.get("/works?page=0").status_code == 400
    assert client.get("/works?per_page=1000").status_code == 400


def test_stats(client, catalog):
    body = client.get("/works/stats").get_json()
    assert body["total"] == 5
    assert body["by_kind"] == {"movie": 3, "book": 2}
    assert body["in_theaters"] == 1
    assert body["by_genre"] == {"Horror": 1, "Sci-Fi": 3}
    assert body["average_rating"] == 9.0
    assert body["ratings_count"] == 3

    books = client.get("/works/stats?kind=book").get_json()
    assert (books["total"], books["by_genre"], books["average_rating"]) == (2, {"Sci-Fi": 1}, 10.0)

    mine = client.get("/me/stats").get_json()
    assert mine["by_status"] == {"want": 1, "in_progress": 1, "done": 3}
    assert mine["by_kind"]["book"] == {"want": 1, "in_progress": 0, "done": 1}
    assert mine["rated"] == 3
    assert mine["average_rating"] == 9.0

    mine_movies = client.get("/me/stats?kind=movie").get_json()
    assert mine_movies["by_status"] == {"want": 0, "in_progress": 1, "done": 2}
    assert mine_movies["average_rating"] == 8.5


def test_stats_empty(client):
    body = client.get("/works/stats").get_json()
    assert body["total"] == 0
    assert body["average_rating"] is None


def test_seed_is_idempotent(app):
    from seed import SAMPLE_MOVIES, seed_works

    with app.app_context():
        assert seed_works() == len(SAMPLE_MOVIES)
        assert seed_works() == 0
