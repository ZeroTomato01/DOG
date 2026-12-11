"""Small in-memory cache of synthesized speech: repeated phrases ("Did you take your medicine?") cost no Nova call."""
import re
from collections import OrderedDict


class TtsCache:
    """LRU cache bounded by total bytes. Lives in RAM only and is gone after a restart. `max_bytes=0` turns it off."""

    def __init__(self, max_bytes: int) -> None:
        self.max_bytes, self._items, self._size = max_bytes, OrderedDict(), 0
        self.hits = self.misses = 0

    @staticmethod
    def key(text: str, *voice: object) -> tuple:
        """Same words, same voice settings -> same key (whitespace and case of the first letter do not matter)."""
        return (re.sub(r"\s+", " ", text).strip().casefold(), *voice)

    def get(self, key: tuple) -> bytes | None:
        wav = self._items.get(key)
        if wav is None:
            self.misses += 1
            return None
        self._items.move_to_end(key)
        self.hits += 1
        return wav

    def put(self, key: tuple, wav: bytes) -> None:
        if len(wav) > self.max_bytes:                 # also covers "off"
            return
        self._size -= len(self._items.pop(key, b""))
        self._items[key] = wav
        self._size += len(wav)
        while self._size > self.max_bytes:
            _, old = self._items.popitem(last=False)  # least recently used
            self._size -= len(old)

    def __len__(self) -> int:
        return len(self._items)
