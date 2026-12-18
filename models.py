from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

ALLOWED_STATUS = ("plan_to_watch", "watching", "watched")


def utcnow():
    return datetime.now(timezone.utc)


class Movie(db.Model):
    """Filme do catálogo (compartilhado por todos os usuários)."""

    __tablename__ = "movies"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    director = db.Column(db.String(100), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    genre = db.Column(db.String(50), nullable=False)
    synopsis = db.Column(db.Text, nullable=True)
    poster_url = db.Column(db.String(500), nullable=True)
    in_theaters = db.Column(db.Boolean, nullable=False, default=False)

    def to_dict(self, avg_rating=None, ratings_count=0, entry=None):
        data = {
            "id": self.id,
            "title": self.title,
            "director": self.director,
            "year": self.year,
            "genre": self.genre,
            "synopsis": self.synopsis,
            "poster_url": self.poster_url,
            "in_theaters": bool(self.in_theaters),
            "avg_rating": round(avg_rating, 1) if avg_rating is not None else None,
            "ratings_count": ratings_count or 0,
            "my_status": None,
            "my_rating": None,
        }
        if entry is not None:
            data["my_status"] = entry.status
            data["my_rating"] = entry.rating
        return data


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def to_dict(self):
        return {"id": self.id, "username": self.username}


class UserMovie(db.Model):
    """Relação de um usuário com um filme: status na lista e nota pessoal."""

    __tablename__ = "user_movies"
    __table_args__ = (db.UniqueConstraint("user_id", "movie_id"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    movie_id = db.Column(db.Integer, db.ForeignKey("movies.id"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="plan_to_watch")
    rating = db.Column(db.Float, nullable=True)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


# Colunas adicionadas depois da primeira versão: (nome, DDL usado no ALTER TABLE)
_MOVIE_NEW_COLUMNS = (
    ("synopsis", "TEXT"),
    ("poster_url", "VARCHAR(500)"),
    ("in_theaters", "BOOLEAN NOT NULL DEFAULT 0"),
)


def upgrade_schema():
    """Cria tabelas novas e adiciona colunas que faltam em bancos antigos (SQLite)."""
    db.create_all()
    existing = {c["name"] for c in db.inspect(db.engine).get_columns("movies")}
    with db.engine.begin() as conn:
        for name, ddl in _MOVIE_NEW_COLUMNS:
            if name not in existing:
                conn.exec_driver_sql(f"ALTER TABLE movies ADD COLUMN {name} {ddl}")
