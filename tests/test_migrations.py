"""As migrações (pasta migrations/) criam exatamente o esquema descrito em bookmovie/models.py."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect

from bookmovie import create_app
from bookmovie.extensions import db


def test_migrations_match_the_models(tmp_path):
    app = create_app(
        {"TESTING": True, "SECRET_KEY": "x", "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'm.db').as_posix()}"}
    )
    with app.app_context():
        upgrade()
        with db.engine.connect() as connection:
            context = MigrationContext.configure(connection, opts={"compare_type": True})
            assert compare_metadata(context, db.metadata) == []

        # Desfazer e refazer funciona (útil se uma migração futura precisar ser revertida)
        downgrade(revision="base")
        assert set(inspect(db.engine).get_table_names()) <= {"alembic_version"}
        upgrade()
        assert {"works", "users", "user_works", "app_state"} <= set(inspect(db.engine).get_table_names())
        db.engine.dispose()
