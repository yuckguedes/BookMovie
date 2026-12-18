import os
import re
import secrets
import threading
from datetime import date, datetime, timedelta, timezone
from functools import wraps

from flask import Flask, abort, jsonify, render_template, request, session
from sqlalchemy.orm import aliased
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import openlibrary
import tmdb
from models import ALLOWED_STATUS, KINDS, AppState, User, UserWork, Work, db, upgrade_schema

NOW_PLAYING_MAX_AGE = timedelta(hours=12)
TRENDING_MAX_AGE = timedelta(hours=24)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_sync_lock = threading.Lock()
_trending_lock = threading.Lock()

SORT_KEYS = ("title", "creator", "year", "rating", "genre", "id", "release_date", "trending_rank")
MAX_PER_PAGE = 100
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")

# Campos de texto: tamanho máximo e se pode ficar vazio (vira null)
TEXT_FIELDS = {
    "title": (200, False),
    "creator": (150, False),
    "genre": (50, True),
    "synopsis": (2000, True),
}
REQUIRED_FIELDS = ("kind", "title", "creator")


# ---------------------------------------------------------------- validação

def bad_request(message):
    abort(400, description=message)


def validate_work_payload(data, partial=False):
    """Valida e normaliza o JSON de uma obra. Com partial=True (PATCH) nada é obrigatório."""
    if not isinstance(data, dict):
        bad_request("Corpo da requisição deve ser um objeto JSON.")
    if not partial:
        missing = [k for k in REQUIRED_FIELDS if k not in data]
        if missing:
            bad_request(f"Campos obrigatórios: {', '.join(REQUIRED_FIELDS)}")

    clean = {}

    if "kind" in data:
        if data["kind"] not in KINDS:
            bad_request("'kind' deve ser 'movie' (filme) ou 'book' (livro).")
        clean["kind"] = data["kind"]

    for field, (max_len, optional) in TEXT_FIELDS.items():
        if field not in data:
            continue
        value = data[field]
        if value is None and optional:
            clean[field] = None
            continue
        if not isinstance(value, str):
            bad_request(f"'{field}' deve ser um texto.")
        value = value.strip()
        if not value and not optional:
            bad_request(f"'{field}' não pode ficar vazio.")
        if len(value) > max_len:
            bad_request(f"'{field}' deve ter no máximo {max_len} caracteres.")
        clean[field] = value or None

    if "year" in data:
        year = data["year"]
        if year is not None:
            if isinstance(year, bool) or not isinstance(year, int):
                bad_request("'year' deve ser um número inteiro.")
            max_year = date.today().year + 5
            if not (-3000 <= year <= max_year):
                bad_request(f"'year' deve ser no máximo {max_year}.")
        clean["year"] = year

    if "pages" in data:
        pages = data["pages"]
        if pages is not None:
            if isinstance(pages, bool) or not isinstance(pages, int) or not (1 <= pages <= 20000):
                bad_request("'pages' deve ser um número inteiro entre 1 e 20000.")
        clean["pages"] = pages

    for field in ("cover_url", "backdrop_url"):
        if field not in data:
            continue
        value = data[field]
        if value is not None and not isinstance(value, str):
            bad_request(f"'{field}' deve ser um texto.")
        value = (value or "").strip()
        if value and not value.startswith(("http://", "https://")):
            bad_request(f"'{field}' deve começar com http:// ou https://.")
        if len(value) > 500:
            bad_request(f"'{field}' deve ter no máximo 500 caracteres.")
        clean[field] = value or None

    if "in_theaters" in data:
        if not isinstance(data["in_theaters"], bool):
            bad_request("'in_theaters' deve ser true ou false.")
        clean["in_theaters"] = data["in_theaters"]

    if "coming_soon" in data:
        if not isinstance(data["coming_soon"], bool):
            bad_request("'coming_soon' deve ser true ou false.")
        clean["coming_soon"] = data["coming_soon"]

    if "release_date" in data:
        value = data["release_date"]
        if value is not None and (not isinstance(value, str) or not DATE_RE.match(value)):
            bad_request("'release_date' deve estar no formato AAAA-MM-DD.")
        clean["release_date"] = value

    return clean


def apply_kind_rules(work):
    """Campos que só fazem sentido para um dos tipos."""
    if work.kind == "book":
        work.in_theaters = False
        work.coming_soon = False
    else:
        work.pages = None
        work.trending_rank = None


def validate_entry_payload(data):
    """Valida status/nota pessoais de um usuário para uma obra."""
    if not isinstance(data, dict):
        bad_request("Corpo da requisição deve ser um objeto JSON.")
    if "status" not in data and "rating" not in data:
        bad_request("Informe 'status' e/ou 'rating'.")

    clean = {}
    if "status" in data:
        if data["status"] not in ALLOWED_STATUS:
            bad_request(f"Status inválido. Use: {', '.join(ALLOWED_STATUS)}")
        clean["status"] = data["status"]

    if "rating" in data:
        rating = data["rating"]
        if rating is not None:
            if isinstance(rating, bool) or not isinstance(rating, (int, float)):
                bad_request("'rating' deve ser um número.")
            if not (0 <= rating <= 10):
                bad_request("A nota deve estar entre 0.0 e 10.0.")
            rating = float(rating)
        clean["rating"] = rating
    return clean


def get_json_body():
    data = request.get_json(silent=True)
    if data is None:
        bad_request("Corpo JSON ausente ou inválido.")
    return data


def kind_arg():
    kind = request.args.get("kind") or None
    if kind is not None and kind not in KINDS:
        bad_request("'kind' deve ser 'movie' ou 'book'.")
    return kind


def flag(name):
    return request.args.get(name, "").lower() in ("1", "true", "sim")


# ---------------------------------------------------------------- autenticação

def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    user = db.session.get(User, user_id)
    if user is None:
        session.clear()
    return user


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            abort(401, description="Entre na sua conta para continuar.")
        return view(*args, **kwargs)

    return wrapper


def login_user(user):
    session.clear()
    session.permanent = True
    session["user_id"] = user.id


# ---------------------------------------------------------------- consultas

def work_query(user):
    """Select de (Work, média, nº de notas[, entrada do usuário])."""
    ratings = (
        db.select(
            UserWork.work_id,
            db.func.avg(UserWork.rating).label("avg"),
            db.func.count(UserWork.rating).label("cnt"),
        )
        .group_by(UserWork.work_id)
        .subquery()
    )
    query = db.select(Work, ratings.c.avg, ratings.c.cnt).outerjoin(
        ratings, ratings.c.work_id == Work.id
    )
    entry = None
    if user is not None:
        entry = aliased(UserWork)
        query = query.add_columns(entry).outerjoin(
            entry, db.and_(entry.work_id == Work.id, entry.user_id == user.id)
        )
    return query, ratings, entry


def row_to_dict(row):
    entry = row[3] if len(row) > 3 else None
    return row[0].to_dict(avg_rating=row[1], ratings_count=row[2], entry=entry)


def work_or_404(work_id, user):
    query, _, _ = work_query(user)
    row = db.session.execute(query.where(Work.id == work_id)).first()
    if row is None:
        abort(404, description="Obra não encontrada.")
    return row


def get_work_or_404(work_id):
    work = db.session.get(Work, work_id)
    if work is None:
        abort(404, description="Obra não encontrada.")
    return work


# ---------------------------------------------------------------- app

def load_secret_key(app):
    env_key = os.environ.get("BOOKMOVIE_SECRET_KEY")
    if env_key:
        return env_key
    os.makedirs(app.instance_path, exist_ok=True)
    path = os.path.join(app.instance_path, "secret_key")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def load_env_file(path):
    """Lê um arquivo .env simples (CHAVE=valor por linha) sem sobrescrever variáveis já definidas."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def create_app(config=None):
    app = Flask(__name__)
    load_env_file(os.path.join(app.root_path, ".env"))
    app.config["TMDB_READ_TOKEN"] = os.environ.get("TMDB_READ_TOKEN") or None
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///bookmovie.db"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)
    if config:
        app.config.update(config)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = load_secret_key(app)

    db.init_app(app)
    with app.app_context():
        upgrade_schema()

    register_catalog_routes(app)
    register_external_routes(app)
    register_auth_routes(app)
    register_me_routes(app)
    register_errors(app)

    @app.cli.command("sync-cinemas")
    def sync_cinemas_command():
        """Atualiza os filmes em cartaz no Brasil a partir do TMDB."""
        try:
            result = sync_now_playing(force=True)
        except HTTPException as exc:
            print(exc.description)
            return
        if result.get("reason") == "tmdb_disabled":
            print("TMDB não configurado: coloque TMDB_READ_TOKEN no arquivo .env.")
        else:
            print(
                f"{result['count']} filme(s) em cartaz, {result['coming_soon']} estreia(s) em breve, "
                f"{result['added']} novo(s) no catálogo."
            )

    @app.cli.command("sync-books")
    def sync_books_command():
        """Atualiza os livros em alta da semana a partir do Open Library."""
        try:
            result = sync_trending_books(force=True)
        except HTTPException as exc:
            print(exc.description)
            return
        print(f"{result['count']} livro(s) em alta, {result['added']} novo(s) no catálogo.")

    return app


def register_catalog_routes(app):
    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/works")
    def list_works():
        user = current_user()
        kind = kind_arg()
        genre = request.args.get("genre")
        status = request.args.get("status")
        year = request.args.get("year", type=int)
        q = request.args.get("q")
        sort = request.args.get("sort", "id")
        order = request.args.get("order", "asc")

        if sort not in SORT_KEYS:
            bad_request(f"'sort' inválido. Use: {', '.join(SORT_KEYS)}")
        if order not in ("asc", "desc"):
            bad_request("'order' deve ser 'asc' ou 'desc'.")
        if (status or flag("mine")) and user is None:
            abort(401, description="Entre na sua conta para ver sua lista.")
        if status and status not in ALLOWED_STATUS:
            bad_request(f"Status inválido. Use: {', '.join(ALLOWED_STATUS)}")

        query, ratings, entry = work_query(user)
        if kind:
            query = query.where(Work.kind == kind)
        if genre:
            query = query.where(Work.genre.ilike(f"%{genre}%"))
        if year is not None:
            query = query.where(Work.year == year)
        if q:
            like = f"%{q}%"
            query = query.where(db.or_(Work.title.ilike(like), Work.creator.ilike(like)))
        if flag("in_theaters"):
            query = query.where(Work.in_theaters.is_(True))
        if flag("coming_soon"):
            query = query.where(Work.coming_soon.is_(True))
        if flag("released"):
            query = query.where(Work.coming_soon.is_(False))
        if flag("trending"):
            query = query.where(Work.trending_rank.is_not(None))
        if status:
            query = query.where(entry.status == status)
        elif flag("mine"):
            query = query.where(entry.id.is_not(None))

        column = ratings.c.avg if sort == "rating" else getattr(Work, sort)
        column = column.desc() if order == "desc" else column.asc()
        if sort in ("rating", "year", "genre", "release_date", "trending_rank"):
            column = column.nulls_last()
        query = query.order_by(column, Work.id)

        paginated = "page" in request.args or "per_page" in request.args
        if not paginated:
            return jsonify([row_to_dict(r) for r in db.session.execute(query)]), 200

        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 10, type=int)
        if page < 1 or per_page < 1 or per_page > MAX_PER_PAGE:
            bad_request(f"'page' >= 1 e 'per_page' entre 1 e {MAX_PER_PAGE}.")

        total = db.session.execute(
            db.select(db.func.count()).select_from(query.order_by(None).subquery())
        ).scalar_one()
        rows = db.session.execute(query.limit(per_page).offset((page - 1) * per_page))
        return jsonify(
            {
                "items": [row_to_dict(r) for r in rows],
                "page": page,
                "per_page": per_page,
                "total": total,
            }
        ), 200

    @app.get("/works/stats")
    def work_stats():
        kind = kind_arg()
        only_kind = [Work.kind == kind] if kind else []

        def scalar(stmt):
            return db.session.execute(stmt).scalar_one()

        by_kind = dict(db.session.execute(db.select(Work.kind, db.func.count()).group_by(Work.kind)).all())
        by_genre = dict(
            db.session.execute(
                db.select(Work.genre, db.func.count())
                .where(Work.genre.is_not(None), *only_kind)
                .group_by(Work.genre)
            ).all()
        )
        avg, count = db.session.execute(
            db.select(db.func.avg(UserWork.rating), db.func.count(UserWork.rating))
            .join(Work, Work.id == UserWork.work_id)
            .where(*only_kind)
        ).one()
        return jsonify(
            {
                "total": scalar(db.select(db.func.count(Work.id)).where(*only_kind)),
                "by_kind": {k: by_kind.get(k, 0) for k in KINDS},
                "in_theaters": scalar(db.select(db.func.count(Work.id)).where(Work.in_theaters.is_(True))),
                "by_genre": by_genre,
                "average_rating": round(avg, 2) if avg is not None else None,
                "ratings_count": count,
            }
        ), 200

    @app.get("/works/<int:work_id>")
    def get_work(work_id):
        return jsonify(row_to_dict(work_or_404(work_id, current_user()))), 200

    @app.post("/works")
    @login_required
    def create_work():
        work = Work(**validate_work_payload(get_json_body()))
        apply_kind_rules(work)
        db.session.add(work)
        db.session.commit()
        return jsonify(row_to_dict(work_or_404(work.id, current_user()))), 201

    @app.put("/works/<int:work_id>")
    @login_required
    def replace_work(work_id):
        work = get_work_or_404(work_id)
        clean = validate_work_payload(get_json_body())
        for field in ("year", "genre", "synopsis", "cover_url", "backdrop_url", "pages", "release_date"):
            clean.setdefault(field, None)
        clean.setdefault("in_theaters", False)
        clean.setdefault("coming_soon", False)
        for key, value in clean.items():
            setattr(work, key, value)
        apply_kind_rules(work)
        db.session.commit()
        return jsonify(row_to_dict(work_or_404(work_id, current_user()))), 200

    @app.patch("/works/<int:work_id>")
    @login_required
    def update_work(work_id):
        work = get_work_or_404(work_id)
        for key, value in validate_work_payload(get_json_body(), partial=True).items():
            setattr(work, key, value)
        apply_kind_rules(work)
        db.session.commit()
        return jsonify(row_to_dict(work_or_404(work_id, current_user()))), 200

    @app.delete("/works/<int:work_id>")
    @login_required
    def delete_work(work_id):
        work = get_work_or_404(work_id)
        db.session.execute(db.delete(UserWork).where(UserWork.work_id == work_id))
        db.session.delete(work)
        db.session.commit()
        return jsonify({"message": f"Obra #{work_id} excluída com sucesso."}), 200


# ---------------------------------------------------------------- fontes externas

EXTERNAL_DOWN = {
    "openlibrary": "Não foi possível consultar o Open Library agora. Tente de novo.",
    "tmdb": "Não foi possível consultar o TMDB agora. Tente de novo.",
}
TMDB_ID_RE = re.compile(r"^\d{1,10}$")


def find_matching_manual_movie(movie):
    """Filme cadastrado à mão que é o mesmo do TMDB: mesmo ano e
    mesmo título ou mesmo diretor. Assim o TMDB completa o cadastro em vez de duplicar."""
    if movie.get("year") is None:
        return None
    candidates = db.session.execute(
        db.select(Work).where(Work.kind == "movie", Work.source.is_(None), Work.year == movie["year"])
    ).scalars()
    titles = {t.casefold() for t in (movie.get("title"), movie.get("original_title")) if t}
    first_director = movie["creator"].split(" e ")[0].casefold()
    for work in candidates:
        if work.title.casefold() in titles or first_director in work.creator.casefold():
            return work
    return None


def fetch_external(source, external_id):
    """Busca os dados completos na fonte. Retorna None se não existir; aborta com 502 se a fonte falhar."""
    try:
        if source == "openlibrary":
            return openlibrary.get_book(external_id)
        return tmdb.get_movie(external_id)
    except (openlibrary.OpenLibraryError, tmdb.TMDBError):
        abort(502, description=EXTERNAL_DOWN[source])


def import_external(source, external_id):
    """Importa (ou reaproveita) uma obra de fonte externa. Retorna (work, criada?). Não faz commit."""
    existing = db.session.execute(
        db.select(Work).where(Work.source == source, Work.external_id == external_id)
    ).scalar_one_or_none()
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
            if key not in ("in_theaters", "coming_soon"):
                setattr(work, key, value)
    work.source, work.external_id = source, external_id
    apply_kind_rules(work)
    db.session.flush()
    return work, created


def _is_fresh(key, max_age):
    last = AppState.get(key)
    if not last:
        return False, None
    return datetime.now(timezone.utc) - datetime.fromisoformat(last) < max_age, last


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
                    work.release_date = details.get("release_date")
        except (HTTPException, tmdb.TMDBError):
            continue  # um filme com problema não impede os outros
        works.append(work)
        added += created
    return works, added


def sync_now_playing(force=False):
    """Atualiza, pelo TMDB, os filmes em cartaz e as próximas estreias nos cinemas do Brasil.

    Importa os que ainda não estão no catálogo e desmarca os que saíram da lista.
    Sem force, só roda se a última sincronia tiver mais de NOW_PLAYING_MAX_AGE.
    """
    if not tmdb.is_configured():
        return {"updated": False, "reason": "tmdb_disabled"}
    with _sync_lock:
        fresh, last = _is_fresh("now_playing_synced_at", NOW_PLAYING_MAX_AGE)
        if fresh and not force:
            return {"updated": False, "reason": "fresh", "synced_at": last}
        try:
            playing_ids = tmdb.now_playing(pages=1)
            upcoming_ids = tmdb.upcoming(pages=1)
        except tmdb.TMDBError:
            abort(502, description=EXTERNAL_DOWN["tmdb"])

        playing, added_playing = _import_tmdb_list(playing_ids)
        if not playing:
            db.session.rollback()
            abort(502, description=EXTERNAL_DOWN["tmdb"])
        upcoming, added_upcoming = _import_tmdb_list([i for i in upcoming_ids if i not in playing_ids])

        today = date.today().isoformat()
        playing_set = {w.id for w in playing}
        soon = [w.id for w in upcoming if w.id not in playing_set and (w.release_date or "") > today]

        db.session.execute(
            db.update(Work)
            .where(Work.kind == "movie")
            .values(in_theaters=Work.id.in_(playing_set), coming_soon=Work.id.in_(soon))
        )
        now = datetime.now(timezone.utc).isoformat()
        AppState.set("now_playing_synced_at", now)
        db.session.commit()
        return {
            "updated": True,
            "count": len(playing_set),
            "coming_soon": len(soon),
            "added": added_playing + added_upcoming,
            "synced_at": now,
        }


def sync_trending_books(force=False):
    """Atualiza os livros em alta da semana pelo Open Library (no máximo 1 vez a cada 24 h, sem force)."""
    with _trending_lock:
        fresh, last = _is_fresh("trending_books_synced_at", TRENDING_MAX_AGE)
        if fresh and not force:
            return {"updated": False, "reason": "fresh", "synced_at": last}
        try:
            books = openlibrary.trending(limit=20)
        except openlibrary.OpenLibraryError:
            abort(502, description=EXTERNAL_DOWN["openlibrary"])

        ranked, added = [], 0
        for book in books:
            work = db.session.execute(
                db.select(Work).where(Work.source == "openlibrary", Work.external_id == book["external_id"])
            ).scalar_one_or_none()
            if work is None:
                try:
                    clean = validate_work_payload(book)
                except HTTPException:
                    continue
                work = Work(**clean)
                work.source, work.external_id = "openlibrary", book["external_id"]
                db.session.add(work)
                db.session.flush()
                added += 1
            ranked.append(work.id)

        db.session.execute(db.update(Work).where(Work.kind == "book").values(trending_rank=None))
        for rank, work_id in enumerate(dict.fromkeys(ranked), start=1):
            db.session.execute(db.update(Work).where(Work.id == work_id).values(trending_rank=rank))
        now = datetime.now(timezone.utc).isoformat()
        AppState.set("trending_books_synced_at", now)
        db.session.commit()
        return {"updated": True, "count": len(set(ranked)), "added": added, "synced_at": now}


def register_external_routes(app):
    def catalog_ids(source, external_ids):
        if not external_ids:
            return {}
        rows = db.session.execute(
            db.select(Work.external_id, Work.id).where(
                Work.source == source, Work.external_id.in_(external_ids)
            )
        ).all()
        return dict(rows)

    def search_query():
        q = (request.args.get("q") or "").strip()
        if len(q) < 2:
            bad_request("Digite pelo menos 2 caracteres para buscar.")
        return q[:200]

    @app.get("/config")
    def public_config():
        return jsonify(
            {
                "tmdb_enabled": tmdb.is_configured(),
                "now_playing_synced_at": AppState.get("now_playing_synced_at"),
                "trending_books_synced_at": AppState.get("trending_books_synced_at"),
            }
        ), 200

    @app.get("/external/books/search")
    def search_external_books():
        q = search_query()
        try:
            results = openlibrary.search_books(q)
        except openlibrary.OpenLibraryError:
            abort(502, description=EXTERNAL_DOWN["openlibrary"])
        existing = catalog_ids("openlibrary", [r["external_id"] for r in results])
        for r in results:
            r["in_catalog_id"] = existing.get(r["external_id"])
        return jsonify({"results": results}), 200

    @app.get("/external/movies/search")
    def search_external_movies():
        q = search_query()
        if not tmdb.is_configured():
            abort(503, description="A busca de filmes precisa do token do TMDB no arquivo .env.")
        try:
            results = tmdb.search_movies(q)
        except tmdb.TMDBError:
            abort(502, description=EXTERNAL_DOWN["tmdb"])
        existing = catalog_ids("tmdb", [r["external_id"] for r in results])
        for r in results:
            r["in_catalog_id"] = existing.get(r["external_id"])
        return jsonify({"results": results}), 200

    @app.post("/works/import")
    @login_required
    def import_work():
        data = get_json_body()
        source = data.get("source") if isinstance(data, dict) else None
        external_id = data.get("external_id") if isinstance(data, dict) else None
        if source not in ("openlibrary", "tmdb") or not isinstance(external_id, str):
            bad_request("Informe 'source' (openlibrary ou tmdb) e o 'external_id' da obra.")
        if source == "tmdb":
            if not tmdb.is_configured():
                abort(503, description="A importação de filmes precisa do token do TMDB no arquivo .env.")
            if not TMDB_ID_RE.match(external_id):
                abort(404, description="Obra não encontrada na fonte externa.")

        work, created = import_external(source, external_id)
        db.session.commit()
        return jsonify(row_to_dict(work_or_404(work.id, current_user()))), 201 if created else 200

    @app.post("/tmdb/sync-now-playing")
    def sync_now_playing_route():
        data = request.get_json(silent=True) or {}
        force = isinstance(data, dict) and data.get("force") is True
        if force and current_user() is None:
            abort(401, description="Entre na sua conta para forçar a atualização.")
        return jsonify(sync_now_playing(force=force)), 200

    @app.post("/openlibrary/sync-trending")
    def sync_trending_route():
        data = request.get_json(silent=True) or {}
        force = isinstance(data, dict) and data.get("force") is True
        if force and current_user() is None:
            abort(401, description="Entre na sua conta para forçar a atualização.")
        return jsonify(sync_trending_books(force=force)), 200

    @app.get("/works/<int:work_id>/extras")
    def work_extras(work_id):
        """Informações extras buscadas na hora na fonte: filmes (duração, elenco, trailer);
        livros importados sem sinopse ou gênero são completados e salvos."""
        work = get_work_or_404(work_id)
        result = {}
        if work.source == "tmdb" and tmdb.is_configured():
            try:
                result.update(tmdb.get_extras(work.external_id))
            except tmdb.TMDBError:
                abort(502, description=EXTERNAL_DOWN["tmdb"])
        elif work.source == "openlibrary" and (work.synopsis is None or work.genre is None):
            try:
                details = openlibrary.get_work_details(work.external_id)
            except openlibrary.OpenLibraryError:
                abort(502, description=EXTERNAL_DOWN["openlibrary"])
            if details:
                if work.synopsis is None:
                    work.synopsis = details["synopsis"]
                if work.genre is None:
                    work.genre = details["genre"]
                db.session.commit()
                result["work"] = row_to_dict(work_or_404(work_id, current_user()))
        return jsonify(result), 200


def register_auth_routes(app):
    def read_credentials():
        data = get_json_body()
        username = data.get("username") if isinstance(data, dict) else None
        password = data.get("password") if isinstance(data, dict) else None
        if not isinstance(username, str) or not isinstance(password, str):
            bad_request("Informe 'username' e 'password'.")
        return username.strip(), password

    @app.post("/auth/register")
    def register():
        username, password = read_credentials()
        if not USERNAME_RE.match(username):
            bad_request("Usuário deve ter 3 a 30 caracteres: letras, números, _ . ou -")
        if not (6 <= len(password) <= 128):
            bad_request("A senha deve ter entre 6 e 128 caracteres.")
        taken = db.session.execute(
            db.select(User.id).where(db.func.lower(User.username) == username.lower())
        ).first()
        if taken:
            abort(409, description="Esse nome de usuário já está em uso.")
        user = User(username=username, password_hash=generate_password_hash(password))
        db.session.add(user)
        db.session.commit()
        login_user(user)
        return jsonify({"user": user.to_dict()}), 201

    @app.post("/auth/login")
    def login():
        username, password = read_credentials()
        user = db.session.execute(
            db.select(User).where(db.func.lower(User.username) == username.lower())
        ).scalar_one_or_none()
        if user is None or not check_password_hash(user.password_hash, password):
            abort(401, description="Usuário ou senha inválidos.")
        login_user(user)
        return jsonify({"user": user.to_dict()}), 200

    @app.post("/auth/logout")
    def logout():
        session.clear()
        return jsonify({"message": "Você saiu da sua conta."}), 200

    @app.get("/auth/me")
    def me():
        user = current_user()
        return jsonify({"user": user.to_dict() if user else None}), 200


def register_me_routes(app):
    @app.put("/me/works/<int:work_id>")
    @login_required
    def set_entry(work_id):
        user = current_user()
        get_work_or_404(work_id)
        clean = validate_entry_payload(get_json_body())
        entry = db.session.execute(
            db.select(UserWork).where(UserWork.user_id == user.id, UserWork.work_id == work_id)
        ).scalar_one_or_none()
        if entry is None:
            # Dar nota sem escolher status significa que a pessoa já viu/leu.
            default_status = "done" if clean.get("rating") is not None else "want"
            entry = UserWork(user_id=user.id, work_id=work_id, status=default_status)
            db.session.add(entry)
        for key, value in clean.items():
            setattr(entry, key, value)
        db.session.commit()
        return jsonify(row_to_dict(work_or_404(work_id, user))), 200

    @app.delete("/me/works/<int:work_id>")
    @login_required
    def remove_entry(work_id):
        user = current_user()
        get_work_or_404(work_id)
        db.session.execute(
            db.delete(UserWork).where(UserWork.user_id == user.id, UserWork.work_id == work_id)
        )
        db.session.commit()
        return jsonify(row_to_dict(work_or_404(work_id, user))), 200

    @app.get("/me/stats")
    @login_required
    def my_stats():
        user = current_user()
        kind = kind_arg()
        only_kind = [Work.kind == kind] if kind else []
        rows = db.session.execute(
            db.select(Work.kind, UserWork.status, db.func.count())
            .join(Work, Work.id == UserWork.work_id)
            .where(UserWork.user_id == user.id)
            .group_by(Work.kind, UserWork.status)
        ).all()
        by_kind = {k: {s: 0 for s in ALLOWED_STATUS} for k in KINDS}
        for k, s, n in rows:
            if k in by_kind and s in by_kind[k]:
                by_kind[k][s] = n
        selected = [by_kind[kind]] if kind else list(by_kind.values())
        by_status = {s: sum(d[s] for d in selected) for s in ALLOWED_STATUS}

        avg, count = db.session.execute(
            db.select(db.func.avg(UserWork.rating), db.func.count(UserWork.rating))
            .join(Work, Work.id == UserWork.work_id)
            .where(UserWork.user_id == user.id, *only_kind)
        ).one()
        return jsonify(
            {
                "by_status": by_status,
                "by_kind": by_kind,
                "rated": count,
                "average_rating": round(avg, 2) if avg is not None else None,
            }
        ), 200


def register_errors(app):
    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        return jsonify({"error": err.name, "message": err.description}), err.code

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        db.session.rollback()
        app.logger.exception("Erro inesperado")
        return jsonify(
            {"error": "Internal Server Error", "message": "Erro interno do servidor."}
        ), 500


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
