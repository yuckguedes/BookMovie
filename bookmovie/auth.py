"""Sessão de login: quem está logado, entrar, sair e o decorador login_required."""

import hashlib
import hmac
from functools import wraps

from flask import abort, g, session

from .extensions import db
from .models import User


def _fingerprint(user):
    """Marca da conta guardada na sessão, tirada do hash da senha (que tem sal aleatório).

    Só o id não basta: se o banco recomeçar (como no plano grátis do Render), uma conta nova
    pode ganhar o mesmo id de uma antiga e o cookie antigo entraria nela. Trocar a senha
    também encerra as sessões abertas.
    """
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:32]


def current_user():
    """Usuário logado (ou None). Consultado uma vez por requisição."""
    if "user" not in g:
        user_id = session.get("user_id")
        user = db.session.get(User, user_id) if user_id is not None else None
        if user is not None and not hmac.compare_digest(session.get("auth", ""), _fingerprint(user)):
            user = None
        if user_id is not None and user is None:
            session.clear()  # conta apagada ou de outra pessoa: a sessão deixa de valer
        g.user = user
    return g.user


def login_user(user):
    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    session["auth"] = _fingerprint(user)
    g.user = user


def logout_user():
    session.clear()
    g.user = None


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            abort(401, description="Entre na sua conta para continuar.")
        return view(*args, **kwargs)

    return wrapper
