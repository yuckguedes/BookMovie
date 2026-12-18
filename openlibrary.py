"""Integração com a API pública do Open Library (livros). Não exige chave.

Documentação: https://openlibrary.org/developers/api
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://openlibrary.org"
COVER_URL = "https://covers.openlibrary.org/b/id/{}-L.jpg"
USER_AGENT = "BookMovie/0.1 (projeto pessoal)"
TIMEOUT = 15
ATTEMPTS = 2
SEARCH_FIELDS = "key,title,author_name,first_publish_year,cover_i,subject,number_of_pages_median"
WORK_ID_RE = re.compile(r"^/works/OL\d+W$")

# Assuntos do Open Library (em inglês) -> gênero em português.
# A ordem importa: os mais específicos vêm antes de "fiction".
GENRE_MAP = (
    ("science fiction", "Ficção Científica"),
    ("fantasy", "Fantasia"),
    ("horror", "Terror"),
    ("thriller", "Suspense"),
    ("suspense", "Suspense"),
    ("detective", "Mistério"),
    ("mystery", "Mistério"),
    ("romance", "Romance"),
    ("love stories", "Romance"),
    ("juvenile", "Infantojuvenil"),
    ("children", "Infantojuvenil"),
    ("young adult", "Infantojuvenil"),
    ("comic", "Quadrinhos"),
    ("graphic novel", "Quadrinhos"),
    ("biography", "Biografia"),
    ("autobiography", "Biografia"),
    ("poetry", "Poesia"),
    ("philosophy", "Filosofia"),
    ("self-help", "Autoajuda"),
    ("history", "História"),
    ("business", "Negócios"),
    ("psychology", "Psicologia"),
    ("science", "Ciência"),
    ("fiction", "Ficção"),
)


class OpenLibraryError(Exception):
    """Falha ao falar com o Open Library (rede, tempo esgotado ou resposta inválida)."""


def fetch_json(path, params=None, timeout=None):
    url = BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    last_error = None
    # O Open Library às vezes demora no primeiro contato; uma nova tentativa costuma resolver.
    for _ in range(ATTEMPTS):
        try:
            with urllib.request.urlopen(req, timeout=timeout or TIMEOUT) as res:
                return json.load(res)
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                raise OpenLibraryError(str(exc)) from exc  # erro do pedido: não adianta repetir
            last_error = exc
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = exc
    raise OpenLibraryError(str(last_error)) from last_error


def guess_genre(subjects):
    """Usa o primeiro assunto que corresponda a um gênero conhecido (o Open Library
    costuma listar primeiro os mais relevantes). Assuntos de crítica literária são ignorados."""
    for subject in subjects or []:
        if not isinstance(subject, str):
            continue
        s = subject.lower()
        if "criticism" in s or "accessible book" in s:
            continue
        for needle, genre in GENRE_MAP:
            if needle in s:
                return genre
    return None


def clean_description(text, limit=2000):
    """Tira marcações simples de markdown e as notas de fonte do Open Library."""
    if isinstance(text, dict):
        text = text.get("value")
    if not isinstance(text, str):
        return None
    text = re.split(r"\n\s*-{3,}|\(\[source\]", text)[0]
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # [texto](link) -> texto
    text = re.sub(r"[*_]{1,2}([^*_]+)[*_]{1,2}", r"\1", text)  # **negrito** / _itálico_
    text = re.sub(r"\s+\n", "\n", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "…"
    return text or None


def normalize_doc(doc):
    """Converte um resultado de search.json no formato usado pelo BookMovie."""
    authors = doc.get("author_name") or []
    cover_id = doc.get("cover_i")
    return {
        "kind": "book",
        "source": "openlibrary",
        "external_id": doc.get("key"),
        "title": (doc.get("title") or "").strip()[:200],
        "creator": ", ".join(authors[:3])[:150] or "Autor desconhecido",
        "year": doc.get("first_publish_year"),
        "genre": guess_genre(doc.get("subject")),
        "pages": doc.get("number_of_pages_median"),
        "cover_url": COVER_URL.format(cover_id) if cover_id else None,
    }


def search_books(query, limit=12):
    data = fetch_json("/search.json", {"q": query, "limit": limit, "fields": SEARCH_FIELDS})
    docs = data.get("docs") if isinstance(data, dict) else None
    if not isinstance(docs, list):
        raise OpenLibraryError("Resposta inesperada do Open Library.")
    results = [normalize_doc(d) for d in docs if isinstance(d, dict) and d.get("key") and d.get("title")]
    return [r for r in results if WORK_ID_RE.match(r["external_id"])]


def get_book(work_id):
    """Dados completos de uma obra (inclui a sinopse). Retorna None se não existir."""
    if not WORK_ID_RE.match(work_id or ""):
        return None
    data = fetch_json("/search.json", {"q": f"key:{work_id}", "limit": 1, "fields": SEARCH_FIELDS})
    docs = data.get("docs") if isinstance(data, dict) else None
    if not docs:
        return None
    book = normalize_doc(docs[0])
    try:
        work = fetch_json(f"{work_id}.json")
        book["synopsis"] = clean_description(work.get("description")) if isinstance(work, dict) else None
    except OpenLibraryError:
        book["synopsis"] = None  # a sinopse é opcional; segue sem ela
    return book


def trending(limit=20):
    """Livros mais procurados da semana no Open Library, em ordem (sem sinopse)."""
    data = fetch_json("/trending/weekly.json", {"limit": limit}, timeout=40)  # essa lista costuma demorar
    works = data.get("works") if isinstance(data, dict) else None
    if not isinstance(works, list):
        raise OpenLibraryError("Resposta inesperada do Open Library.")
    books = [normalize_doc(w) for w in works if isinstance(w, dict) and w.get("key") and w.get("title")]
    return [b for b in books if WORK_ID_RE.match(b["external_id"])]


def get_work_details(work_id):
    """Sinopse e gênero de uma obra (uma única consulta). Usado para completar livros que vieram sem eles."""
    if not WORK_ID_RE.match(work_id or ""):
        return None
    work = fetch_json(f"{work_id}.json")
    if not isinstance(work, dict):
        return None
    return {"synopsis": clean_description(work.get("description")), "genre": guess_genre(work.get("subjects"))}
