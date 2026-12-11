import pytest
from starlette.websockets import WebSocketDisconnect


def env(type_, payload, seq=0, source="vision"):
    return {"v": 1, "type": type_, "ts": 1_700_000_000_000, "seq": seq, "source": source, "payload": payload}


HELLO = env("hello", {"service": "vision", "version": "0.1.0", "protocol": 1,
                      "camera": {"device": "/dev/video0", "width": 640, "height": 480}})


def test_unknown_service_rejected(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws/services/nope"):
            pass


def test_first_message_must_be_hello(client):
    with client.websocket_connect("/api/ws/services/vision") as ws:
        ws.send_json(env("heartbeat", {"state": "ok"}))
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_wrong_protocol_rejected(client):
    bad = env("hello", {"service": "vision", "version": "x", "protocol": 99})
    with client.websocket_connect("/api/ws/services/vision") as ws:
        ws.send_json(bad)
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_events_and_status(client):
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


def test_events_are_stored_and_queryable(client):
    with client.websocket_connect("/api/ws/services/vision") as ws:
        ws.send_json(HELLO)
        ws.send_json(env("heartbeat", {"state": "ok"}, seq=1))
        ws.send_json(env("person_present", {"present": True}, seq=2))
        ws.send_json(env("posture_changed", {"posture": "lying", "previous": "upright",
                                             "confidence": 0.9}, seq=3))
        # an invalid message is answered, which also guarantees the earlier ones were processed
        ws.send_json(env("nope", {}, seq=4))
        assert ws.receive_json()["type"] == "error"

    events = client.get("/api/events").json()
    assert [e["type"] for e in events] == ["posture_changed", "person_present"]  # newest first, no heartbeat
    assert events[0]["payload"]["posture"] == "lying"
    assert client.get("/api/events", params={"type": "person_present"}).json()[0]["payload"] == {"present": True}
    assert client.get("/api/events", params={"limit": 1}).json()[0]["type"] == "posture_changed"
