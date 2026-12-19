"""Consultas de leitura do catálogo: listagem com filtros, detalhes e estatísticas.

Cada obra é devolvida com a nota média da comunidade e, se houver alguém logado,
o status e a nota dessa pessoa.
"""

from dataclasses import dataclass

from flask import abort
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import aliased

from ..extensions import db
from ..models import KINDS, STATUSES, UserWork, Work

SORT_KEYS = ("title", "creator", "year", "rating", "genre", "id", "release_date", "trending_rank")
NULLS_LAST = {"rating", "year", "genre", "release_date", "trending_rank"}  # vazios sempre no fim
MAX_PER_PAGE = 100


@dataclass
class WorkFilters:
    kind: str | None = None
    q: str | None = None
    genre: str | None = None
    year: int | None = None
    in_theaters: bool = False
    coming_soon: bool = False
    released: bool = False  # sem as estreias futuras
    trending: bool = False
    status: str | None = None  # da lista de quem está logado
    mine: bool = False  # só o que está na lista de quem está logado
    sort: str = "id"
    order: str = "asc"


def _works_select(user):
    """SELECT de (Work, média, nº de notas[, entrada do usuário])."""
    ratings = (
        select(
            UserWork.work_id,
            func.avg(UserWork.rating).label("avg"),
            func.count(UserWork.rating).label("count"),
        )
        .group_by(UserWork.work_id)
        .subquery("ratings")
    )
    stmt = select(Work, ratings.c.avg, ratings.c.count).outerjoin(ratings, ratings.c.work_id == Work.id)
    entry = None
    if user is not None:
        entry = aliased(UserWork, name="mine")
        stmt = stmt.add_columns(entry).outerjoin(entry, and_(entry.work_id == Work.id, entry.user_id == user.id))
    return stmt, ratings, entry


def serialize(row):
    work, avg, count, *rest = row
    return work.to_dict(avg_rating=avg, ratings_count=count, entry=rest[0] if rest else None)


def _filtered_select(filters, user):
    stmt, ratings, entry = _works_select(user)
    f = filters
    conditions = []
    if f.kind:
        conditions.append(Work.kind == f.kind)
    if f.genre:
        conditions.append(Work.genre.icontains(f.genre, autoescape=True))
    if f.year is not None:
        conditions.append(Work.year == f.year)
    if f.q:
        conditions.append(or_(Work.title.icontains(f.q, autoescape=True), Work.creator.icontains(f.q, autoescape=True)))
    if f.in_theaters:
        conditions.append(Work.in_theaters.is_(True))
    if f.coming_soon:
        conditions.append(Work.coming_soon.is_(True))
    if f.released:
        conditions.append(Work.coming_soon.is_(False))
    if f.trending:
        conditions.append(Work.trending_rank.is_not(None))
    if entry is not None:
        if f.status:
            conditions.append(entry.status == f.status)
        elif f.mine:
            conditions.append(entry.id.is_not(None))

    column = ratings.c.avg if f.sort == "rating" else getattr(Work, f.sort)
    column = column.desc() if f.order == "desc" else column.asc()
    if f.sort in NULLS_LAST:
        column = column.nulls_last()
    return stmt.where(*conditions).order_by(column, Work.id)


def list_works(filters, user, page=None, per_page=None):
    """Lista simples ou, com page/per_page, o envelope {items, page, per_page, total}."""
    stmt = _filtered_select(filters, user)
    if page is None:
        return [serialize(row) for row in db.session.execute(stmt)]
    total = db.session.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.session.execute(stmt.limit(per_page).offset((page - 1) * per_page))
    return {"items": [serialize(row) for row in rows], "page": page, "per_page": per_page, "total": total}


def works_by_ids(ids):
    """{id: obra} com a nota média da comunidade (sem dados de quem está logado)."""
    if not ids:
        return {}
    stmt, _, _ = _works_select(None)
    return {row[0].id: serialize(row) for row in db.session.execute(stmt.where(Work.id.in_(ids)))}


def get_work_or_404(work_id):
    work = db.session.get(Work, work_id)
    if work is None:
        abort(404, description="Obra não encontrada.")
    return work


def work_details(work_id, user):
    """Obra com notas da comunidade e a entrada de quem está logado."""
    stmt, _, _ = _works_select(user)
    row = db.session.execute(stmt.where(Work.id == work_id)).first()
    if row is None:
        abort(404, description="Obra não encontrada.")
    return serialize(row)


def catalog_stats(kind=None):
    only_kind = [Work.kind == kind] if kind else []

    def scalar(stmt):
        return db.session.execute(stmt).scalar_one()

    by_kind = dict(db.session.execute(select(Work.kind, func.count()).group_by(Work.kind)).all())
    by_genre = dict(
        db.session.execute(
            select(Work.genre, func.count()).where(Work.genre.is_not(None), *only_kind).group_by(Work.genre)
        ).all()
    )
    avg, count = db.session.execute(
        select(func.avg(UserWork.rating), func.count(UserWork.rating))
        .join(Work, Work.id == UserWork.work_id)
        .where(*only_kind)
    ).one()
    return {
        "total": scalar(select(func.count(Work.id)).where(*only_kind)),
        "by_kind": {k: by_kind.get(k, 0) for k in KINDS},
        "in_theaters": scalar(select(func.count(Work.id)).where(Work.in_theaters.is_(True))),
        "by_genre": by_genre,
        "average_rating": round(avg, 2) if avg is not None else None,
        "ratings_count": count,
    }


def user_stats(user, kind=None):
    """Contagem por status (geral e por tipo), quantas obras a pessoa avaliou e a nota média dela."""
    rows = db.session.execute(
        select(Work.kind, UserWork.status, func.count())
        .join(Work, Work.id == UserWork.work_id)
        .where(UserWork.user_id == user.id)
        .group_by(Work.kind, UserWork.status)
    ).all()
    by_kind = {k: dict.fromkeys(STATUSES, 0) for k in KINDS}
    for work_kind, status, count in rows:
        if work_kind in by_kind and status in by_kind[work_kind]:
            by_kind[work_kind][status] = count
    selected = [by_kind[kind]] if kind else list(by_kind.values())
    by_status = {s: sum(counts[s] for counts in selected) for s in STATUSES}

    only_kind = [Work.kind == kind] if kind else []
    avg, count = db.session.execute(
        select(func.avg(UserWork.rating), func.count(UserWork.rating))
        .join(Work, Work.id == UserWork.work_id)
        .where(UserWork.user_id == user.id, *only_kind)
    ).one()
    return {
        "by_status": by_status,
        "by_kind": by_kind,
        "rated": count,
        "average_rating": round(avg, 2) if avg is not None else None,
    }
