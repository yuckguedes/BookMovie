"""Validação e normalização dos dados recebidos (obras e entradas da lista pessoal)."""

import re
from datetime import date

from ..errors import ValidationError
from ..models import KINDS, STATUSES

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED_FIELDS = ("kind", "title", "creator")

# Campos de texto: tamanho máximo e se pode ficar vazio (vira null)
TEXT_FIELDS = {
    "title": (200, False),
    "creator": (150, False),
    "genre": (50, True),
    "synopsis": (2000, True),
}
URL_FIELDS = ("cover_url", "backdrop_url")
FLAG_FIELDS = ("in_theaters", "coming_soon")


def parse_date(value):
    """'AAAA-MM-DD' -> date (None continua None). Levanta ValidationError se for inválida."""
    if value is None or isinstance(value, date):
        return value
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise ValidationError("'release_date' deve estar no formato AAAA-MM-DD.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError("'release_date' não é uma data válida.") from exc


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def validate_work_payload(data, partial=False):
    """Valida e normaliza o JSON de uma obra. Com partial=True (PATCH) nada é obrigatório."""
    if not isinstance(data, dict):
        raise ValidationError("Corpo da requisição deve ser um objeto JSON.")
    if not partial and any(field not in data for field in REQUIRED_FIELDS):
        raise ValidationError(f"Campos obrigatórios: {', '.join(REQUIRED_FIELDS)}")

    clean = {}

    if "kind" in data:
        if data["kind"] not in KINDS:
            raise ValidationError("'kind' deve ser 'movie' (filme) ou 'book' (livro).")
        clean["kind"] = data["kind"]

    for field, (max_len, optional) in TEXT_FIELDS.items():
        if field not in data:
            continue
        value = data[field]
        if value is None and optional:
            clean[field] = None
            continue
        if not isinstance(value, str):
            raise ValidationError(f"'{field}' deve ser um texto.")
        value = value.strip()
        if not value and not optional:
            raise ValidationError(f"'{field}' não pode ficar vazio.")
        if len(value) > max_len:
            raise ValidationError(f"'{field}' deve ter no máximo {max_len} caracteres.")
        clean[field] = value or None

    if "year" in data:
        year = data["year"]
        if year is not None:
            if not _is_int(year):
                raise ValidationError("'year' deve ser um número inteiro.")
            max_year = date.today().year + 5
            if not -3000 <= year <= max_year:
                raise ValidationError(f"'year' deve ser no máximo {max_year}.")
        clean["year"] = year

    if "pages" in data:
        pages = data["pages"]
        if pages is not None and (not _is_int(pages) or not 1 <= pages <= 20000):
            raise ValidationError("'pages' deve ser um número inteiro entre 1 e 20000.")
        clean["pages"] = pages

    for field in URL_FIELDS:
        if field not in data:
            continue
        value = data[field]
        if value is not None and not isinstance(value, str):
            raise ValidationError(f"'{field}' deve ser um texto.")
        value = (value or "").strip()
        if value and not value.startswith(("http://", "https://")):
            raise ValidationError(f"'{field}' deve começar com http:// ou https://.")
        if len(value) > 500:
            raise ValidationError(f"'{field}' deve ter no máximo 500 caracteres.")
        clean[field] = value or None

    for field in FLAG_FIELDS:
        if field in data:
            if not isinstance(data[field], bool):
                raise ValidationError(f"'{field}' deve ser true ou false.")
            clean[field] = data[field]

    if "release_date" in data:
        clean["release_date"] = parse_date(data["release_date"])

    return clean


REVIEW_MAX = 5000


def validate_entry_payload(data):
    """Valida status, nota e resenha pessoais de um usuário para uma obra."""
    if not isinstance(data, dict):
        raise ValidationError("Corpo da requisição deve ser um objeto JSON.")
    if not {"status", "rating", "review"} & data.keys():
        raise ValidationError("Informe 'status', 'rating' e/ou 'review'.")

    clean = {}
    if "status" in data:
        if data["status"] not in STATUSES:
            raise ValidationError(f"Status inválido. Use: {', '.join(STATUSES)}")
        clean["status"] = data["status"]

    if "rating" in data:
        rating = data["rating"]
        if rating is not None:
            if isinstance(rating, bool) or not isinstance(rating, (int, float)):
                raise ValidationError("'rating' deve ser um número.")
            if not 0 <= rating <= 10:
                raise ValidationError("A nota deve estar entre 0.0 e 10.0.")
            rating = float(rating)
        clean["rating"] = rating

    if "review" in data:
        review = data["review"]
        if review is not None and not isinstance(review, str):
            raise ValidationError("'review' deve ser um texto.")
        review = (review or "").strip() or None  # resenha vazia = sem resenha
        if review and len(review) > REVIEW_MAX:
            raise ValidationError(f"A resenha pode ter até {REVIEW_MAX} caracteres.")
        clean["review"] = review
    return clean
