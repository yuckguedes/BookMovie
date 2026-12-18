"""Lista pessoal de quem está logado: /api/me/works/<id> e /api/me/stats."""

from flask import Blueprint

from ..auth import current_user, login_required
from ..services import entries, queries
from .helpers import json_body, kind_arg

bp = Blueprint("me", __name__, url_prefix="/me")


@bp.put("/works/<int:work_id>")
@login_required
def set_entry(work_id):
    user = current_user()
    entries.set_entry(user, queries.get_work_or_404(work_id), json_body())
    return queries.work_details(work_id, user)


@bp.delete("/works/<int:work_id>")
@login_required
def remove_entry(work_id):
    user = current_user()
    entries.remove_entry(user, queries.get_work_or_404(work_id))
    return queries.work_details(work_id, user)


@bp.get("/stats")
@login_required
def stats():
    return queries.user_stats(current_user(), kind_arg())
