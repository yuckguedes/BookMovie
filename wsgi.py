"""Ponto de entrada para servidores WSGI de produção (ex.: `waitress-serve --port 8000 wsgi:app`).

Em desenvolvimento use `flask run --debug` (o arquivo .flaskenv já aponta para o pacote).
"""

from dotenv import load_dotenv

load_dotenv()  # TMDB_READ_TOKEN e outras variáveis do arquivo .env

from bookmovie import create_app  # noqa: E402

app = create_app()
