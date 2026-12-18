from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

KINDS = ("movie", "book")
# Status genéricos; a interface mostra o rótulo de acordo com o tipo
# (ex.: "want" = "Quero ver" para filme, "Quero ler" para livro).
ALLOWED_STATUS = ("want", "in_progress", "done")


def utcnow():
    return datetime.now(timezone.utc)


class Work(db.Model):
    """Obra do catálogo (filme ou livro), compartilhada por todos os usuários."""

    __tablename__ = "works"
    __table_args__ = (db.UniqueConstraint("source", "external_id"),)

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(10), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    creator = db.Column(db.String(150), nullable=False)  # direção (filme) ou autoria (livro)
    year = db.Column(db.Integer, nullable=True)
    genre = db.Column(db.String(50), nullable=True)
    synopsis = db.Column(db.Text, nullable=True)
    cover_url = db.Column(db.String(500), nullable=True)
    backdrop_url = db.Column(db.String(500), nullable=True)  # imagem larga (destaque da tela inicial)
    pages =db.Column(db.Integer, nullable=True)  # só livros
    in_theaters = db.Column(db.Boolean, nullable=False, default=False, server_default="0")  # só filmes
    coming_soon = db.Column(db.Boolean, nullable=False, default=False, server_default="0")  # só filmes: estreia em breve no Brasil
    release_date = db.Column(db.String(10), nullable=True)  # AAAA-MM-DD; filmes: estreia no Brasil
    trending_rank = db.Column(db.Integer, nullable=True)  # só livros: posição em "em alta" (1 = primeiro)
    # Origem dos dados quando importado de uma fonte externa (ex.: "openlibrary", "/works/OL45883W")
    source = db.Column(db.String(20), nullable=True)
    external_id = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def to_dict(self, avg_rating=None, ratings_count=0, entry=None):
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "creator": self.creator,
            "year": self.year,
            "genre": self.genre,
            "synopsis": self.synopsis,
            "cover_url": self.cover_url,
            "backdrop_url": self.backdrop_url,
            "pages": self.pages,
            "in_theaters": bool(self.in_theaters),
            "coming_soon": bool(self.coming_soon),
            "release_date": self.release_date,
            "trending_rank": self.trending_rank,
            "source": self.source,
            "external_id": self.external_id,
            "avg_rating": round(avg_rating, 1) if avg_rating is not None else None,
            "ratings_count": ratings_count or 0,
            "my_status": entry.status if entry is not None else None,
            "my_rating": entry.rating if entry is not None else None,
        }


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def to_dict(self):
        return {"id": self.id, "username": self.username}


class UserWork(db.Model):
    """Relação de um usuário com uma obra: status na lista e nota pessoal."""

    __tablename__ = "user_works"
    __table_args__ = (db.UniqueConstraint("user_id", "work_id"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    work_id = db.Column(db.Integer, db.ForeignKey("works.id"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="want")
    rating = db.Column(db.Float, nullable=True)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class AppState(db.Model):
    """Valores internos do sistema (ex.: quando 'Em cartaz' foi sincronizado pela última vez)."""

    __tablename__ = "app_state"

    key = db.Column(db.String(50), primary_key=True)
    value = db.Column(db.String(200), nullable=True)

    @staticmethod
    def get(key):
        row = db.session.get(AppState, key)
        return row.value if row else None

    @staticmethod
    def set(key, value):
        row = db.session.get(AppState, key) or AppState(key=key)
        row.value = value
        db.session.add(row)


# ---------------------------------------------------------------- migração

# Colunas adicionadas em `works` depois da criação da tabela: (nome, DDL do ALTER TABLE)
_WORK_NEW_COLUMNS = (
    ("backdrop_url", "VARCHAR(500)"),
    ("coming_soon", "BOOLEAN NOT NULL DEFAULT 0"),
    ("release_date", "VARCHAR(10)"),
    ("trending_rank", "INTEGER"),
)

def _table_columns(name):
    inspector = db.inspect(db.engine)
    if not inspector.has_table(name):
        return None
    return {c["name"] for c in inspector.get_columns(name)}


def upgrade_schema():
    """Cria as tabelas e migra dados da versão antiga (só filmes) quando existir.

    Versão antiga: tabelas `movies` e `user_movies`. Os dados são copiados para
    `works`/`user_works` mantendo os mesmos IDs, e as tabelas antigas são
    renomeadas para `legacy_movies`/`legacy_user_movies` (não são apagadas).
    """
    db.create_all()

    work_cols = _table_columns("works")
    with db.engine.begin() as conn:
        for name, ddl in _WORK_NEW_COLUMNS:
            if name not in work_cols:
                conn.exec_driver_sql(f"ALTER TABLE works ADD COLUMN {name} {ddl}")

    movie_cols = _table_columns("movies")
    if movie_cols is None:
        return
    has_works = db.session.execute(db.select(db.func.count(Work.id))).scalar_one() > 0
    if has_works:
        return

    def col(name, fallback="NULL"):
        return name if name in movie_cols else fallback

    with db.engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO works (id, kind, title, creator, year, genre, synopsis, cover_url,"
            " pages, in_theaters, created_at) "
            f"SELECT id, 'movie', title, director, year, genre, {col('synopsis')},"
            f" {col('poster_url')}, NULL, COALESCE({col('in_theaters', '0')}, 0), CURRENT_TIMESTAMP"
            " FROM movies"
        )
        if _table_columns("user_movies") is not None:
            conn.exec_driver_sql(
                "INSERT INTO user_works (id, user_id, work_id, status, rating, updated_at) "
                "SELECT id, user_id, movie_id,"
                " CASE status WHEN 'plan_to_watch' THEN 'want'"
                "  WHEN 'watching' THEN 'in_progress' WHEN 'watched' THEN 'done' ELSE 'want' END,"
                " rating, updated_at FROM user_movies"
            )
            conn.exec_driver_sql("ALTER TABLE user_movies RENAME TO legacy_user_movies")
        conn.exec_driver_sql("ALTER TABLE movies RENAME TO legacy_movies")
