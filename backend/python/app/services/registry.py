"""Tracks connection state and recent events of the C++ services."""
import time
from collections import deque
from dataclasses import dataclass, field

HEARTBEAT_TIMEOUT_S = 5.0


@dataclass
class ServiceState:
    name: str
    connected: bool = False
    info: dict = field(default_factory=dict)       # last hello payload
    health: dict = field(default_factory=dict)     # last heartbeat payload
    last_seen: float | None = None                 # time.monotonic()
    events: deque = field(default_factory=lambda: deque(maxlen=100))

    def state(self) -> str:
        if not self.connected:
            return "offline"
        if self.last_seen is None or time.monotonic() - self.last_seen > HEARTBEAT_TIMEOUT_S:
            return "stale"
        return self.health.get("state", "ok")


class ServiceRegistry:
    def __init__(self) -> None:
        self._services: dict[str, ServiceState] = {}

    def get(self, name: str) -> ServiceState:
        return self._services.setdefault(name, ServiceState(name))

    def connect(self, name: str, hello: dict) -> None:
        s = self.get(name)
        s.connected, s.info, s.health = True, hello, {}
        s.last_seen = time.monotonic()

    def disconnect(self, name: str) -> None:
        self.get(name).connected = False

    def record(self, name: str, type_: str, ts: int, payload: dict) -> None:
        s = self.get(name)
        s.last_seen = time.monotonic()
        if type_ == "heartbeat":
            s.health = payload
        else:
            s.events.append({"type": type_, "ts": ts, "payload": payload})

    def summary(self, name: str) -> dict:
        s = self.get(name)
        return {"state": s.state(), **({"health": s.health} if s.health else {})}


registry = ServiceRegistry()
