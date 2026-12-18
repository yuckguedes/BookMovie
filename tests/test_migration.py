"""Migração automática de bancos da versão anterior (só filmes) para obras."""

import sqlite3

from app import create_app
from models import UserWork, Work, db

OLD_SCHEMA = """
CREATE TABLE movies (
    id INTEGER PRIMARY KEY, title VARCHAR(150) NOT NULL, director VARCHAR(100) NOT NULL,
    year INTEGER NOT NULL, genre VARCHAR(50) NOT NULL, status VARCHAR(20), rating FLOAT,
    synopsis TEXT, poster_url VARCHAR(500), in_theaters BOOLEAN NOT NULL DEFAULT 0
);
CREATE TABLE users (
    id INTEGER PRIMARY KEY, username VARCHAR(30) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL, created_at DATETIME NOT NULL
);
CREATE TABLE user_movies (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, movie_id INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL, rating FLOAT, updated_at DATETIME NOT NULL
);
INSERT INTO movies VALUES (7, 'A Origem', 'Christopher Nolan', 2010, 'Ficção Científica', NULL, NULL, 'Sonhos', 'https://x/p.jpg', 1);
INSERT INTO users VALUES (1, 'ana', 'hash', '2026-01-01 00:00:00');
INSERT INTO user_movies VALUES (1, 1, 7, 'watching', 9.5, '2026-01-01 00:00:00');
"""


def test_old_database_is_migrated(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(OLD_SCHEMA)

    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}", "SECRET_KEY": "x"})
    with app.app_context():
        work = db.session.get(Work, 7)
        assert (work.kind, work.title, work.creator, work.cover_url, work.in_theaters) == (
            "movie", "A Origem", "Christopher Nolan", "https://x/p.jpg", True)
        entry = db.session.execute(db.select(UserWork)).scalar_one()
        assert (entry.user_id, entry.work_id, entry.status, entry.rating) == (1, 7, "in_progress", 9.5)
        tables = set(db.inspect(db.engine).get_table_names())
        assert {"legacy_movies", "legacy_user_movies"} <= tables
        assert "movies" not in tables
        db.engine.dispose()

    # Rodar de novo não duplica nada
    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}", "SECRET_KEY": "x"})
    with app.app_context():
        assert db.session.execute(db.select(db.func.count(Work.id))).scalar_one() == 1
        db.engine.dispose()
