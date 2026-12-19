"""Páginas do site. Todas usam o mesmo esqueleto (templates/app.html); o JavaScript
monta o conteúdo e navega entre elas sem recarregar. O servidor já entrega o título
certo de cada página e os dados iniciais (usuário logado, configuração e a obra aberta)."""

from flask import Blueprint, render_template

from .auth import current_user
from .services import profiles, queries, sync

bp = Blueprint("pages", __name__)

KIND_LABELS = {"movie": "Filme", "book": "Livro"}


def _render(view, title=None, description=None, **boot):
    user = current_user()
    boot_data = {"view": view, "user": user.to_dict() if user else None, "config": sync.status(), **boot}
    return render_template(
        "app.html", view=view, title=title, description=description, boot=boot_data, interactive=True
    )


@bp.get("/")
def home():
    return _render("home")


@bp.get("/catalogo")
def catalog():
    return _render("catalog", title="Catálogo")


@bp.get("/minha-lista")
def my_list():
    return _render("list", title="Minha lista")


@bp.get("/perfil/<username>")
def profile(username):
    user = profiles.get_user_or_404(username)  # 404 se não existir
    return _render(
        "profile",
        title=f"Perfil de {user.username}",
        description=f"Filmes e livros de {user.username} no BookMovie: notas, resenhas e retrospectiva do ano.",
        username=user.username,
    )


@bp.get("/obra/<int:work_id>")
def work(work_id):
    data = queries.work_details(work_id, current_user())  # 404 se não existir
    year = f" ({data['year']})" if data["year"] else ""
    description = data["synopsis"] or f"{KIND_LABELS[data['kind']]} de {data['creator']}."
    return _render("work", title=f"{data['title']}{year}", description=description[:300], work=data)
