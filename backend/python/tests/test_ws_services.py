import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app

client = TestClient(app)


def env(type_, payload, seq=0, source="vision"):
    return {"v": 1, "type": type_, "ts": 1_700_000_000_000, "seq": seq, "source": source, "payload": payload}


HELLO = env("hello", {"service": "vision", "version": "0.1.0", "protocol": 1,
                      "camera": {"device": "/dev/video0", "width": 640, "height": 480}})


def test_unknown_service_rejected():
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws/services/nope"):
            pass


def test_first_message_must_be_hello():
    with client.websocket_connect("/api/ws/services/vision") as ws:
        ws.send_json(env("heartbeat", {"state": "ok"}))
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_wrong_protocol_rejected():
    bad = env("hello", {"service": "vision", "version": "x", "protocol": 99})
    with client.websocket_connect("/api/ws/services/vision") as ws:
        ws.send_json(bad)
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_events_and_status():
    assert client.get("/api/status").json()["services"]["vision"]["state"] == "offline"
    with client.websocket_connect("/api/ws/services/vision") as ws:
        ws.send_json(HELLO)
        ws.send_json(env("heartbeat", {"state": "ok", "camera_state": "streaming",
                                       "camera_fps": 24.8, "inference_fps": 5.0}, seq=1))
        ws.send_json(env("posture_changed", {"posture": "lying", "previous": "upright",
                                             "confidence": 0.9, "torso_angle": 80.0}, seq=2))
        # An invalid message gets an error reply but keeps the connection open.
        ws.send_json(env("posture_changed", {"posture": "flying", "previous": "upright",
                                             "confidence": 0.9}, seq=3))
        assert ws.receive_json()["type"] == "error"
        vision = client.get("/api/status").json()["services"]["vision"]
        assert vision["state"] == "ok"
        assert vision["health"]["camera_fps"] == 24.8
    assert client.get("/api/status").json()["services"]["vision"]["state"] == "offline"
