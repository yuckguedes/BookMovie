"""Configuração padrão.

Qualquer valor pode ser trocado por uma variável de ambiente com o prefixo
BOOKMOVIE_ (ex.: BOOKMOVIE_SECRET_KEY) ou, nos testes, por create_app({...}).
O token do TMDB vem da variável TMDB_READ_TOKEN (arquivo .env).
"""

import secrets
from datetime import timedelta
from pathlib import Path


class Config:
    # Caminho relativo: o Flask-SQLAlchemy guarda o arquivo na pasta instance/
    SQLALCHEMY_DATABASE_URI = "sqlite:///bookmovie.db"

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)

    # Listas automáticas: intervalo mínimo entre duas atualizações
    NOW_PLAYING_MAX_AGE = timedelta(hours=12)  # "Em cartaz" e "Em breve" (TMDB)
    TRENDING_MAX_AGE = timedelta(hours=24)  # "Livros em alta" (Open Library)


def load_secret_key(instance_path):
    """Chave das sessões de login: gerada uma vez e guardada em instance/secret_key."""
    path = Path(instance_path) / "secret_key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()
