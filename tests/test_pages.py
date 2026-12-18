"""Páginas do site, erros em HTML/JSON, arquivos estáticos e cabeçalhos de segurança."""

import json
import re

import pytest

BOOT_RE = re.compile(r'<script id="boot-data" type="application/json">(.*?)</script>', re.S)


def boot_data(res):
    return json.loads(BOOT_RE.search(res.get_data(as_text=True)).group(1))


@pytest.mark.parametrize(
    "path,title,view",
    [
        ("/", "<title>BookMovie</title>", "home"),
        ("/catalogo", "<title>Catálogo · BookMovie</title>", "catalog"),
        ("/minha-lista", "<title>Minha lista · BookMovie</title>", "list"),
    ],
)
def test_pages_render_the_app(client, path, title, view):
    res = client.get(path)
    html = res.get_data(as_text=True)
    assert res.status_code == 200
    assert title in html
    assert 'type="module"' in html and "js/main.js" in html
    assert 'aria-current="page"' in html  # item do menu da página atual
    boot = boot_data(res)
    assert boot["view"] == view
    assert boot["user"] is None
    assert boot["config"] == {"tmdb_enabled": True, "now_playing_synced_at": None, "trending_books_synced_at": None}


def test_boot_data_has_logged_user(client, logged_in):
    assert boot_data(client.get("/"))["user"]["username"] == "ana"


def test_work_page_has_title_description_and_data(client, make_work):
    work = make_work(synopsis="Neo descobre a verdade.", cover_url="https://img.example/m.jpg").get_json()
    res = client.get(f"/obra/{work['id']}")
    html = res.get_data(as_text=True)
    assert res.status_code == 200
    assert "<title>Matrix (1999) · BookMovie</title>" in html
    assert '<meta name="description" content="Neo descobre a verdade.">' in html
    assert '<meta property="og:image" content="https://img.example/m.jpg">' in html
    boot = boot_data(res)
    assert (boot["view"], boot["work"]["id"], boot["work"]["title"]) == ("work", work["id"], "Matrix")


def test_work_page_escapes_user_content(client, make_work):
    work = make_work(title="</script><script>alert(1)</script>").get_json()
    html = client.get(f"/obra/{work['id']}").get_data(as_text=True)
    assert "<script>alert(1)" not in html
    assert boot_data(client.get(f"/obra/{work['id']}"))["work"]["title"] == "</script><script>alert(1)</script>"


def test_missing_pages_are_html(client):
    for path in ("/obra/999", "/nao-existe"):
        res = client.get(path)
        assert res.status_code == 404
        assert res.mimetype == "text/html"
        assert "Página não encontrada" in res.get_data(as_text=True)


def test_api_errors_are_json(client):
    res = client.get("/api/nao-existe")
    assert res.status_code == 404
    assert res.get_json() == {"error": "Not Found", "message": "Não encontrado."}


def test_unexpected_error_is_json_500(app, client, monkeypatch):
    from bookmovie.services import queries

    def explode(*args, **kwargs):
        raise RuntimeError("falha inesperada")

    monkeypatch.setattr(queries, "catalog_stats", explode)
    res = client.get("/api/works/stats")
    assert res.status_code == 500
    assert res.get_json() == {"error": "Internal Server Error", "message": "Erro interno do servidor."}


def test_static_files(client):
    for path, mimetype in [
        ("/static/js/main.js", "text/javascript"),
        ("/static/css/main.css", "text/css"),
        ("/static/img/favicon.svg", "image/svg+xml"),
    ]:
        res = client.get(path)
        assert (res.status_code, res.mimetype) == (200, mimetype)
        res.close()


def test_security_headers(client):
    for res in (client.get("/"), client.get("/api/config")):
        csp = res.headers["Content-Security-Policy"]
        assert "script-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "frame-src https://www.youtube-nocookie.com" in csp
        assert res.headers["X-Content-Type-Options"] == "nosniff"
        assert res.headers["X-Frame-Options"] == "DENY"
        assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_cross_site_writes_are_blocked(client):
    credentials = {"username": "ana", "password": "segredo1"}
    res = client.post("/api/auth/register", json=credentials, headers={"Origin": "https://site-malicioso.example"})
    assert res.status_code == 403
    assert res.get_json()["error"] == "Forbidden"
    # Mesma origem (o navegador manda o Origin do próprio site): permitido
    assert (
        client.post("/api/auth/register", json=credentials, headers={"Origin": "http://localhost"}).status_code == 201
    )
