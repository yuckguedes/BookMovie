"""Catálogo: cadastro, edição, validação, filtros, ordenação, paginação e estatísticas (/api/works)."""

import pytest


def test_create_and_get_movie(client, make_work):
    res = make_work(synopsis="  Neo descobre a verdade. ", in_theaters=True)
    assert res.status_code == 201
    body = res.get_json()
    assert body["kind"] == "movie"
    assert body["synopsis"] == "Neo descobre a verdade."
    assert body["in_theaters"] is True
    assert body["avg_rating"] is None
    assert body["my_status"] is None
    assert client.get(f"/api/works/{body['id']}").get_json()["title"] == "Matrix"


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
    assert client.post("/api/works", json={"title": "A", "creator": "B"}).status_code == 400


def test_create_malformed_json(client, logged_in):
    res = client.post("/api/works", data="{oops", content_type="application/json")
    assert res.status_code == 400
    assert "message" in res.get_json()


def test_create_without_json_content_type(client, logged_in):
    assert client.post("/api/works", data="x", content_type="text/plain").status_code == 400


def test_catalog_writes_require_login(client):
    payload = {"kind": "movie", "title": "A", "creator": "B"}
    for res in (
        client.post("/api/works", json=payload),
        client.put("/api/works/1", json=payload),
        client.patch("/api/works/1", json={"title": "X"}),
        client.delete("/api/works/1"),
        client.post("/api/works/import", json={"source": "openlibrary", "external_id": "/works/OL1W"}),
    ):
        assert res.status_code == 401
        assert res.get_json()["error"] == "Unauthorized"


def test_not_found(client, logged_in):
    for method in (client.get, client.delete):
        res = method("/api/works/999")
        assert res.status_code == 404
        assert res.get_json()["error"] == "Not Found"
    assert client.patch("/api/works/999", json={"title": "x"}).status_code == 404
    assert client.put("/api/me/works/999", json={"status": "done"}).status_code == 404


def test_method_not_allowed_is_json(client):
    res = client.put("/api/works")
    assert res.status_code == 405
    assert res.get_json()["error"] == "Method Not Allowed"


def test_patch_and_put(client, make_work):
    wid = make_work(in_theaters=True, synopsis="s").get_json()["id"]
    body = client.patch(f"/api/works/{wid}", json={"title": "Matrix 2"}).get_json()
    assert body["title"] == "Matrix 2"
    assert body["in_theaters"] is True

    # Trocar o tipo para livro desliga "em cartaz"
    assert client.patch(f"/api/works/{wid}", json={"kind": "book"}).get_json()["in_theaters"] is False

    res = client.put(f"/api/works/{wid}", json={"kind": "movie", "title": "Novo", "creator": "D"})
    body = res.get_json()
    assert res.status_code == 200
    assert (body["title"], body["year"], body["synopsis"], body["genre"]) == ("Novo", None, None, None)
    assert client.put(f"/api/works/{wid}", json={"title": "só isso"}).status_code == 400


def test_delete_removes_entries(client, make_work):
    wid = make_work().get_json()["id"]
    client.put(f"/api/me/works/{wid}", json={"rating": 8})
    assert client.delete(f"/api/works/{wid}").status_code == 200
    assert client.get(f"/api/works/{wid}").status_code == 404
    assert client.get("/api/me/stats").get_json()["rated"] == 0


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
    client.put(f"/api/me/works/{ids['Alien']}", json={"rating": 9})
    client.put(f"/api/me/works/{ids['Blade Runner']}", json={"rating": 8})
    client.put(f"/api/me/works/{ids['Dune']}", json={"status": "in_progress"})
    client.put(f"/api/me/works/{ids['Duna']}", json={"rating": 10})
    client.put(f"/api/me/works/{ids['Dom Casmurro']}", json={"status": "want"})
    return ids


def titles(res):
    body = res.get_json()
    items = body["items"] if isinstance(body, dict) else body
    return [w["title"] for w in items]


def test_filters(client, catalog):
    assert titles(client.get("/api/works?kind=movie&genre=sci")) == ["Blade Runner", "Dune"]
    assert titles(client.get("/api/works?genre=sci")) == ["Blade Runner", "Dune", "Duna"]
    assert titles(client.get("/api/works?kind=book")) == ["Duna", "Dom Casmurro"]
    assert titles(client.get("/api/works?year=1899")) == ["Dom Casmurro"]
    assert titles(client.get("/api/works?q=ridley")) == ["Alien", "Blade Runner"]
    assert titles(client.get("/api/works?q=machado")) == ["Dom Casmurro"]
    assert titles(client.get("/api/works?in_theaters=1")) == ["Dune"]
    assert client.get("/api/works?kind=serie").status_code == 400


def test_my_list_filters(client, catalog):
    assert titles(client.get("/api/works?status=done")) == ["Alien", "Blade Runner", "Duna"]
    assert titles(client.get("/api/works?status=done&kind=book")) == ["Duna"]
    assert titles(client.get("/api/works?status=in_progress")) == ["Dune"]
    assert titles(client.get("/api/works?mine=1&kind=book")) == ["Duna", "Dom Casmurro"]
    assert client.get("/api/works?status=bogus").status_code == 400


def test_sorting(client, catalog):
    assert titles(client.get("/api/works?kind=movie&sort=year&order=desc")) == ["Dune", "Blade Runner", "Alien"]
    assert titles(client.get("/api/works?sort=title&order=desc"))[0] == "Dune"
    # Obras sem nota vão para o fim
    assert titles(client.get("/api/works?sort=rating&order=desc"))[:3] == ["Duna", "Alien", "Blade Runner"]
    assert client.get("/api/works?sort=bogus").status_code == 400
    assert client.get("/api/works?order=sideways").status_code == 400


def test_pagination(client, catalog):
    body = client.get("/api/works?page=2&per_page=3").get_json()
    assert body["total"] == 5
    assert body["page"] == 2
    assert [w["title"] for w in body["items"]] == ["Duna", "Dom Casmurro"]
    assert isinstance(client.get("/api/works").get_json(), list)
    assert client.get("/api/works?page=0").status_code == 400
    assert client.get("/api/works?per_page=1000").status_code == 400


def test_stats(client, catalog):
    body = client.get("/api/works/stats").get_json()
    assert body["total"] == 5
    assert body["by_kind"] == {"movie": 3, "book": 2}
    assert body["in_theaters"] == 1
    assert body["by_genre"] == {"Horror": 1, "Sci-Fi": 3}
    assert body["average_rating"] == 9.0
    assert body["ratings_count"] == 3

    books = client.get("/api/works/stats?kind=book").get_json()
    assert (books["total"], books["by_genre"], books["average_rating"]) == (2, {"Sci-Fi": 1}, 10.0)

    mine = client.get("/api/me/stats").get_json()
    assert mine["by_status"] == {"want": 1, "in_progress": 1, "done": 3}
    assert mine["by_kind"]["book"] == {"want": 1, "in_progress": 0, "done": 1}
    assert mine["rated"] == 3
    assert mine["average_rating"] == 9.0

    mine_movies = client.get("/api/me/stats?kind=movie").get_json()
    assert mine_movies["by_status"] == {"want": 0, "in_progress": 1, "done": 2}
    assert mine_movies["average_rating"] == 8.5


def test_stats_empty(client):
    body = client.get("/api/works/stats").get_json()
    assert body["total"] == 0
    assert body["average_rating"] is None
