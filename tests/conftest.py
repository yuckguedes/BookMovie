import os
import sys

import pytest
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, db  # noqa: E402


@pytest.fixture
def app():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SQLALCHEMY_ENGINE_OPTIONS": {
                "connect_args": {"check_same_thread": False},
                "poolclass": StaticPool,
            },
        }
    )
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
        return client.post("/auth/register", json={"username": username, "password": password})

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
        return client.post("/works", json=payload)

    return _make
