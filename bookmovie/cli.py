"""Comandos de terminal: `flask sync-cinemas` e `flask sync-books`."""

import click
from flask.cli import with_appcontext
from werkzeug.exceptions import HTTPException

from .services import sync


@click.command("sync-cinemas")
@with_appcontext
def sync_cinemas_command():
    """Atualiza "Em cartaz" e "Em breve nos cinemas" a partir do TMDB."""
    try:
        result = sync.sync_cinemas(force=True)
    except HTTPException as exc:
        raise click.ClickException(exc.description) from exc
    if result.get("reason") == "tmdb_disabled":
        raise click.ClickException("TMDB não configurado: coloque TMDB_READ_TOKEN no arquivo .env.")
    click.echo(
        f"{result['count']} filme(s) em cartaz, {result['coming_soon']} estreia(s) em breve, "
        f"{result['added']} novo(s) no catálogo."
    )


@click.command("sync-books")
@with_appcontext
def sync_books_command():
    """Atualiza "Livros em alta" a partir do Open Library."""
    try:
        result = sync.sync_trending_books(force=True)
    except HTTPException as exc:
        raise click.ClickException(exc.description) from exc
    click.echo(f"{result['count']} livro(s) em alta, {result['added']} novo(s) no catálogo.")


def init_app(app):
    app.cli.add_command(sync_cinemas_command)
    app.cli.add_command(sync_books_command)
