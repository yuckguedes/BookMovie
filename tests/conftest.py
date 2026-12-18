import pytest
from sqlalchemy.pool import StaticPool

from bookmovie import create_app
from bookmovie.extensions import db
from bookmovie.integrations import openlibrary, tmdb


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Nenhum teste acessa a internet: cada teste que precisa de uma fonte externa a simula."""

    def blocked(*args, **kwargs):
        raise AssertionError("Teste tentou acessar a rede; simule a resposta com monkeypatch.")

    monkeypatch.setattr(openlibrary, "fetch_json", blocked)
    monkeypatch.setattr(tmdb, "fetch_json", blocked)
    tmdb.genre_cache.clear()
    tmdb.extras_cache.clear()


@pytest.fixture
def app():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "TMDB_READ_TOKEN": "token-de-teste",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "connect_args": {"check_same_thread": False},
                "poolclass": StaticPool,
            },
        }
    )
    with app.app_context():
        db.create_all()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def register(client):
    def _register(username="ana", password="segredo1"):
        return client.post("/api/auth/register", json={"username": username, "password": password})

    return _register


@pytest.fixture
def logged_in(register):
    """Cliente já autenticado como 'ana'."""
    assert register().status_code == 201


@pytest.fixture
def make_work(client, logged_in):
    def _make(**overrides):
        payload = {"kind": "movie", "title": "Matrix", "creator": "Wachowski", "year": 1999, "genre": "Sci-Fi"}
        payload.update(overrides)
        return client.post("/api/works", json=payload)

    return _make
