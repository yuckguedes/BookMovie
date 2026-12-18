"""Cadastro de obras: criar, substituir, atualizar e excluir."""

from ..extensions import db
from ..models import Work
from .validation import validate_work_payload

# Campos que voltam ao padrão quando um PUT não os informa
PUT_DEFAULTS = {
    "year": None,
    "genre": None,
    "synopsis": None,
    "cover_url": None,
    "backdrop_url": None,
    "pages": None,
    "release_date": None,
    "in_theaters": False,
    "coming_soon": False,
}


def apply_kind_rules(work):
    """Campos que só fazem sentido para um dos tipos."""
    if work.kind == "book":
        work.in_theaters = False
        work.coming_soon = False
    else:
        work.pages = None
        work.trending_rank = None


def create_work(data):
    work = Work(**validate_work_payload(data))
    apply_kind_rules(work)
    db.session.add(work)
    db.session.commit()
    return work


def replace_work(work, data):
    clean = {**PUT_DEFAULTS, **validate_work_payload(data)}
    for key, value in clean.items():
        setattr(work, key, value)
    apply_kind_rules(work)
    db.session.commit()
    return work


def update_work(work, data):
    for key, value in validate_work_payload(data, partial=True).items():
        setattr(work, key, value)
    apply_kind_rules(work)
    db.session.commit()
    return work


def delete_work(work):
    """Remove a obra; as notas e listas ligadas a ela saem junto (ON DELETE CASCADE)."""
    db.session.delete(work)
    db.session.commit()
