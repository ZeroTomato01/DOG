import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.deps import client_for_token
from app.services.medication import AlreadyAnswered, NotFound, respond

logger = logging.getLogger("dog.ws")
router = APIRouter()


@router.websocket("/ws/client")
async def client_socket(ws: WebSocket, token: str = "") -> None:
    """Live channel to the frontend of one logged-in client.

    Connect with `?token=<login token>` (browsers cannot set headers on WebSockets).

    Server -> client:
        {"type": "medication_alarm",  "payload": {log_id, medication_name, dosage, due_at, ...}}
        {"type": "medication_missed", "payload": {log_id, medication_name}}
        {"type": "medication_logged", "payload": {log_id, status}}   # confirmation of an answer
        {"type": "error", "message": "..."}
    Client -> server:
        {"type": "medication_response", "log_id": 12, "status": "taken" | "not_taken"}
    Unanswered alarms are resent right after connecting.
    """
    db, hub, alarms = ws.app.state.db, ws.app.state.hub, ws.app.state.alarms
    async with db.sessionmaker() as session:
        client = await client_for_token(session, token)
    if client is None:
        await ws.close(code=1008, reason="invalid token")
        return

    await ws.accept()
    hub.add(client.id, ws)
    try:
        for message in await alarms.pending_messages(client.id):
            await ws.send_json(message)
        while True:
            data = await ws.receive_json()
            if not isinstance(data, dict) or data.get("type") != "medication_response":
                await ws.send_json({"type": "error", "message": "unknown message"})
                continue
            status = data.get("status")
            if status not in ("taken", "not_taken") or not isinstance(data.get("log_id"), int):
                await ws.send_json({"type": "error", "message": "log_id (int) and status (taken|not_taken) required"})
                continue
            try:
                async with db.sessionmaker() as session:
                    log = await respond(session, client.id, data["log_id"], status)
                await ws.send_json({"type": "medication_logged", "payload": {"log_id": log.id, "status": log.status}})
            except NotFound:
                await ws.send_json({"type": "error", "message": "dose not found"})
            except AlreadyAnswered:
                await ws.send_json({"type": "error", "message": "dose already answered"})
    except WebSocketDisconnect:
        pass
    finally:
        hub.remove(client.id, ws)
