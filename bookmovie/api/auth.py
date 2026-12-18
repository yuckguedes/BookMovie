"""Contas: /api/auth/register, /login, /logout e /me."""

from flask import Blueprint, abort

from ..auth import current_user, login_user, logout_user
from ..errors import ValidationError
from ..services import accounts
from .helpers import json_body

bp = Blueprint("auth", __name__, url_prefix="/auth")


def _credentials():
    data = json_body()
    username = data.get("username") if isinstance(data, dict) else None
    password = data.get("password") if isinstance(data, dict) else None
    if not isinstance(username, str) or not isinstance(password, str):
        raise ValidationError("Informe 'username' e 'password'.")
    return username.strip(), password


@bp.post("/register")
def register():
    user = accounts.register_user(*_credentials())
    login_user(user)
    return {"user": user.to_dict()}, 201


@bp.post("/login")
def login():
    user = accounts.authenticate(*_credentials())
    if user is None:
        abort(401, description="Usuário ou senha inválidos.")
    login_user(user)
    return {"user": user.to_dict()}


@bp.post("/logout")
def logout():
    logout_user()
    return {"message": "Você saiu da sua conta."}


@bp.get("/me")
def me():
    user = current_user()
    return {"user": user.to_dict() if user else None}
