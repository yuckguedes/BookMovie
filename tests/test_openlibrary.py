"""Integração com o Open Library. A rede é simulada: os testes não acessam a internet."""

import pytest

from bookmovie.integrations import openlibrary

DOM_CASMURRO = {
    "key": "/works/OL1003040W",
    "title": "Dom Casmurro",
    "author_name": ["Machado de Assis"],
    "first_publish_year": 1899,
    "cover_i": 647501,
    "number_of_pages_median": 269,
    "subject": ["Religious", "Fiction", "History and criticism", "Brazilian literature"],
}
WORK_JSON = {
    "description": {
        "type": "/type/text",
        "value": "**Dom Casmurro** narra a vida de [Bentinho](https://x.org).\n\n----------\nFonte",
    }
}


@pytest.fixture
def fake_ol(monkeypatch):
    calls = []

    def fake_fetch(path, params=None, timeout=None):
        calls.append((path, params))
        if path == "/search.json":
            q = params["q"]
            if q == "key:/works/OL1003040W" or "casmurro" in q.lower():
                return {"docs": [DOM_CASMURRO, {"key": "/authors/OL1A", "title": "não é obra"}]}
            return {"docs": []}
        if path == "/works/OL1003040W.json":
            return WORK_JSON
        if path == "/trending/weekly.json":
            return {
                "works": [
                    {
                        "key": "/works/OL1W",
                        "title": "Atomic Habits",
                        "author_name": ["James Clear"],
                        "first_publish_year": 2016,
                        "cover_i": 1,
                    },
                    {"key": "/works/OL1003040W", "title": "Dom Casmurro", "author_name": ["Machado de Assis"]},
                    {"key": "/authors/OL9A", "title": "não é obra"},
                ]
            }
        if path == "/works/OL1W.json":
            return {"description": "Small habits.", "subjects": ["Self-help", "Habits"]}
        raise openlibrary.OpenLibraryError("404")

    monkeypatch.setattr(openlibrary, "fetch_json", fake_fetch)
    return calls


def test_guess_genre_uses_subject_order_and_skips_criticism():
    assert openlibrary.guess_genre(["History and criticism", "Fiction"]) == "Ficção"
    assert openlibrary.guess_genre(["Science fiction", "Fiction"]) == "Ficção Científica"
    assert openlibrary.guess_genre(["Accessible book", "Fantasy fiction"]) == "Fantasia"
    assert openlibrary.guess_genre(["Cooking"]) is None
    assert openlibrary.guess_genre(None) is None


def test_clean_description():
    text = openlibrary.clean_description(WORK_JSON["description"])
    assert text == "Dom Casmurro narra a vida de Bentinho."
    assert openlibrary.clean_description(None) is None
    long = openlibrary.clean_description("palavra " * 500, limit=100)
    assert len(long) <= 100 and long.endswith("…")


def test_normalize_doc():
    book = openlibrary.normalize_doc(DOM_CASMURRO)
    assert book == {
        "kind": "book",
        "source": "openlibrary",
        "external_id": "/works/OL1003040W",
        "title": "Dom Casmurro",
        "creator": "Machado de Assis",
        "year": 1899,
        "genre": "Ficção",
        "pages": 269,
        "cover_url": "https://covers.openlibrary.org/b/id/647501-L.jpg",
    }
    assert openlibrary.normalize_doc({"key": "/works/OL2W", "title": "X"})["creator"] == "Autor desconhecido"


def test_search_endpoint(client, fake_ol):
    res = client.get("/api/search/books?q=casmurro")
    assert res.status_code == 200
    results = res.get_json()["results"]
    assert [r["title"] for r in results] == ["Dom Casmurro"]  # chaves que não são obras ficam de fora
    assert results[0]["in_catalog_id"] is None
    assert client.get("/api/search/books?q=a").status_code == 400


def test_search_endpoint_when_open_library_is_down(client, monkeypatch):
    def boom(*args, **kwargs):
        raise openlibrary.OpenLibraryError("timeout")

    monkeypatch.setattr(openlibrary, "fetch_json", boom)
    res = client.get("/api/search/books?q=casmurro")
    assert res.status_code == 502
    assert "Open Library" in res.get_json()["message"]


def test_import_creates_book_once(client, logged_in, fake_ol):
    payload = {"source": "openlibrary", "external_id": "/works/OL1003040W"}
    res = client.post("/api/works/import", json=payload)
    assert res.status_code == 201
    book = res.get_json()
    assert (book["kind"], book["title"], book["creator"], book["pages"]) == (
        "book",
        "Dom Casmurro",
        "Machado de Assis",
        269,
    )
    assert book["synopsis"] == "Dom Casmurro narra a vida de Bentinho."
    assert book["source"] == "openlibrary"

    # Importar de novo devolve o mesmo, sem duplicar
    again = client.post("/api/works/import", json=payload)
    assert again.status_code == 200
    assert again.get_json()["id"] == book["id"]
    assert client.get("/api/works/stats").get_json()["by_kind"]["book"] == 1

    # A busca passa a indicar que já está no catálogo
    results = client.get("/api/search/books?q=casmurro").get_json()["results"]
    assert results[0]["in_catalog_id"] == book["id"]


def test_import_without_synopsis_when_work_json_fails(client, logged_in, fake_ol, monkeypatch):
    original = openlibrary.fetch_json

    def no_work_json(path, params=None):
        if path.endswith(".json") and path.startswith("/works/"):
            raise openlibrary.OpenLibraryError("falhou")
        return original(path, params)

    monkeypatch.setattr(openlibrary, "fetch_json", no_work_json)
    res = client.post("/api/works/import", json={"source": "openlibrary", "external_id": "/works/OL1003040W"})
    assert res.status_code == 201
    assert res.get_json()["synopsis"] is None


@pytest.mark.parametrize(
    "payload,status",
    [
        ({"source": "goodreads", "external_id": "/works/OL1W"}, 400),
        ({"source": "openlibrary"}, 400),
        ({"source": "openlibrary", "external_id": "../../etc"}, 404),
        ({"source": "openlibrary", "external_id": "/works/OL999W"}, 404),
    ],
)
def test_import_errors(client, logged_in, fake_ol, payload, status):
    assert client.post("/api/works/import", json=payload).status_code == status


def test_sync_trending_books(app, client, logged_in, fake_ol):
    # Dom Casmurro já está no catálogo: entra no ranking sem duplicar
    client.post("/api/works/import", json={"source": "openlibrary", "external_id": "/works/OL1003040W"})
    body = client.post("/api/sync/trending-books", json={}).get_json()
    assert (body["updated"], body["count"], body["added"]) == (True, 2, 1)

    trending = client.get("/api/works?trending=1&sort=trending_rank").get_json()
    assert [(w["title"], w["trending_rank"]) for w in trending] == [("Atomic Habits", 1), ("Dom Casmurro", 2)]
    assert trending[0]["synopsis"] is None  # o ranking não traz sinopse

    # Logo depois não consulta de novo; com force e login, sim
    assert client.post("/api/sync/trending-books", json={}).get_json()["reason"] == "fresh"
    assert client.post("/api/sync/trending-books", json={"force": True}).get_json()["updated"] is True
    assert client.get("/api/config").get_json()["trending_books_synced_at"] is not None


def test_sync_trending_force_requires_login(client, fake_ol):
    assert client.post("/api/sync/trending-books", json={"force": True}).status_code == 401


def test_book_extras_fill_missing_synopsis_and_genre(client, logged_in, fake_ol):
    client.post("/api/sync/trending-books", json={})
    book = client.get("/api/works?trending=1&sort=trending_rank").get_json()[0]
    extras = client.get(f"/api/works/{book['id']}/extras").get_json()
    assert extras["work"]["synopsis"] == "Small habits."
    assert extras["work"]["genre"] == "Autoajuda"
    # Já completo: não consulta de novo
    assert client.get(f"/api/works/{book['id']}/extras").get_json() == {}
