"""Comandos de terminal: flask sync-cinemas e flask sync-books."""

from bookmovie.integrations import openlibrary, tmdb

ATOMIC_HABITS = {
    "kind": "book",
    "source": "openlibrary",
    "external_id": "/works/OL1W",
    "title": "Atomic Habits",
    "creator": "James Clear",
    "year": 2016,
    "genre": None,
    "pages": None,
    "cover_url": None,
}


def test_sync_books_command(app, monkeypatch):
    monkeypatch.setattr(openlibrary, "trending", lambda limit=20: [ATOMIC_HABITS])
    result = app.test_cli_runner().invoke(args=["sync-books"])
    assert result.exit_code == 0
    assert "1 livro(s) em alta, 1 novo(s) no catálogo." in result.output


def test_sync_books_command_when_open_library_is_down(app, monkeypatch):
    def boom(limit=20):
        raise openlibrary.OpenLibraryError("timeout")

    monkeypatch.setattr(openlibrary, "trending", boom)
    result = app.test_cli_runner().invoke(args=["sync-books"])
    assert result.exit_code == 1
    assert "Open Library" in result.output


def test_sync_cinemas_command(app, monkeypatch):
    monkeypatch.setattr(tmdb, "now_playing", lambda pages=1: ["1"])
    monkeypatch.setattr(tmdb, "upcoming", lambda pages=1: [])
    monkeypatch.setattr(
        tmdb,
        "get_movie",
        lambda movie_id: {
            "kind": "movie",
            "source": "tmdb",
            "external_id": movie_id,
            "title": "Filme",
            "creator": "Diretora",
            "year": 2026,
            "release_date": "2026-12-01",
        },
    )
    result = app.test_cli_runner().invoke(args=["sync-cinemas"])
    assert result.exit_code == 0
    assert "1 filme(s) em cartaz, 0 estreia(s) em breve, 1 novo(s) no catálogo." in result.output


def test_sync_cinemas_command_without_token(app):
    app.config["TMDB_READ_TOKEN"] = None
    result = app.test_cli_runner().invoke(args=["sync-cinemas"])
    assert result.exit_code == 1
    assert "TMDB_READ_TOKEN" in result.output
