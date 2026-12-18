"""Listas automáticas do catálogo.

- "Em cartaz" e "Em breve nos cinemas": filmes do TMDB para o Brasil (a cada 12 h).
- "Livros em alta": os mais procurados da semana no Open Library (a cada 24 h).

Sem `force`, cada lista só é atualizada quando a última atualização ficou velha.
"""

import threading
from datetime import UTC, date, datetime

from flask import current_app
from sqlalchemy import update
from werkzeug.exceptions import HTTPException

from ..errors import ExternalServiceError
from ..extensions import db
from ..integrations import openlibrary, tmdb
from ..models import AppState, Work
from .external import UNAVAILABLE, find_by_external, import_external
from .validation import parse_date, validate_work_payload

CINEMAS_KEY = "now_playing_synced_at"
TRENDING_KEY = "trending_books_synced_at"
TRENDING_LIMIT = 20

_cinemas_lock = threading.Lock()
_trending_lock = threading.Lock()


def _now():
    return datetime.now(UTC).isoformat()


def _is_fresh(key, max_age):
    last = AppState.get(key)
    if not last:
        return False, None
    try:
        synced_at = datetime.fromisoformat(last)
    except ValueError:
        return False, last
    return datetime.now(UTC) - synced_at < max_age, last


def _import_tmdb_list(ids):
    """Importa uma lista de filmes do TMDB, pulando os que falharem. Retorna ([obras], nº de novas)."""
    works, added = [], 0
    for external_id in ids:
        try:
            work, created = import_external("tmdb", external_id)
            if not created and work.release_date is None:
                # Obras importadas antes de existir a data de estreia: completa uma vez
                details = tmdb.get_movie(external_id)
                if details:
                    work.release_date = parse_date(details.get("release_date"))
        except (HTTPException, tmdb.TMDBError):
            continue  # um filme com problema não impede os outros
        works.append(work)
        added += created
    return works, added


def sync_cinemas(force=False):
    """Atualiza "Em cartaz" e "Em breve": importa o que falta e desmarca o que saiu das listas."""
    if not tmdb.is_configured():
        return {"updated": False, "reason": "tmdb_disabled"}
    with _cinemas_lock:
        fresh, last = _is_fresh(CINEMAS_KEY, current_app.config["NOW_PLAYING_MAX_AGE"])
        if fresh and not force:
            return {"updated": False, "reason": "fresh", "synced_at": last}
        try:
            playing_ids = tmdb.now_playing(pages=1)
            upcoming_ids = tmdb.upcoming(pages=1)
        except tmdb.TMDBError as exc:
            raise ExternalServiceError(UNAVAILABLE["tmdb"]) from exc

        playing, added_playing = _import_tmdb_list(playing_ids)
        if not playing:
            db.session.rollback()
            raise ExternalServiceError(UNAVAILABLE["tmdb"])
        upcoming, added_upcoming = _import_tmdb_list([i for i in upcoming_ids if i not in set(playing_ids)])

        today = date.today()
        playing_set = {w.id for w in playing}
        soon = {w.id for w in upcoming if w.id not in playing_set and w.release_date and w.release_date > today}
        db.session.execute(
            update(Work)
            .where(Work.kind == "movie")
            .values(in_theaters=Work.id.in_(playing_set), coming_soon=Work.id.in_(soon))
        )
        now = _now()
        AppState.set(CINEMAS_KEY, now)
        db.session.commit()
        return {
            "updated": True,
            "count": len(playing_set),
            "coming_soon": len(soon),
            "added": added_playing + added_upcoming,
            "synced_at": now,
        }


def sync_trending_books(force=False):
    """Atualiza "Livros em alta" com a lista semanal do Open Library."""
    with _trending_lock:
        fresh, last = _is_fresh(TRENDING_KEY, current_app.config["TRENDING_MAX_AGE"])
        if fresh and not force:
            return {"updated": False, "reason": "fresh", "synced_at": last}
        try:
            books = openlibrary.trending(limit=TRENDING_LIMIT)
        except openlibrary.OpenLibraryError as exc:
            raise ExternalServiceError(UNAVAILABLE["openlibrary"]) from exc

        ranked, added = [], 0
        for book in books:
            work = find_by_external("openlibrary", book["external_id"])
            if work is None:
                try:
                    clean = validate_work_payload(book)
                except HTTPException:
                    continue
                work = Work(**clean, source="openlibrary", external_id=book["external_id"])
                db.session.add(work)
                db.session.flush()
                added += 1
            ranked.append(work.id)

        db.session.execute(update(Work).where(Work.kind == "book").values(trending_rank=None))
        for rank, work_id in enumerate(dict.fromkeys(ranked), start=1):
            db.session.execute(update(Work).where(Work.id == work_id).values(trending_rank=rank))
        now = _now()
        AppState.set(TRENDING_KEY, now)
        db.session.commit()
        return {"updated": True, "count": len(set(ranked)), "added": added, "synced_at": now}


def status():
    """Quando cada lista foi atualizada pela última vez (para a interface decidir se pede atualização)."""
    return {
        "tmdb_enabled": tmdb.is_configured(),
        "now_playing_synced_at": AppState.get(CINEMAS_KEY),
        "trending_books_synced_at": AppState.get(TRENDING_KEY),
    }
