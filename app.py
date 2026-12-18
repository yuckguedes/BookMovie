import os
import re
import secrets
from datetime import date, timedelta
from functools import wraps

from flask import Flask, abort, jsonify, render_template, request, session
from sqlalchemy.orm import aliased
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from models import ALLOWED_STATUS, Movie, User, UserMovie, db, upgrade_schema
from seed import seed_movies

SORT_KEYS = ("title", "director", "year", "rating", "genre", "id")
MAX_PER_PAGE = 100

# Campo de texto -> (tamanho máximo, obrigatório)
STRING_FIELDS = {"title": 150, "director": 100, "genre": 50}
REQUIRED_FIELDS = ("title", "director", "year", "genre")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")


# ---------------------------------------------------------------- validação

def validate_movie_payload(data, partial=False):
    """Valida e normaliza o JSON de um filme do catálogo.

    Retorna um dict só com os campos válidos. Aborta com 400 se algo estiver errado.
    Com partial=True (PATCH) os campos obrigatórios não precisam estar presentes.
    """
    if not isinstance(data, dict):
        abort(400, description="Corpo da requisição deve ser um objeto JSON.")

    if not partial:
        missing = [k for k in REQUIRED_FIELDS if k not in data]
        if missing:
            abort(400, description=f"Campos obrigatórios: {', '.join(REQUIRED_FIELDS)}")

    clean = {}

    for field, max_len in STRING_FIELDS.items():
        if field in data:
            value = data[field]
            if not isinstance(value, str) or not value.strip():
                abort(400, description=f"'{field}' deve ser um texto não vazio.")
            value = value.strip()
            if len(value) > max_len:
                abort(400, description=f"'{field}' deve ter no máximo {max_len} caracteres.")
            clean[field] = value

    if "year" in data:
        year = data["year"]
        if isinstance(year, bool) or not isinstance(year, int):
            abort(400, description="'year' deve ser um número inteiro.")
        max_year = date.today().year + 5
        if not (1888 <= year <= max_year):
            abort(400, description=f"'year' deve estar entre 1888 e {max_year}.")
        clean["year"] = year

    if "synopsis" in data:
        value = data["synopsis"]
        if value is not None and not isinstance(value, str):
            abort(400, description="'synopsis' deve ser um texto.")
        value = (value or "").strip()
        if len(value) > 1000:
            abort(400, description="'synopsis' deve ter no máximo 1000 caracteres.")
        clean["synopsis"] = value or None

    if "poster_url" in data:
        value = data["poster_url"]
        if value is not None and not isinstance(value, str):
            abort(400, description="'poster_url' deve ser um texto.")
        value = (value or "").strip()
        if value and not value.startswith(("http://", "https://")):
            abort(400, description="'poster_url' deve começar com http:// ou https://.")
        if len(value) > 500:
            abort(400, description="'poster_url' deve ter no máximo 500 caracteres.")
        clean["poster_url"] = value or None

    if "in_theaters" in data:
        if not isinstance(data["in_theaters"], bool):
            abort(400, description="'in_theaters' deve ser true ou false.")
        clean["in_theaters"] = data["in_theaters"]

    return clean


def validate_entry_payload(data):
    """Valida status/nota pessoais de um usuário para um filme."""
    if not isinstance(data, dict):
        abort(400, description="Corpo da requisição deve ser um objeto JSON.")
    if "status" not in data and "rating" not in data:
        abort(400, description="Informe 'status' e/ou 'rating'.")

    clean = {}
    if "status" in data:
        if data["status"] not in ALLOWED_STATUS:
            abort(400, description=f"Status inválido. Use: {', '.join(ALLOWED_STATUS)}")
        clean["status"] = data["status"]

    if "rating" in data:
        rating = data["rating"]
        if rating is None:
            clean["rating"] = None
        else:
            if isinstance(rating, bool) or not isinstance(rating, (int, float)):
                abort(400, description="'rating' deve ser um número.")
            if not (0 <= rating <= 10):
                abort(400, description="A nota deve estar entre 0.0 e 10.0.")
            clean["rating"] = float(rating)
    return clean


def get_json_body():
    data = request.get_json(silent=True)
    if data is None:
        abort(400, description="Corpo JSON ausente ou inválido.")
    return data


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

def movie_query(user):
    """Select de (Movie, média, nº de notas[, entrada do usuário])."""
    ratings = (
        db.select(
            UserMovie.movie_id,
            db.func.avg(UserMovie.rating).label("avg"),
            db.func.count(UserMovie.rating).label("cnt"),
        )
        .group_by(UserMovie.movie_id)
        .subquery()
    )
    query = db.select(Movie, ratings.c.avg, ratings.c.cnt).outerjoin(
        ratings, ratings.c.movie_id == Movie.id
    )
    entry = None
    if user is not None:
        entry = aliased(UserMovie)
        query = query.add_columns(entry).outerjoin(
            entry, db.and_(entry.movie_id == Movie.id, entry.user_id == user.id)
        )
    return query, ratings, entry


def row_to_dict(row):
    movie, avg, cnt = row[0], row[1], row[2]
    entry = row[3] if len(row) > 3 else None
    return movie.to_dict(avg_rating=avg, ratings_count=cnt, entry=entry)


def movie_or_404(movie_id, user):
    query, _, _ = movie_query(user)
    row = db.session.execute(query.where(Movie.id == movie_id)).first()
    if row is None:
        abort(404, description="Filme não encontrado.")
    return row


def flag(name):
    return request.args.get(name, "").lower() in ("1", "true", "sim")


# ---------------------------------------------------------------- app

def load_secret_key(app):
    env_key = os.environ.get("GEFILMES_SECRET_KEY")
    if env_key:
        return env_key
    os.makedirs(app.instance_path, exist_ok=True)
    path = os.path.join(app.instance_path, "secret_key")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def create_app(config=None):
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///movies.db"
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

    register_routes(app)
    register_auth_routes(app)
    register_me_routes(app)
    register_errors(app)

    @app.cli.command("seed")
    def seed_command():
        """Adiciona os filmes de exemplo ao catálogo."""
        print(f"{seed_movies()} filme(s) adicionado(s).")

    return app


def register_routes(app):
    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/movies")
    def list_movies():
        user = current_user()
        genre = request.args.get("genre")
        status = request.args.get("status")
        year = request.args.get("year", type=int)
        q = request.args.get("q")
        sort = request.args.get("sort", "id")
        order = request.args.get("order", "asc")

        if sort not in SORT_KEYS:
            abort(400, description=f"'sort' inválido. Use: {', '.join(SORT_KEYS)}")
        if order not in ("asc", "desc"):
            abort(400, description="'order' deve ser 'asc' ou 'desc'.")
        if (status or flag("mine")) and user is None:
            abort(401, description="Entre na sua conta para ver sua lista.")
        if status and status not in ALLOWED_STATUS:
            abort(400, description=f"Status inválido. Use: {', '.join(ALLOWED_STATUS)}")

        query, ratings, entry = movie_query(user)
        if genre:
            query = query.where(Movie.genre.ilike(f"%{genre}%"))
        if year is not None:
            query = query.where(Movie.year == year)
        if q:
            like = f"%{q}%"
            query = query.where(db.or_(Movie.title.ilike(like), Movie.director.ilike(like)))
        if flag("in_theaters"):
            query = query.where(Movie.in_theaters.is_(True))
        if status:
            query = query.where(entry.status == status)
        elif flag("mine"):
            query = query.where(entry.id.is_not(None))

        column = ratings.c.avg if sort == "rating" else getattr(Movie, sort)
        column = column.desc() if order == "desc" else column.asc()
        if sort == "rating":
            column = column.nulls_last()
        query = query.order_by(column, Movie.id)

        paginated = "page" in request.args or "per_page" in request.args
        if not paginated:
            return jsonify([row_to_dict(r) for r in db.session.execute(query)]), 200

        page = request.args.get("page", 1, type=int)
        per_page = request.args.get("per_page", 10, type=int)
        if page < 1 or per_page < 1 or per_page > MAX_PER_PAGE:
            abort(400, description=f"'page' >= 1 e 'per_page' entre 1 e {MAX_PER_PAGE}.")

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

    @app.get("/movies/stats")
    def movie_stats():
        total = db.session.execute(db.select(db.func.count(Movie.id))).scalar_one()
        in_theaters = db.session.execute(
            db.select(db.func.count(Movie.id)).where(Movie.in_theaters.is_(True))
        ).scalar_one()
        by_genre = dict(
            db.session.execute(
                db.select(Movie.genre, db.func.count()).group_by(Movie.genre)
            ).all()
        )
        avg, count = db.session.execute(
            db.select(db.func.avg(UserMovie.rating), db.func.count(UserMovie.rating))
        ).one()
        return jsonify(
            {
                "total": total,
                "in_theaters": in_theaters,
                "by_genre": by_genre,
                "average_rating": round(avg, 2) if avg is not None else None,
                "ratings_count": count,
            }
        ), 200

    @app.get("/movies/<int:movie_id>")
    def get_movie(movie_id):
        return jsonify(row_to_dict(movie_or_404(movie_id, current_user()))), 200

    @app.post("/movies")
    @login_required
    def create_movie():
        movie = Movie(**validate_movie_payload(get_json_body()))
        db.session.add(movie)
        db.session.commit()
        return jsonify(row_to_dict(movie_or_404(movie.id, current_user()))), 201

    @app.put("/movies/<int:movie_id>")
    @login_required
    def replace_movie(movie_id):
        movie = db.session.get(Movie, movie_id) or abort(404, description="Filme não encontrado.")
        clean = validate_movie_payload(get_json_body())
        clean.setdefault("synopsis", None)
        clean.setdefault("poster_url", None)
        clean.setdefault("in_theaters", False)
        for key, value in clean.items():
            setattr(movie, key, value)
        db.session.commit()
        return jsonify(row_to_dict(movie_or_404(movie_id, current_user()))), 200

    @app.patch("/movies/<int:movie_id>")
    @login_required
    def update_movie(movie_id):
        movie = db.session.get(Movie, movie_id) or abort(404, description="Filme não encontrado.")
        for key, value in validate_movie_payload(get_json_body(), partial=True).items():
            setattr(movie, key, value)
        db.session.commit()
        return jsonify(row_to_dict(movie_or_404(movie_id, current_user()))), 200

    @app.delete("/movies/<int:movie_id>")
    @login_required
    def delete_movie(movie_id):
        movie = db.session.get(Movie, movie_id) or abort(404, description="Filme não encontrado.")
        db.session.execute(db.delete(UserMovie).where(UserMovie.movie_id == movie_id))
        db.session.delete(movie)
        db.session.commit()
        return jsonify({"message": f"Filme #{movie_id} excluído com sucesso."}), 200


def register_auth_routes(app):
    def read_credentials():
        data = get_json_body()
        username = data.get("username") if isinstance(data, dict) else None
        password = data.get("password") if isinstance(data, dict) else None
        if not isinstance(username, str) or not isinstance(password, str):
            abort(400, description="Informe 'username' e 'password'.")
        return username.strip(), password

    @app.post("/auth/register")
    def register():
        username, password = read_credentials()
        if not USERNAME_RE.match(username):
            abort(400, description="Usuário deve ter 3 a 30 caracteres: letras, números, _ . ou -")
        if not (6 <= len(password) <= 128):
            abort(400, description="A senha deve ter entre 6 e 128 caracteres.")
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
    @app.put("/me/movies/<int:movie_id>")
    @login_required
    def set_entry(movie_id):
        user = current_user()
        if db.session.get(Movie, movie_id) is None:
            abort(404, description="Filme não encontrado.")
        clean = validate_entry_payload(get_json_body())
        entry = db.session.execute(
            db.select(UserMovie).where(
                UserMovie.user_id == user.id, UserMovie.movie_id == movie_id
            )
        ).scalar_one_or_none()
        if entry is None:
            # Dar nota sem escolher status significa que a pessoa já assistiu.
            default_status = "watched" if clean.get("rating") is not None else "plan_to_watch"
            entry = UserMovie(user_id=user.id, movie_id=movie_id, status=default_status)
            db.session.add(entry)
        for key, value in clean.items():
            setattr(entry, key, value)
        db.session.commit()
        return jsonify(row_to_dict(movie_or_404(movie_id, user))), 200

    @app.delete("/me/movies/<int:movie_id>")
    @login_required
    def remove_entry(movie_id):
        user = current_user()
        if db.session.get(Movie, movie_id) is None:
            abort(404, description="Filme não encontrado.")
        db.session.execute(
            db.delete(UserMovie).where(
                UserMovie.user_id == user.id, UserMovie.movie_id == movie_id
            )
        )
        db.session.commit()
        return jsonify(row_to_dict(movie_or_404(movie_id, user))), 200

    @app.get("/me/stats")
    @login_required
    def my_stats():
        user = current_user()
        by_status = dict(
            db.session.execute(
                db.select(UserMovie.status, db.func.count())
                .where(UserMovie.user_id == user.id)
                .group_by(UserMovie.status)
            ).all()
        )
        avg, count = db.session.execute(
            db.select(db.func.avg(UserMovie.rating), db.func.count(UserMovie.rating)).where(
                UserMovie.user_id == user.id
            )
        ).one()
        return jsonify(
            {
                "by_status": {s: by_status.get(s, 0) for s in ALLOWED_STATUS},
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
