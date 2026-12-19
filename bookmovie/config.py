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
    # Em produção com HTTPS: BOOKMOVIE_SESSION_COOKIE_SECURE=true (o cookie só viaja criptografado)
    SESSION_COOKIE_SECURE = False

    MAX_CONTENT_LENGTH = 1024 * 1024  # corpo das requisições: até 1 MB

    # Quantos proxies confiáveis ficam na frente do app (ex.: 1 atrás do proxy da hospedagem).
    # Com 0, os cabeçalhos X-Forwarded-* são ignorados (ninguém consegue falsificar o IP).
    TRUSTED_PROXIES = 0

    # Limites de tentativas: (quantidade, janela em segundos)
    LOGIN_RATE_LIMIT = (5, 15 * 60)  # senhas erradas por IP + usuário
    LOGIN_IP_RATE_LIMIT = (20, 15 * 60)  # senhas erradas por IP, somando todos os usuários
    REGISTER_RATE_LIMIT = (10, 60 * 60)  # contas novas por IP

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
