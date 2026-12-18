"""Cliente da API do TMDB (filmes). Exige o token de leitura em TMDB_READ_TOKEN.

Documentação: https://developer.themoviedb.org/docs
Este produto usa a API do TMDB, mas não é endossado nem certificado pelo TMDB.
"""

from flask import current_app

from . import http
from .cache import TTLCache

BASE_URL = "https://api.themoviedb.org/3"
POSTER_URL = "https://image.tmdb.org/t/p/w500{}"
PROFILE_URL = "https://image.tmdb.org/t/p/w185{}"
BACKDROP_URL = "https://image.tmdb.org/t/p/w1280{}"
LANGUAGE = "pt-BR"
REGION = "BR"
TIMEOUT = 15
ATTEMPTS = 2

genre_cache = TTLCache(ttl_seconds=24 * 3600, max_size=4)  # nomes dos gêneros
extras_cache = TTLCache(ttl_seconds=24 * 3600, max_size=512)  # elenco, trailer e duração por filme


class TMDBError(http.ExternalAPIError):
    """Falha ao falar com o TMDB (rede, token inválido ou resposta inesperada)."""


def is_configured():
    return bool(current_app.config.get("TMDB_READ_TOKEN"))


def fetch_json(path, params=None):
    token = current_app.config.get("TMDB_READ_TOKEN")
    if not token:
        raise TMDBError("Token do TMDB não configurado.")
    return http.get_json(
        BASE_URL + path,
        params=params,
        headers={"Authorization": f"Bearer {token}"},
        timeout=TIMEOUT,
        attempts=ATTEMPTS,
        error=TMDBError,
    )


def genre_names():
    """Mapa id -> nome dos gêneros em português (guardado em memória por 24 h)."""
    genres = genre_cache.get(LANGUAGE)
    if genres is None:
        data = fetch_json("/genre/movie/list", {"language": LANGUAGE})
        genres = {g["id"]: g["name"] for g in data.get("genres", []) if "id" in g}
        genre_cache.set(LANGUAGE, genres)
    return genres


def _year(date_text):
    if isinstance(date_text, str) and len(date_text) >= 4 and date_text[:4].isdigit():
        return int(date_text[:4])
    return None


def _image(template, path):
    return template.format(path) if isinstance(path, str) and path.startswith("/") else None


def _genre_label(name):
    # O TMDB usa "Ficção científica"; o catálogo usa iniciais maiúsculas
    return " ".join(w if len(w) <= 2 else w[:1].upper() + w[1:] for w in name.split()) if name else None


def normalize_result(item, genres=None):
    """Converte um item de busca/listagem do TMDB (sem créditos) no formato do BookMovie."""
    genre_ids = item.get("genre_ids") or []
    genre = _genre_label(genres.get(genre_ids[0])) if genres and genre_ids else None
    return {
        "kind": "movie",
        "source": "tmdb",
        "external_id": str(item.get("id")),
        "title": (item.get("title") or item.get("original_title") or "").strip()[:200],
        "original_title": item.get("original_title"),
        "year": _year(item.get("release_date")),
        "genre": genre,
        "synopsis": (item.get("overview") or "").strip()[:2000] or None,
        "cover_url": _image(POSTER_URL, item.get("poster_path")),
        "backdrop_url": _image(BACKDROP_URL, item.get("backdrop_path")),
    }


def search_movies(query, limit=12):
    params = {"query": query, "language": LANGUAGE, "include_adult": "false", "page": 1}
    data = fetch_json("/search/movie", params)
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        raise TMDBError("Resposta inesperada do TMDB.")
    try:
        genres = genre_names()
    except TMDBError:
        genres = None  # sem gêneros na lista de resultados; não é motivo para falhar
    return [normalize_result(r, genres) for r in results[:limit] if r.get("id") and r.get("title")]


def get_movie(movie_id):
    """Detalhes completos (inclui direção e estreia no Brasil). Retorna None se o filme não existir."""
    if not str(movie_id).isdigit():
        return None
    params = {"language": LANGUAGE, "append_to_response": "credits,release_dates"}
    try:
        data = fetch_json(f"/movie/{movie_id}", params)
    except TMDBError as exc:
        if exc.status == 404:
            return None
        raise
    movie = normalize_result(data)
    genres = data.get("genres") or []
    movie["genre"] = _genre_label(genres[0]["name"]) if genres else None
    crew = (data.get("credits") or {}).get("crew") or []
    directors = [c["name"] for c in crew if c.get("job") == "Director" and c.get("name")]
    movie["creator"] = " e ".join(directors[:3])[:150] or "Direção desconhecida"
    movie["release_date"] = brazil_release_date(data)
    return movie


def brazil_release_date(data):
    """Estreia nos cinemas do Brasil (AAAA-MM-DD); se não houver, a data de lançamento original."""
    dates = []
    for country in (data.get("release_dates") or {}).get("results") or []:
        if country.get("iso_3166_1") != REGION:
            continue
        for entry in country.get("release_dates") or []:
            # 3 = cinema; 2 = cinema em circuito limitado
            if entry.get("type") in (2, 3) and isinstance(entry.get("release_date"), str):
                dates.append((entry["type"] != 3, entry["release_date"][:10]))
    if dates:
        return sorted(dates)[0][1]
    release = data.get("release_date")
    return release[:10] if isinstance(release, str) and len(release) >= 10 else None


def pick_trailer(videos):
    """Melhor vídeo do YouTube: trailer em português, depois em inglês, depois teaser."""
    youtube = [v for v in videos if v.get("site") == "YouTube" and v.get("key")]
    for kind in ("Trailer", "Teaser"):
        for lang in ("pt", "en", None):
            for video in youtube:
                if video.get("type") == kind and (lang is None or video.get("iso_639_1") == lang):
                    return {"key": video["key"], "name": video.get("name"), "language": video.get("iso_639_1")}
    return None


def get_extras(movie_id):
    """Duração, elenco principal e trailer. Guardado em memória por 24 h."""
    movie_id = str(movie_id)
    extras = extras_cache.get(movie_id)
    if extras is not None:
        return extras
    data = fetch_json(
        f"/movie/{movie_id}",
        {"language": LANGUAGE, "append_to_response": "credits,videos", "include_video_language": "pt,en"},
    )
    cast = [
        {
            "name": person.get("name"),
            "character": person.get("character") or None,
            "photo_url": _image(PROFILE_URL, person.get("profile_path")),
        }
        for person in ((data.get("credits") or {}).get("cast") or [])[:12]
        if person.get("name")
    ]
    extras = {
        "runtime": data.get("runtime") or None,
        "cast": cast,
        "trailer": pick_trailer((data.get("videos") or {}).get("results") or []),
    }
    extras_cache.set(movie_id, extras)
    return extras


def _list_ids(path, pages):
    ids = []
    for page in range(1, pages + 1):
        data = fetch_json(path, {"language": LANGUAGE, "region": REGION, "page": page})
        ids += [str(r["id"]) for r in data.get("results", []) if r.get("id")]
    return list(dict.fromkeys(ids))


def now_playing(pages=1):
    """IDs dos filmes em cartaz no Brasil, na ordem de popularidade do TMDB."""
    return _list_ids("/movie/now_playing", pages)


def upcoming(pages=1):
    """IDs das próximas estreias nos cinemas do Brasil."""
    return _list_ids("/movie/upcoming", pages)
