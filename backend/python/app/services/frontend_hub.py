"""Keeps the open frontend WebSockets per client and pushes messages to them."""
import logging
from collections import defaultdict

from fastapi import WebSocket

logger = logging.getLogger("dog.hub")


class FrontendHub:
    def __init__(self) -> None:
        self._conns: dict[int, set[WebSocket]] = defaultdict(set)

    def add(self, client_id: int, ws: WebSocket) -> None:
        self._conns[client_id].add(ws)

    def remove(self, client_id: int, ws: WebSocket) -> None:
        self._conns[client_id].discard(ws)

    def is_connected(self, client_id: int) -> bool:
        return bool(self._conns.get(client_id))

    async def send(self, client_id: int, message: dict) -> None:
        """Send to every open socket of the client; dead sockets are dropped."""
        for ws in list(self._conns.get(client_id, ())):
            try:
                await ws.send_json(message)
            except Exception:
                logger.info("dropping dead frontend socket for client %s", client_id)
                self.remove(client_id, ws)
