"""Limite de tentativas por chave (ex.: IP + usuário no login), guardado na memória do processo.

Basta para um servidor com um único processo: o Docker roda o gunicorn com 1 worker e várias threads.
Com vários processos ou servidores, cada um teria sua própria contagem (aí o certo seria usar Redis).
"""

import math
import threading
import time

from flask import current_app
from werkzeug.exceptions import TooManyRequests

MAX_KEYS = 10_000  # acima disso, limpa as chaves vencidas para a memória não crescer sem fim

_lock = threading.Lock()


def _buckets():
    """{chave: (janela em segundos, [instantes das tentativas])}, separado por app."""
    return current_app.extensions.setdefault("bookmovie.rate_limits", {})


def _recent(window, hits, now):
    return [t for t in hits if now - t < window]


def check(key, limit, window, message):
    """Recusa com 429 (e o cabeçalho Retry-After) se `key` já teve `limit` tentativas em `window` segundos."""
    now = time.monotonic()
    with _lock:
        buckets = _buckets()
        _, hits = buckets.get(key, (window, []))
        hits = _recent(window, hits, now)
        if hits:
            buckets[key] = (window, hits)
        else:
            buckets.pop(key, None)
    if len(hits) >= limit:
        raise TooManyRequests(message, retry_after=max(1, math.ceil(window - (now - hits[0]))))


def hit(key, window):
    """Conta uma tentativa para `key`."""
    now = time.monotonic()
    with _lock:
        buckets = _buckets()
        if len(buckets) >= MAX_KEYS:
            for old_key, (old_window, hits) in list(buckets.items()):
                if not _recent(old_window, hits, now):
                    del buckets[old_key]
        _, hits = buckets.get(key, (window, []))
        buckets[key] = (window, [*_recent(window, hits, now), now])


def clear(key):
    """Zera a contagem de `key` (ex.: depois de um login certo)."""
    with _lock:
        _buckets().pop(key, None)
