"""Integração com o TMDB. A rede é simulada: os testes não acessam a internet."""

from datetime import UTC, date, datetime, timedelta

import pytest

from bookmovie.extensions import db
from bookmovie.integrations import tmdb
from bookmovie.models import AppState, Work

FUTURE = f"{date.today().year + 1}-01-07"  # estreia no ano que vem

GENRES = {
    "genres": [{"id": 878, "name": "Ficção científica"}, {"id": 12, "name": "Aventura"}, {"id": 18, "name": "Drama"}]
}

MOVIES = {
    "693134": {
        "id": 693134,
        "title": "Duna: Parte Dois",
        "original_title": "Dune: Part Two",
        "release_date": "2024-02-29",
        "overview": "Paul Atreides se une aos Fremen.",
        "poster_path": "/p2.jpg",
        "backdrop_path": "/b2.jpg",
        "genres": [{"id": 878, "name": "Ficção científica"}],
        "credits": {"crew": [{"job": "Producer", "name": "Fulano"}, {"job": "Director", "name": "Denis Villeneuve"}]},
        "release_dates": {
            "results": [
                {"iso_3166_1": "US", "release_dates": [{"type": 3, "release_date": "2024-03-01T00:00:00.000Z"}]},
                {
                    "iso_3166_1": "BR",
                    "release_dates": [
                        {"type": 1, "release_date": "2024-02-15T00:00:00.000Z"},
                        {"type": 3, "release_date": "2024-02-29T00:00:00.000Z"},
                    ],
                },
            ]
        },
    },
    "1000": {
        "id": 1000,
        "title": "Filme Novo",
        "original_title": "New Movie",
        "release_date": "2026-12-01",
        "overview": "",
        "poster_path": None,
        "backdrop_path": None,
        "genres": [],
        "credits": {"crew": []},
    },
    # Próximas estreias: uma futura e uma cuja data já passou
    "2000": {
        "id": 2000,
        "title": "Estreia Futura",
        "release_date": FUTURE,
        "genres": [{"id": 18, "name": "Drama"}],
        "credits": {"crew": [{"job": "Director", "name": "Ana Lima"}]},
        "release_dates": {
            "results": [{"iso_3166_1": "BR", "release_dates": [{"type": 3, "release_date": f"{FUTURE}T00:00:00.000Z"}]}]
        },
    },
    "2001": {
        "id": 2001,
        "title": "Já Estreou",
        "release_date": "2000-01-01",
        "genres": [],
        "credits": {"crew": [{"job": "Director", "name": "Beto"}]},
    },
}
NOW_PLAYING = ["693134", "1000"]
UPCOMING = ["2000", "2001", "1000"]  # "1000" também está em cartaz: não conta como "em breve"
EXTRAS = {
    "runtime": 166,
    "credits": {
        "cast": [
            {"name": "Timothée Chalamet", "character": "Paul Atreides", "profile_path": "/tc.jpg"},
            {"name": "Zendaya", "character": "Chani", "profile_path": None},
        ]
    },
    "videos": {
        "results": [
            {"type": "Featurette", "site": "YouTube", "iso_639_1": "pt", "key": "feat"},
            {"type": "Trailer", "site": "Vimeo", "iso_639_1": "pt", "key": "vimeo"},
            {"type": "Trailer", "site": "YouTube", "iso_639_1": "en", "key": "trailer-en"},
            {"type": "Trailer", "site": "YouTube", "iso_639_1": "pt", "key": "trailer-pt"},
        ]
    },
}


@pytest.fixture
def fake_tmdb(monkeypatch):
    calls = []

    def fake_fetch(path, params=None):
        calls.append(path)
        if path == "/genre/movie/list":
            return GENRES
        if path == "/search/movie":
            return {
                "results": [
                    {
                        "id": 693134,
                        "title": "Duna: Parte Dois",
                        "original_title": "Dune: Part Two",
                        "release_date": "2024-02-29",
                        "genre_ids": [878, 12],
                        "poster_path": "/p2.jpg",
                        "backdrop_path": "/b2.jpg",
                        "overview": "Paul Atreides se une aos Fremen.",
                    },
                    {"id": 5, "title": "", "release_date": ""},  # sem título: fica de fora
                ]
            }
        if path == "/movie/now_playing":
            return {"results": [{"id": int(i)} for i in NOW_PLAYING]}
        if path == "/movie/upcoming":
            return {"results": [{"id": int(i)} for i in UPCOMING]}
        if path.startswith("/movie/") and "videos" in (params or {}).get("append_to_response", ""):
            return EXTRAS
        if path.startswith("/movie/"):
            movie_id = path.split("/")[-1]
            if movie_id in MOVIES:
                return MOVIES[movie_id]
            raise tmdb.TMDBError("TMDB respondeu 404", status=404)
        raise AssertionError(f"rota inesperada: {path}")

    monkeypatch.setattr(tmdb, "fetch_json", fake_fetch)
    return calls


def test_get_movie_normalizes_details(app, fake_tmdb):
    with app.app_context():
        movie = tmdb.get_movie("693134")
        assert movie["title"] == "Duna: Parte Dois"
        assert movie["creator"] == "Denis Villeneuve"
        assert movie["year"] == 2024
        assert movie["genre"] == "Ficção Científica"
        assert movie["cover_url"] == "https://image.tmdb.org/t/p/w500/p2.jpg"
        assert movie["backdrop_url"] == "https://image.tmdb.org/t/p/w1280/b2.jpg"
        assert movie["release_date"] == "2024-02-29"  # estreia nos cinemas do Brasil (tipo 3)

        empty = tmdb.get_movie("1000")
        assert (empty["creator"], empty["genre"], empty["synopsis"], empty["cover_url"]) == (
            "Direção desconhecida",
            None,
            None,
            None,
        )
        assert empty["release_date"] == "2026-12-01"  # sem data do Brasil: usa a original
        assert tmdb.get_movie("999") is None
        assert tmdb.get_movie("abc") is None


def test_config_endpoint(client):
    body = client.get("/api/config").get_json()
    assert body == {"tmdb_enabled": True, "now_playing_synced_at": None, "trending_books_synced_at": None}


def test_search_movies(client, fake_tmdb):
    res = client.get("/api/search/movies?q=duna")
    assert res.status_code == 200
    results = res.get_json()["results"]
    assert [r["title"] for r in results] == ["Duna: Parte Dois"]
    assert results[0]["genre"] == "Ficção Científica"
    assert results[0]["original_title"] == "Dune: Part Two"
    assert results[0]["in_catalog_id"] is None
    assert client.get("/api/search/movies?q=d").status_code == 400


def test_search_movies_without_token(app, client):
    app.config["TMDB_READ_TOKEN"] = None
    res = client.get("/api/search/movies?q=duna")
    assert res.status_code == 503
    assert ".env" in res.get_json()["message"]
    assert client.get("/api/config").get_json()["tmdb_enabled"] is False


def test_search_movies_when_tmdb_is_down(client, monkeypatch):
    def boom(*args, **kwargs):
        raise tmdb.TMDBError("timeout")

    monkeypatch.setattr(tmdb, "fetch_json", boom)
    res = client.get("/api/search/movies?q=duna")
    assert res.status_code == 502
    assert "TMDB" in res.get_json()["message"]


def test_import_movie_once(client, logged_in, fake_tmdb):
    payload = {"source": "tmdb", "external_id": "693134"}
    res = client.post("/api/works/import", json=payload)
    assert res.status_code == 201
    movie = res.get_json()
    assert (movie["kind"], movie["creator"], movie["source"]) == ("movie", "Denis Villeneuve", "tmdb")
    assert movie["backdrop_url"].endswith("/b2.jpg")

    again = client.post("/api/works/import", json=payload)
    assert (again.status_code, again.get_json()["id"]) == (200, movie["id"])
    assert client.get("/api/search/movies?q=duna").get_json()["results"][0]["in_catalog_id"] == movie["id"]


def test_import_enriches_matching_manual_movie(client, make_work, fake_tmdb):
    """Um filme cadastrado à mão (mesmo ano e diretor) é completado pelo TMDB, sem duplicar."""
    manual = make_work(title="Duna 2", creator="Denis Villeneuve", year=2024, genre=None).get_json()
    client.put(f"/api/me/works/{manual['id']}", json={"rating": 9})

    movie = client.post("/api/works/import", json={"source": "tmdb", "external_id": "693134"}).get_json()
    assert movie["id"] == manual["id"]
    assert movie["title"] == "Duna: Parte Dois"
    assert movie["my_rating"] == 9.0
    assert client.get("/api/works/stats").get_json()["total"] == 1


@pytest.mark.parametrize("external_id,status", [("abc", 404), ("999", 404), ("1" * 11, 404)])
def test_import_movie_errors(client, logged_in, fake_tmdb, external_id, status):
    assert client.post("/api/works/import", json={"source": "tmdb", "external_id": external_id}).status_code == status


def test_sync_now_playing(app, client, make_work, fake_tmdb):
    # Um filme de exemplo marcado como "em cartaz" que não está mais nos cinemas
    old = make_work(title="Antigo", creator="X", year=2020, in_theaters=True).get_json()
    client.post("/api/auth/logout")

    res = client.post("/api/sync/cinemas", json={})
    body = res.get_json()
    assert res.status_code == 200
    assert (body["updated"], body["count"], body["coming_soon"], body["added"]) == (True, 2, 1, 4)

    playing = client.get("/api/works?in_theaters=1").get_json()
    assert sorted(w["title"] for w in playing) == ["Duna: Parte Dois", "Filme Novo"]
    soon = client.get("/api/works?coming_soon=1").get_json()
    assert [(w["title"], w["release_date"]) for w in soon] == [("Estreia Futura", FUTURE)]
    released = client.get("/api/works?kind=movie&released=1").get_json()
    assert "Estreia Futura" not in [w["title"] for w in released]
    assert client.get(f"/api/works/{old['id']}").get_json()["in_theaters"] is False
    assert client.get("/api/config").get_json()["now_playing_synced_at"] == body["synced_at"]

    # Logo depois, não consulta o TMDB de novo
    calls_before = len(fake_tmdb)
    again = client.post("/api/sync/cinemas", json={}).get_json()
    assert (again["updated"], again["reason"]) == (False, "fresh")
    assert len(fake_tmdb) == calls_before


def test_sync_runs_again_when_stale(app, client, fake_tmdb):
    with app.app_context():
        AppState.set("now_playing_synced_at", (datetime.now(UTC) - timedelta(hours=13)).isoformat())
        db.session.commit()
    assert client.post("/api/sync/cinemas", json={}).get_json()["updated"] is True


def test_sync_force_requires_login(client, register, fake_tmdb):
    assert client.post("/api/sync/cinemas", json={"force": True}).status_code == 401
    register()
    client.post("/api/sync/cinemas", json={})
    res = client.post("/api/sync/cinemas", json={"force": True})
    assert res.get_json()["updated"] is True
    assert res.get_json()["added"] == 0  # já estavam no catálogo


def test_sync_without_token(app, client):
    app.config["TMDB_READ_TOKEN"] = None
    body = client.post("/api/sync/cinemas", json={}).get_json()
    assert body == {"updated": False, "reason": "tmdb_disabled"}


def test_sync_skips_movies_that_fail(app, client, fake_tmdb, monkeypatch):
    monkeypatch.setattr(tmdb, "now_playing", lambda pages=1: ["693134", "999"])
    monkeypatch.setattr(tmdb, "upcoming", lambda pages=1: [])
    body = client.post("/api/sync/cinemas", json={}).get_json()
    assert (body["count"], body["added"]) == (1, 1)
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(Work.id))).scalar_one() == 1


def test_sync_fills_missing_release_date_of_existing_movies(app, client, logged_in, fake_tmdb):
    client.post("/api/works/import", json={"source": "tmdb", "external_id": "693134"})
    with app.app_context():
        work = db.session.execute(db.select(Work).where(Work.external_id == "693134")).scalar_one()
        work.release_date = None  # como os importados antes desta versão
        db.session.commit()
    client.post("/api/sync/cinemas", json={})
    movie = client.get("/api/works?in_theaters=1&sort=title").get_json()[0]
    assert movie["release_date"] == "2024-02-29"


def test_movie_extras(client, logged_in, fake_tmdb):
    wid = client.post("/api/works/import", json={"source": "tmdb", "external_id": "693134"}).get_json()["id"]
    tmdb.extras_cache.clear()
    extras = client.get(f"/api/works/{wid}/extras").get_json()
    assert extras["runtime"] == 166
    assert extras["cast"][0] == {
        "name": "Timothée Chalamet",
        "character": "Paul Atreides",
        "photo_url": "https://image.tmdb.org/t/p/w185/tc.jpg",
    }
    assert extras["cast"][1]["photo_url"] is None
    assert extras["trailer"]["key"] == "trailer-pt"  # trailer em português tem prioridade

    # Segunda vez vem da memória, sem consultar o TMDB
    calls = len(fake_tmdb)
    client.get(f"/api/works/{wid}/extras")
    assert len(fake_tmdb) == calls


def test_pick_trailer_fallbacks():
    assert tmdb.pick_trailer([{"type": "Teaser", "site": "YouTube", "iso_639_1": "en", "key": "t"}])["key"] == "t"
    assert tmdb.pick_trailer([{"type": "Clip", "site": "YouTube", "key": "c"}]) is None


def test_extras_for_manual_work_is_empty(client, make_work):
    wid = make_work().get_json()["id"]
    assert client.get(f"/api/works/{wid}/extras").get_json() == {}
    assert client.get("/api/works/999/extras").status_code == 404
