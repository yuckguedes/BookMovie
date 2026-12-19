"""BookMovie: catálogo de filmes e livros com listas e notas por usuário.

A aplicação é montada pela fábrica `create_app` (padrão recomendado pelo Flask):
cada parte (páginas, API, erros, segurança, comandos) se registra aqui.
"""

import mimetypes
import os
from pathlib import Path

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from . import cli, errors, pages, security
from .api import bp as api_bp
from .config import Config, load_secret_key
from .extensions import db, migrate

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

# O registro do Windows às vezes associa .js a text/plain, e o navegador recusa módulos servidos assim
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)

    app.config.from_object(Config)
    app.config["TMDB_READ_TOKEN"] = os.environ.get("TMDB_READ_TOKEN") or None
    app.config.from_prefixed_env("BOOKMOVIE")  # ex.: BOOKMOVIE_SECRET_KEY, BOOKMOVIE_SQLALCHEMY_DATABASE_URI
    if test_config:
        app.config.from_mapping(test_config)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = load_secret_key(app.instance_path)
    app.json.ensure_ascii = False  # acentos legíveis nas respostas JSON
    proxies = int(app.config.get("TRUSTED_PROXIES") or 0)
    if proxies:  # IP real do visitante e HTTPS vêm dos cabeçalhos do proxy da hospedagem
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=proxies, x_proto=proxies, x_host=proxies)

    db.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR))

    app.register_blueprint(pages.bp)
    app.register_blueprint(api_bp)
    errors.init_app(app)
    security.init_app(app)
    cli.init_app(app)
    return app
