"""Proteções para o site no ar: limite de tentativas, proxy, HTTPS, tamanho do corpo e saúde."""

import pytest
from sqlalchemy.pool import StaticPool

from bookmovie import create_app
from bookmovie.extensions import db

WRONG = {"username": "ana", "password": "errada!!"}
RIGHT = {"username": "ana", "password": "segredo1"}


def login(client, payload, ip="10.0.0.1"):
    return client.post("/api/auth/login", json=payload, environ_overrides={"REMOTE_ADDR": ip})


def test_login_is_blocked_after_too_many_wrong_passwords(client, register):
    register()
    client.post("/api/auth/logout")
    for _ in range(5):
        assert login(client, WRONG).status_code == 401
    res = login(client, RIGHT)  # nem a senha certa entra durante o bloqueio
    assert res.status_code == 429
    assert "Muitas tentativas" in res.get_json()["message"]
    assert 0 < int(res.headers["Retry-After"]) <= 15 * 60
    # Outra conexão não é afetada
    assert login(client, RIGHT, ip="10.0.0.2").status_code == 200


def test_successful_login_resets_the_count(client, register):
    register()
    client.post("/api/auth/logout")
    for _ in range(4):
        login(client, WRONG)
    assert login(client, RIGHT).status_code == 200
    for _ in range(4):
        assert login(client, WRONG).status_code == 401  # contagem recomeçou


def test_login_limit_per_ip_across_usernames(app, client):
    app.config["LOGIN_IP_RATE_LIMIT"] = (3, 60)
    for name in ("a1a", "b2b", "c3c"):
        assert login(client, {"username": name, "password": "qualquer1"}).status_code == 401
    assert login(client, {"username": "d4d", "password": "qualquer1"}).status_code == 429


def test_signup_limit_per_ip(app, register):
    app.config["REGISTER_RATE_LIMIT"] = (2, 3600)
    assert register("conta1").status_code == 201
    assert register("conta2").status_code == 201
    res = register("conta3")
    assert res.status_code == 429
    assert "Retry-After" in res.headers


@pytest.fixture
def proxied_client():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "TRUSTED_PROXIES": 1,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool},
        }
    )
    with app.app_context():
        db.create_all()
    return app.test_client()


def test_behind_a_proxy_uses_forwarded_ip_and_https(proxied_client):
    res = proxied_client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
    assert res.headers["Strict-Transport-Security"] == "max-age=31536000"
    # Cada IP repassado pelo proxy tem a própria contagem de tentativas
    for _ in range(5):
        proxied_client.post("/api/auth/login", json=WRONG, headers={"X-Forwarded-For": "1.1.1.1"})
    assert proxied_client.post("/api/auth/login", json=WRONG, headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 429
    assert proxied_client.post("/api/auth/login", json=WRONG, headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 401


def test_without_trusted_proxy_forwarded_headers_are_ignored(client):
    res = client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
    assert "Strict-Transport-Security" not in res.headers
    # Trocar o X-Forwarded-For a cada tentativa não escapa do limite: vale o IP da conexão
    for i in range(5):
        client.post("/api/auth/login", json=WRONG, headers={"X-Forwarded-For": f"9.9.9.{i}"})
    assert client.post("/api/auth/login", json=WRONG).status_code == 429


def test_request_body_size_limit(client):
    res = client.post("/api/auth/login", data="x" * (1024 * 1024 + 1), content_type="application/json")
    assert res.status_code == 413
    assert res.get_json()["message"] == "Conteúdo grande demais."


def test_method_not_allowed_keeps_allow_header(client):
    res = client.delete("/api/health")
    assert res.status_code == 405
    assert "GET" in res.headers["Allow"]


def test_health(client):
    res = client.get("/api/health")
    assert (res.status_code, res.get_json()) == (200, {"status": "ok"})


def test_old_session_does_not_enter_a_new_account_with_the_same_id(app, client, register):
    """Com o banco recomeçando, uma conta nova pode reusar o id de uma antiga."""
    from bookmovie.extensions import db
    from bookmovie.models import User

    register("antiga")
    with app.app_context():
        db.session.delete(db.session.execute(db.select(User)).scalar_one())
        db.session.commit()
    other = app.test_client()
    assert other.post("/api/auth/register", json={"username": "nova", "password": "segredo1"}).status_code == 201
    with app.app_context():
        assert db.session.execute(db.select(User.id)).scalar_one() == 1  # mesmo id da conta apagada

    assert client.get("/api/auth/me").get_json()["user"] is None  # o cookie antigo não vale
    assert other.get("/api/auth/me").get_json()["user"]["username"] == "nova"


def test_changing_the_password_ends_sessions(app, client, logged_in):
    from bookmovie.extensions import db
    from bookmovie.models import User

    with app.app_context():
        user = db.session.execute(db.select(User)).scalar_one()
        user.set_password("outra-senha")
        db.session.commit()
    assert client.get("/api/auth/me").get_json()["user"] is None
