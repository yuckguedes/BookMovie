"""Dados das fontes externas: busca, importação para o catálogo e informações extras."""

import re

from flask import abort
from sqlalchemy import select

from ..errors import ExternalServiceError, IntegrationDisabled, ValidationError
from ..extensions import db
from ..integrations import openlibrary, tmdb
from ..models import SOURCES, Work
from .validation import validate_work_payload
from .works import apply_kind_rules

TMDB_ID_RE = re.compile(r"^\d{1,10}$")
UNAVAILABLE = {
    "openlibrary": "Não foi possível consultar o Open Library agora. Tente de novo.",
    "tmdb": "Não foi possível consultar o TMDB agora. Tente de novo.",
}
SOURCE_ERRORS = (openlibrary.OpenLibraryError, tmdb.TMDBError)


def require_tmdb(action):
    if not tmdb.is_configured():
        raise IntegrationDisabled(f"{action} precisa do token do TMDB no arquivo .env.")


def find_by_external(source, external_id):
    return db.session.execute(
        select(Work).where(Work.source == source, Work.external_id == external_id)
    ).scalar_one_or_none()


def _catalog_ids(source, external_ids):
    """external_id -> id no catálogo, para marcar resultados de busca que já foram importados."""
    if not external_ids:
        return {}
    rows = db.session.execute(
        select(Work.external_id, Work.id).where(Work.source == source, Work.external_id.in_(external_ids))
    ).all()
    return dict(rows)


def search(source, query):
    """Busca na fonte (livros no Open Library, filmes no TMDB) e indica o que já está no catálogo."""
    query = (query or "").strip()
    if len(query) < 2:
        raise ValidationError("Digite pelo menos 2 caracteres para buscar.")
    if source == "tmdb":
        require_tmdb("A busca de filmes")
    try:
        results = tmdb.search_movies(query[:200]) if source == "tmdb" else openlibrary.search_books(query[:200])
    except SOURCE_ERRORS as exc:
        raise ExternalServiceError(UNAVAILABLE[source]) from exc
    existing = _catalog_ids(source, [r["external_id"] for r in results])
    for result in results:
        result["in_catalog_id"] = existing.get(result["external_id"])
    return results


def find_matching_manual_movie(movie):
    """Filme cadastrado à mão que é o mesmo do TMDB: mesmo ano e mesmo título ou mesmo
    diretor. Assim o TMDB completa o cadastro em vez de duplicar."""
    if movie.get("year") is None:
        return None
    candidates = db.session.execute(
        select(Work).where(Work.kind == "movie", Work.source.is_(None), Work.year == movie["year"])
    ).scalars()
    titles = {t.casefold() for t in (movie.get("title"), movie.get("original_title")) if t}
    first_director = movie["creator"].split(" e ")[0].casefold()
    for work in candidates:
        if work.title.casefold() in titles or first_director in work.creator.casefold():
            return work
    return None


def fetch_external(source, external_id):
    """Dados completos na fonte. None se não existir; ExternalServiceError (502) se a fonte falhar."""
    try:
        if source == "openlibrary":
            return openlibrary.get_book(external_id)
        return tmdb.get_movie(external_id)
    except SOURCE_ERRORS as exc:
        raise ExternalServiceError(UNAVAILABLE[source]) from exc


def import_external(source, external_id):
    """Importa (ou reaproveita) uma obra de fonte externa. Retorna (obra, criada?). Não faz commit."""
    existing = find_by_external(source, external_id)
    if existing is not None:
        return existing, False

    data = fetch_external(source, external_id)
    if data is None:
        abort(404, description="Obra não encontrada na fonte externa.")

    clean = validate_work_payload(data)
    work = find_matching_manual_movie(data) if source == "tmdb" else None
    created = work is None
    if created:
        work = Work(**clean)
        db.session.add(work)
    else:
        for key, value in clean.items():
            if key not in ("in_theaters", "coming_soon"):  # as listas automáticas cuidam disso
                setattr(work, key, value)
    work.source, work.external_id = source, external_id
    apply_kind_rules(work)
    db.session.flush()
    return work, created


def import_work(data):
    """Importação pedida pela pessoa (botão "Adicionar" da busca). Retorna (obra, criada?)."""
    source = data.get("source") if isinstance(data, dict) else None
    external_id = data.get("external_id") if isinstance(data, dict) else None
    if source not in SOURCES or not isinstance(external_id, str):
        raise ValidationError("Informe 'source' (openlibrary ou tmdb) e o 'external_id' da obra.")
    if source == "tmdb":
        require_tmdb("A importação de filmes")
        if not TMDB_ID_RE.match(external_id):
            abort(404, description="Obra não encontrada na fonte externa.")
    work, created = import_external(source, external_id)
    db.session.commit()
    return work, created


def load_extras(work):
    """Informações buscadas na hora na fonte.

    Filmes do TMDB: duração, elenco e trailer. Livros do Open Library importados sem
    sinopse ou gênero são completados e salvos (devolve updated=True).
    """
    if work.source == "tmdb" and tmdb.is_configured():
        try:
            return dict(tmdb.get_extras(work.external_id))
        except tmdb.TMDBError as exc:
            raise ExternalServiceError(UNAVAILABLE["tmdb"]) from exc
    if work.source == "openlibrary" and (work.synopsis is None or work.genre is None):
        try:
            details = openlibrary.get_work_details(work.external_id)
        except openlibrary.OpenLibraryError as exc:
            raise ExternalServiceError(UNAVAILABLE["openlibrary"]) from exc
        if details:
            if work.synopsis is None:
                work.synopsis = details["synopsis"]
            if work.genre is None:
                work.genre = details["genre"]
            db.session.commit()
            return {"updated": True}
    return {}
