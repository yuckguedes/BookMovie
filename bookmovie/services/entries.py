"""Lista pessoal: status (quero ver/ler, em andamento, concluído), nota e resenha de cada usuário."""

from sqlalchemy import delete, select

from ..extensions import db
from ..models import UserWork, utcnow
from .validation import validate_entry_payload


def set_entry(user, work, data):
    clean = validate_entry_payload(data)
    entry = db.session.execute(
        select(UserWork).where(UserWork.user_id == user.id, UserWork.work_id == work.id)
    ).scalar_one_or_none()
    if entry is None:
        # Dar nota ou escrever resenha sem escolher status significa que a pessoa já viu/leu.
        finished = clean.get("rating") is not None or clean.get("review") is not None
        entry = UserWork(user_id=user.id, work_id=work.id, status="done" if finished else "want")
        db.session.add(entry)
    for key, value in clean.items():
        setattr(entry, key, value)
    if "review" in clean:
        entry.reviewed_at = utcnow() if clean["review"] else None
    # Data de conclusão: marcada ao virar "concluído", apagada ao sair (ex.: voltou a "lendo")
    if entry.status == "done" and entry.completed_at is None:
        entry.completed_at = utcnow()
    elif entry.status != "done":
        entry.completed_at = None
    db.session.commit()
    return entry


def remove_entry(user, work):
    db.session.execute(delete(UserWork).where(UserWork.user_id == user.id, UserWork.work_id == work.id))
    db.session.commit()
