"""Verificação de saúde: o banco responde a uma consulta simples."""

from sqlalchemy import select

from ..extensions import db


def status():
    db.session.execute(select(1))
    return {"status": "ok"}
