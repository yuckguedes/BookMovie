"""Contas de usuário: cadastro e verificação de senha."""

import re
from functools import cache

from flask import abort
from sqlalchemy import func, select
from werkzeug.security import check_password_hash, generate_password_hash

from ..errors import ValidationError
from ..extensions import db
from ..models import User

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")
PASSWORD_LENGTH = (6, 128)


def find_user(username):
    """Busca sem diferenciar maiúsculas de minúsculas ("Ana" e "ana" são a mesma conta)."""
    return db.session.execute(select(User).where(func.lower(User.username) == username.lower())).scalar_one_or_none()


def register_user(username, password):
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
