"""Tabelas do banco (SQLAlchemy 2.0, estilo tipado). Alterações aqui pedem uma migração:
`flask db migrate -m "descrição"` e depois `flask db upgrade`."""

from datetime import UTC, date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

KINDS = ("movie", "book")
# Status genéricos; a interface mostra o rótulo de acordo com o tipo
# (ex.: "want" = "Quero ver" para filme, "Quero ler" para livro).
STATUSES = ("want", "in_progress", "done")
SOURCES = ("tmdb", "openlibrary")


def utcnow():
    return datetime.now(UTC)


class Work(db.Model):
    """Obra do catálogo (filme ou livro), compartilhada por todos os usuários."""

    __tablename__ = "works"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), index=True)
    title: Mapped[str] = mapped_column(String(200))
    creator: Mapped[str] = mapped_column(String(150))  # direção (filme) ou autoria (livro)
    year: Mapped[int | None]
    genre: Mapped[str | None] = mapped_column(String(50))
    synopsis: Mapped[str | None] = mapped_column(Text)
    cover_url: Mapped[str | None] = mapped_column(String(500))
    backdrop_url: Mapped[str | None] = mapped_column(String(500))  # imagem larga (destaques)
    pages: Mapped[int | None]  # só livros
    in_theaters: Mapped[bool] = mapped_column(default=False, server_default=false())  # só filmes
    coming_soon: Mapped[bool] = mapped_column(default=False, server_default=false())  # só filmes
    release_date: Mapped[date | None] = mapped_column(Date)  # filmes: estreia nos cinemas do Brasil
    trending_rank: Mapped[int | None]  # só livros: posição em "em alta" (1 = primeiro)
    # Origem dos dados quando importado (ex.: "openlibrary" + "/works/OL45883W")
    source: Mapped[str | None] = mapped_column(String(20))
    external_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    entries: Mapped[list["UserWork"]] = relationship(
        back_populates="work", cascade="all, delete-orphan", passive_deletes=True
    )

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
            "release_date": self.release_date.isoformat() if self.release_date else None,
            "trending_rank": self.trending_rank,
            "source": self.source,
            "external_id": self.external_id,
            "avg_rating": round(avg_rating, 1) if avg_rating is not None else None,
            "ratings_count": ratings_count or 0,
            "my_status": entry.status if entry is not None else None,
            "my_rating": entry.rating if entry is not None else None,
            "my_review": entry.review if entry is not None else None,
        }


class User(db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(30), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    entries: Mapped[list["UserWork"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {"id": self.id, "username": self.username}

    def public_dict(self):
        return {"username": self.username, "member_since": self.created_at.date().isoformat()}


class UserWork(db.Model):
    """Relação de um usuário com uma obra: status na lista e nota pessoal."""

    __tablename__ = "user_works"
    __table_args__ = (UniqueConstraint("user_id", "work_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    work_id: Mapped[int] = mapped_column(ForeignKey("works.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="want")
    rating: Mapped[float | None]
    review: Mapped[str | None] = mapped_column(Text)  # resenha escrita (opcional)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Quando passou para "concluído" (base da retrospectiva do ano); volta a vazio se sair de "concluído"
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped[User] = relationship(back_populates="entries")
    work: Mapped[Work] = relationship(back_populates="entries")


class AppState(db.Model):
    """Valores internos do sistema (ex.: quando 'Em cartaz' foi atualizado pela última vez)."""

    __tablename__ = "app_state"

    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str | None] = mapped_column(String(200))

    @classmethod
    def get(cls, key):
        row = db.session.get(cls, key)
        return row.value if row else None

    @classmethod
    def set(cls, key, value):
        row = db.session.get(cls, key) or cls(key=key)
        row.value = value
        db.session.add(row)
