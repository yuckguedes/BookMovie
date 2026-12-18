"""Lista pessoal: status (quero ver/ler, em andamento, concluído) e nota de cada usuário."""

from sqlalchemy import delete, select

from ..extensions import db
from ..models import UserWork
from .validation import validate_entry_payload


def set_entry(user, work, data):
    clean = validate_entry_payload(data)
    entry = db.session.execute(
        select(UserWork).where(UserWork.user_id == user.id, UserWork.work_id == work.id)
    ).scalar_one_or_none()
    if entry is None:
        # Dar nota sem escolher status significa que a pessoa já viu/leu.
        default_status = "done" if clean.get("rating") is not None else "want"
        entry = UserWork(user_id=user.id, work_id=work.id, status=default_status)
        db.session.add(entry)
    for key, value in clean.items():
        setattr(entry, key, value)
    db.session.commit()
    return entry


def remove_entry(user, work):
    db.session.execute(delete(UserWork).where(UserWork.user_id == user.id, UserWork.work_id == work.id))
    db.session.commit()
