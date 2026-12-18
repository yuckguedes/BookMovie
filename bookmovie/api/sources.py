"""Fontes externas: /api/config, /api/search/* (busca no TMDB e no Open Library)
e /api/sync/* (atualização das listas automáticas)."""

from flask import Blueprint, abort, request

from ..auth import current_user
from ..services import external, sync
from .helpers import force_flag

bp = Blueprint("sources", __name__)


@bp.get("/config")
def config():
    return sync.status()


@bp.get("/search/books")
def search_books():
    return {"results": external.search("openlibrary", request.args.get("q"))}


@bp.get("/search/movies")
def search_movies():
    return {"results": external.search("tmdb", request.args.get("q"))}


def _force():
    force = force_flag()
    if force and current_user() is None:
        abort(401, description="Entre na sua conta para forçar a atualização.")
    return force


@bp.post("/sync/cinemas")
def sync_cinemas():
    return sync.sync_cinemas(force=_force())


@bp.post("/sync/trending-books")
def sync_trending_books():
    return sync.sync_trending_books(force=_force())
