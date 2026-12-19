# Imagem de produção do BookMovie: gunicorn servindo o app, banco SQLite no volume /app/instance.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FLASK_APP=bookmovie

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY bookmovie ./bookmovie
COPY migrations ./migrations
COPY wsgi.py .

# Roda sem privilégios de administrador; só a pasta de dados é gravável
RUN useradd --create-home --uid 1000 bookmovie \
    && mkdir instance && chown bookmovie:bookmovie instance
USER bookmovie

VOLUME /app/instance
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT', '8000'), timeout=4)"]

# Atualiza o banco e sobe o servidor. Um processo com várias threads: o SQLite e o limite de
# tentativas de login (guardado na memória) funcionam melhor assim. PORT vem da hospedagem, se ela definir.
CMD ["sh", "-c", "flask db upgrade && exec gunicorn --workers 1 --threads 8 --bind 0.0.0.0:${PORT:-8000} --access-logfile - wsgi:app"]
