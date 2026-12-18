"""Cache em memória com validade e tamanho máximo."""

import threading
import time
from collections import OrderedDict


class TTLCache:
    """Guarda valores por `ttl_seconds`; passando de `max_size`, sai o mais antigo."""

    def __init__(self, ttl_seconds, max_size=512):
        self.ttl = ttl_seconds
        self.max_size = max_size
        self._items = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            stored_at, value = item
            if time.monotonic() - stored_at > self.ttl:
                del self._items[key]
                return None
            return value

    def set(self, key, value):
        with self._lock:
            self._items[key] = (time.monotonic(), value)
            self._items.move_to_end(key)
            while len(self._items) > self.max_size:
                self._items.popitem(last=False)

    def clear(self):
        with self._lock:
            self._items.clear()

    def __len__(self):
        return len(self._items)
