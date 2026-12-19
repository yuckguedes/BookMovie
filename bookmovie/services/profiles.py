"""Perfis públicos, resenhas de uma obra e a retrospectiva do ano de cada usuário.

Os perfis são públicos (como no Letterboxd e no Skoob): qualquer pessoa vê as notas,
resenhas e obras concluídas de um usuário. A lista "quero ver/ler" aparece só como número.
"""

from collections import Counter
from datetime import UTC, timedelta, timezone

from flask import abort
from sqlalchemy import func, select

from ..extensions import db
from ..models import KINDS, User, UserWork
from . import accounts, queries

# Datas da retrospectiva no horário de Brasília (sem horário de verão desde 2019)
LOCAL_TZ = timezone(timedelta(hours=-3))
SHELF_SIZE = 12
LATEST_REVIEWS = 6
TOP_GENRES = 5


def get_user_or_404(username):
    user = accounts.find_user(username)
    if user is None:
        abort(404, description="Usuário não encontrado.")
    return user


def _local(dt):
    """Data/hora do banco (o SQLite devolve sem fuso; está em UTC) no horário de Brasília."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(LOCAL_TZ)


def _iso(dt):
    local = _local(dt)
    return local.isoformat() if local else None


def _entry_item(entry, works):
    """Obra (com a nota média da comunidade) + o que esse usuário marcou nela."""
    return {
        "work": works[entry.work_id],
        "status": entry.status,
        "rating": entry.rating,
        "review": entry.review,
        "reviewed_at": _iso(entry.reviewed_at),
        "completed_at": _iso(entry.completed_at),
    }


def _items(entries):
    works = queries.works_by_ids({e.work_id for e in entries})
    return [_entry_item(e, works) for e in entries]


def _entries(user, *conditions, order_by=(), limit=None):
    stmt = select(UserWork).where(UserWork.user_id == user.id, *conditions).order_by(*order_by, UserWork.id.desc())
    if limit:
        stmt = stmt.limit(limit)
    return list(db.session.execute(stmt).scalars())


def _completed(user):
    return _entries(user, UserWork.status == "done", UserWork.completed_at.is_not(None))


def completion_years(user):
    """Anos (horário de Brasília) em que a pessoa concluiu alguma obra, do mais recente ao mais antigo."""
    return sorted({_local(e.completed_at).year for e in _completed(user)}, reverse=True)


def profile(user):
    favorites = _entries(
        user,
        UserWork.rating.is_not(None),
        order_by=(UserWork.rating.desc(), UserWork.completed_at.desc().nulls_last()),
        limit=SHELF_SIZE,
    )
    recent = _entries(
        user,
        UserWork.status == "done",
        UserWork.completed_at.is_not(None),
        order_by=(UserWork.completed_at.desc(),),
        limit=SHELF_SIZE,
    )
    reviews = _entries(
        user, UserWork.review.is_not(None), order_by=(UserWork.reviewed_at.desc(),), limit=LATEST_REVIEWS
    )
    reviews_count = db.session.execute(
        select(func.count()).where(UserWork.user_id == user.id, UserWork.review.is_not(None))
    ).scalar_one()
    return {
        "user": user.public_dict(),
        "stats": {**queries.user_stats(user), "reviews": reviews_count},
        "favorites": _items(favorites),
        "recent": _items(recent),
        "reviews": _items(reviews),
        "years": completion_years(user),
    }


def year_review(user, year):
    """Retrospectiva: o que a pessoa concluiu no ano, mês a mês, com gêneros, páginas e melhores notas."""
    entries = [e for e in _completed(user) if _local(e.completed_at).year == year]
    entries.sort(key=lambda e: e.completed_at, reverse=True)
    items = _items(entries)

    by_kind = dict.fromkeys(KINDS, 0)
    months = {k: [0] * 12 for k in KINDS}
    genres = Counter()
    pages = 0
    for item, entry in zip(items, entries, strict=True):
        work = item["work"]
        by_kind[work["kind"]] += 1
        months[work["kind"]][_local(entry.completed_at).month - 1] += 1
        if work["genre"]:
            genres[work["genre"]] += 1
        if work["kind"] == "book" and work["pages"]:
            pages += work["pages"]

    rated = [item for item in items if item["rating"] is not None]
    best = sorted(rated, key=lambda item: item["rating"], reverse=True)[:6]
    return {
        "user": user.public_dict(),
        "year": year,
        "years": completion_years(user),
        "total": len(items),
        "by_kind": by_kind,
        "pages_read": pages,
        "rated": len(rated),
        "average_rating": round(sum(i["rating"] for i in rated) / len(rated), 2) if rated else None,
        "reviews": sum(1 for item in items if item["review"]),
        "months": months,
        "top_genres": [{"genre": g, "count": c} for g, c in genres.most_common(TOP_GENRES)],
        "best": best,
        "works": items,
    }


def work_reviews(work, page, per_page):
    """Resenhas de uma obra, das mais novas para as mais antigas."""
    conditions = (UserWork.work_id == work.id, UserWork.review.is_not(None))
    total = db.session.execute(select(func.count()).where(*conditions)).scalar_one()
    rows = db.session.execute(
        select(UserWork, User.username)
        .join(User, User.id == UserWork.user_id)
        .where(*conditions)
        .order_by(UserWork.reviewed_at.desc(), UserWork.id.desc())
        .limit(per_page)
        .offset((page - 1) * per_page)
    ).all()
    items = [
        {
            "username": username,
            "status": entry.status,
            "rating": entry.rating,
            "review": entry.review,
            "reviewed_at": _iso(entry.reviewed_at),
        }
        for entry, username in rows
    ]
    return {"items": items, "page": page, "per_page": per_page, "total": total}
