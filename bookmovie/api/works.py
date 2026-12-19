"""Catálogo: /api/works (listar, ver, cadastrar, editar, excluir, importar, extras e estatísticas)."""

from flask import Blueprint, abort, jsonify, request

from ..auth import current_user, login_required
from ..errors import ValidationError
from ..models import STATUSES
from ..services import external, profiles, queries
from ..services import works as works_service
from .helpers import flag, json_body, kind_arg

bp = Blueprint("works", __name__, url_prefix="/works")


def _filters():
    sort = request.args.get("sort", "id")
    order = request.args.get("order", "asc")
    status = request.args.get("status") or None
    if sort not in queries.SORT_KEYS:
        raise ValidationError(f"'sort' inválido. Use: {', '.join(queries.SORT_KEYS)}")
    if order not in ("asc", "desc"):
        raise ValidationError("'order' deve ser 'asc' ou 'desc'.")
    if (status or flag("mine")) and current_user() is None:
        abort(401, description="Entre na sua conta para ver sua lista.")
    if status and status not in STATUSES:
        raise ValidationError(f"Status inválido. Use: {', '.join(STATUSES)}")
    return queries.WorkFilters(
        kind=kind_arg(),
        q=(request.args.get("q") or "").strip() or None,
        genre=request.args.get("genre") or None,
        year=request.args.get("year", type=int),
        in_theaters=flag("in_theaters"),
        coming_soon=flag("coming_soon"),
        released=flag("released"),
        trending=flag("trending"),
        status=status,
        mine=flag("mine"),
        sort=sort,
        order=order,
    )


def _pagination():
    """(page, per_page) quando pedidos; sem eles a resposta é a lista completa."""
    if "page" not in request.args and "per_page" not in request.args:
        return None, None
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 10, type=int)
    if page < 1 or per_page < 1 or per_page > queries.MAX_PER_PAGE:
        raise ValidationError(f"'page' >= 1 e 'per_page' entre 1 e {queries.MAX_PER_PAGE}.")
    return page, per_page


def _details(work_id):
    return queries.work_details(work_id, current_user())


@bp.get("")
def list_works():
    page, per_page = _pagination()
    return jsonify(queries.list_works(_filters(), current_user(), page, per_page))


@bp.get("/<int:work_id>/reviews")
def reviews(work_id):
    page, per_page = _pagination()
    return profiles.work_reviews(queries.get_work_or_404(work_id), page or 1, per_page or 10)


@bp.get("/stats")
def stats():
    return queries.catalog_stats(kind_arg())


@bp.get("/<int:work_id>")
def get_work(work_id):
    return _details(work_id)


@bp.post("")
@login_required
def create_work():
    work = works_service.create_work(json_body())
    return _details(work.id), 201


@bp.put("/<int:work_id>")
@login_required
def replace_work(work_id):
    works_service.replace_work(queries.get_work_or_404(work_id), json_body())
    return _details(work_id)


@bp.patch("/<int:work_id>")
@login_required
def update_work(work_id):
    works_service.update_work(queries.get_work_or_404(work_id), json_body())
    return _details(work_id)


@bp.delete("/<int:work_id>")
@login_required
def delete_work(work_id):
    works_service.delete_work(queries.get_work_or_404(work_id))
    return {"message": f"Obra #{work_id} excluída com sucesso."}


@bp.post("/import")
@login_required
def import_work():
    work, created = external.import_work(json_body())
    return _details(work.id), 201 if created else 200


@bp.get("/<int:work_id>/extras")
def extras(work_id):
    """Filmes: duração, elenco e trailer. Livros sem sinopse/gênero: completados na hora."""
    result = external.load_extras(queries.get_work_or_404(work_id))
    if result.pop("updated", False):
        result["work"] = _details(work_id)
    return result
