"""Ambiente do Alembic usado pelo Flask-Migrate (`flask db upgrade`, `flask db migrate`)."""

import logging
from logging.config import fileConfig

from alembic import context
from flask import current_app

config = context.config

# Log configurado pelo alembic.ini, sem desligar os loggers que já existem (o do Flask, por exemplo)
if config.config_file_name:
    fileConfig(config.config_file_name, disable_existing_loggers=False)
logger = logging.getLogger("alembic.env")

db = current_app.extensions["migrate"].db
config.set_main_option("sqlalchemy.url", db.engine.url.render_as_string(hide_password=False).replace("%", "%%"))


def run_migrations_offline():
    """Só gera o SQL, sem conectar ao banco (`flask db upgrade --sql`)."""
    context.configure(url=config.get_main_option("sqlalchemy.url"), target_metadata=db.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Aplica as migrações no banco configurado no app."""

    def process_revision_directives(context, revision, directives):
        # `flask db migrate` sem mudança no esquema não cria um arquivo vazio
        if getattr(config.cmd_opts, "autogenerate", False):
            script = directives[0]
            if script.upgrade_ops.is_empty():
                directives[:] = []
                logger.info("Nenhuma mudança no esquema.")

    conf_args = current_app.extensions["migrate"].configure_args
    if conf_args.get("process_revision_directives") is None:
        conf_args["process_revision_directives"] = process_revision_directives

    with db.engine.connect() as connection:
        context.configure(connection=connection, target_metadata=db.metadata, **conf_args)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
