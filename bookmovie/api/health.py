"""/api/health: diz se o app e o banco estão respondendo (usado pelo Docker e pela hospedagem)."""

from flask import Blueprint

from ..services import health

bp = Blueprint("health", __name__)


@bp.get("/health")
def status():
    return health.status()
