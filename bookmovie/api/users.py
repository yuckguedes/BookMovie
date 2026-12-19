"""Perfis públicos: /api/users/<nome> e /api/users/<nome>/years/<ano> (retrospectiva)."""

from flask import Blueprint, abort

from ..services import profiles

bp = Blueprint("users", __name__, url_prefix="/users")


@bp.get("/<username>")
def profile(username):
    return profiles.profile(profiles.get_user_or_404(username))


@bp.get("/<username>/years/<int:year>")
def year_review(username, year):
    if not 1900 <= year <= 2100:
        abort(404, description="Ano inválido.")
    return profiles.year_review(profiles.get_user_or_404(username), year)
