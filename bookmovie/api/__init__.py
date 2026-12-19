"""API JSON, toda sob /api. Cada área tem seu blueprint, registrado dentro deste."""

from flask import Blueprint

from . import auth, health, me, sources, users, works

bp = Blueprint("api", __name__, url_prefix="/api")
bp.register_blueprint(auth.bp)
bp.register_blueprint(works.bp)
bp.register_blueprint(me.bp)
bp.register_blueprint(sources.bp)
bp.register_blueprint(health.bp)
bp.register_blueprint(users.bp)
