"""Contas de usuário: cadastro e verificação de senha."""

import re
from functools import cache

from flask import abort, current_app
from sqlalchemy import func, select
from werkzeug.security import check_password_hash, generate_password_hash

from ..errors import ValidationError
from ..extensions import db
from ..models import User
from . import ratelimit

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
PASSWORD_LENGTH = (6, 128)
TOO_MANY_LOGINS = "Muitas tentativas de entrar. Espere alguns minutos e tente de novo."
TOO_MANY_SIGNUPS = "Muitas contas criadas a partir desta conexão. Tente de novo mais tarde."


def find_user(username):
    """Busca sem diferenciar maiúsculas de minúsculas ("Ana" e "ana" são a mesma conta)."""
    return db.session.execute(select(User).where(func.lower(User.username) == username.lower())).scalar_one_or_none()


def register_user(username, password, client_ip=None):
    limit, window = current_app.config["REGISTER_RATE_LIMIT"]
    signup_key = f"signup:{client_ip}"
    ratelimit.check(signup_key, limit, window, TOO_MANY_SIGNUPS)
    if not USERNAME_RE.match(username):
        raise ValidationError("Usuário deve ter 3 a 30 caracteres: letras, números, _ . ou -")
    low, high = PASSWORD_LENGTH
    if not low <= len(password) <= high:
        raise ValidationError(f"A senha deve ter entre {low} e {high} caracteres.")
    if find_user(username) is not None:
        abort(409, description="Esse nome de usuário já está em uso.")
    user = User(username=username)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    ratelimit.hit(signup_key, window)
    return user


@cache
def _dummy_hash():
    return generate_password_hash("bookmovie-usuario-inexistente")


def authenticate(username, password):
    """Usuário se a senha conferir; senão None. Leva o mesmo tempo exista ou não a conta."""
    user = find_user(username)
    if user is None:
        check_password_hash(_dummy_hash(), password)
        return None
    return user if user.check_password(password) else None


def login(username, password, client_ip=None):
    """Confere usuário e senha, com limite de tentativas erradas por IP + usuário e por IP."""
    config = current_app.config
    limits = [
        (f"login:{client_ip}:{username.lower()}", *config["LOGIN_RATE_LIMIT"]),
        (f"login-ip:{client_ip}", *config["LOGIN_IP_RATE_LIMIT"]),
    ]
    for key, limit, window in limits:
        ratelimit.check(key, limit, window, TOO_MANY_LOGINS)
    user = authenticate(username, password)
    if user is None:
        for key, _, window in limits:
            ratelimit.hit(key, window)
        abort(401, description="Usuário ou senha inválidos.")
    ratelimit.clear(limits[0][0])
    return user
