import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from app.db.models import Event
from app.schemas.events import PAYLOAD_MODELS, PROTOCOL_VERSION, Envelope, Hello
from app.services.registry import registry

logger = logging.getLogger("dog.ws")
router = APIRouter()

KNOWN_SERVICES = {"vision"}  # "robot" is added with the Unitree service


async def _store(ws: WebSocket, source: str, type_: str, ts: int, payload: dict) -> None:
    """Persist an event. A database problem must not drop the service connection."""
    try:
        async with ws.app.state.db.sessionmaker() as session:
            session.add(Event(ts=ts, source=source, type=type_, payload=payload))
            await session.commit()
    except Exception:
        logger.exception("could not store %s event", type_)


@router.websocket("/ws/services/{name}")
async def service_socket(ws: WebSocket, name: str) -> None:
    """Endpoint a C++ service connects to as a WebSocket client.

    The first message must be `hello`. After that the service sends
    heartbeats and events; invalid messages get an `error` reply and the
    connection stays open.
    """
    if name not in KNOWN_SERVICES:
        await ws.close(code=1008)
        return
    await ws.accept()

    try:
        first = Envelope.model_validate(await ws.receive_json())
        if first.type != "hello" or first.source != name:
            raise ValueError("first message must be hello from " + name)
        hello = Hello.model_validate(first.payload)
        if hello.protocol != PROTOCOL_VERSION:
            raise ValueError(f"unsupported protocol {hello.protocol}")
    except (ValidationError, ValueError) as exc:
        await ws.close(code=1008, reason=str(exc)[:120])
        return
    except WebSocketDisconnect:
        return

    registry.connect(name, hello.model_dump(mode="json"))
    logger.info("service %s connected (%s)", name, hello.version)
    try:
        while True:
            raw = await ws.receive_json()
            try:
                env = Envelope.model_validate(raw)
                model = PAYLOAD_MODELS.get(env.type)
                if model is None:
                    raise ValueError(f"unknown type {env.type!r}")
                payload = model.model_validate(env.payload).model_dump(mode="json")
            except (ValidationError, ValueError) as exc:
                await ws.send_json({"type": "error", "message": str(exc)[:200]})
                continue
            registry.record(name, env.type, env.ts, payload)
            if env.type != "heartbeat":
                await _store(ws, name, env.type, env.ts, payload)
    except WebSocketDisconnect:
        pass
    finally:
        registry.disconnect(name)
        logger.info("service %s disconnected", name)
