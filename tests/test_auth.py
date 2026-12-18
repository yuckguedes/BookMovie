"""Contas: cadastro, login e logout (/api/auth)."""

import pytest
from sqlalchemy import select

from bookmovie.extensions import db
from bookmovie.models import User


def test_register_login_logout(client, register):
    res = register("Bia", "123456")
    assert res.status_code == 201
    assert res.get_json()["user"]["username"] == "Bia"
    assert client.get("/api/auth/me").get_json()["user"]["username"] == "Bia"

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").get_json()["user"] is None

    assert client.post("/api/auth/login", json={"username": "bia", "password": "errada"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "bia", "password": "123456"}).status_code == 200
    assert client.get("/api/auth/me").get_json()["user"]["username"] == "Bia"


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
    register("dani", "minhasenha")
    with app.app_context():
        user = db.session.execute(select(User).where(User.username == "dani")).scalar_one()
        assert user.password_hash != "minhasenha"
        assert user.check_password("minhasenha")
