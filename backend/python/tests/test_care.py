from datetime import datetime, timedelta

import pytest
from starlette.websockets import WebSocketDisconnect


def login(client, name="Anna"):
    client.post("/api/clients", json={"name": name})
    r = client.post("/api/auth/login", json={"name": name})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()["token"]


# ---------- clients / login ----------
def test_names_are_unique_case_insensitive(client):
    assert client.post("/api/clients", json={"name": "Anna"}).status_code == 201
    assert client.post("/api/clients", json={"name": " anna "}).status_code == 409
    assert client.post("/api/clients", json={"name": "   "}).status_code == 422


def test_login_by_name(client):
    assert client.post("/api/auth/login", json={"name": "Nobody"}).status_code == 404
    headers, _ = login(client, "Anna")
    assert client.get("/api/me", headers=headers).json()["name"] == "Anna"
    assert client.post("/api/auth/login", json={"name": "ANNA"}).status_code == 200  # case-insensitive


def test_auth_required_and_logout(client):
    assert client.get("/api/exercises").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer nope"}).status_code == 401
    headers, _ = login(client)
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/me", headers=headers).status_code == 401


# ---------- exercises ----------
def test_exercises_crud_and_isolation(client):
    anna, _ = login(client, "Anna")
    bob, _ = login(client, "Bob")
    r = client.post("/api/exercises", headers=anna,
                    json={"name": "Raise arms", "instructions": "Slowly", "repetitions": 10, "time_of_day": "09:30"})
    assert r.status_code == 201
    ex_id = r.json()["id"]
    assert [e["name"] for e in client.get("/api/exercises", headers=anna).json()] == ["Raise arms"]
    assert client.get("/api/exercises", headers=bob).json() == []
    assert client.patch(f"/api/exercises/{ex_id}", headers=bob, json={"repetitions": 5}).status_code == 404
    assert client.patch(f"/api/exercises/{ex_id}", headers=anna, json={"repetitions": 5}).json()["repetitions"] == 5
    assert client.patch(f"/api/exercises/{ex_id}", headers=anna, json={"time_of_day": None}).json()["time_of_day"] is None
    assert client.post("/api/exercises", headers=anna, json={"name": "x", "time_of_day": "25:99"}).status_code == 422
    assert client.delete(f"/api/exercises/{ex_id}", headers=bob).status_code == 404
    assert client.delete(f"/api/exercises/{ex_id}", headers=anna).status_code == 204


# ---------- medication schedules ----------
def test_schedule_crud(client):
    anna, _ = login(client)
    r = client.post("/api/medication-schedules", headers=anna,
                    json={"medication_name": "Aspirin", "dosage": "1 tablet", "time_of_day": "08:00"})
    assert r.status_code == 201 and r.json()["active"] is True
    sid = r.json()["id"]
    assert client.patch(f"/api/medication-schedules/{sid}", headers=anna, json={"time_of_day": "08:30"}).json()["time_of_day"] == "08:30"
    assert client.post("/api/medication-schedules", headers=anna,
                       json={"medication_name": "X", "time_of_day": "8:00"}).status_code == 422
    assert client.delete(f"/api/medication-schedules/{sid}", headers=anna).status_code == 204
    assert client.get("/api/medication-schedules", headers=anna).json() == []


# ---------- alarm module ----------
def tomorrow_at(hh, mm):
    """Schedules are created 'now', so test moments lie tomorrow (schedule must exist before it is due)."""
    return (datetime.now().astimezone() + timedelta(days=1)).replace(hour=hh, minute=mm, second=0, microsecond=0)


def tick(client, now):
    client.portal.call(client.app.state.alarms.tick, now)


def make_schedule(client, headers, time_of_day="09:00"):
    return client.post("/api/medication-schedules", headers=headers,
                       json={"medication_name": "Aspirin", "dosage": "1 tablet", "time_of_day": time_of_day}).json()["id"]


def test_alarm_not_before_time_and_only_once(client):
    anna, token = login(client)
    make_schedule(client, anna)
    tick(client, tomorrow_at(8, 59))
    assert client.get("/api/medication-logs", headers=anna).json() == []
    tick(client, tomorrow_at(9, 0))
    tick(client, tomorrow_at(9, 5))  # same day again: no second alarm
    logs = client.get("/api/medication-logs", headers=anna).json()
    assert len(logs) == 1 and logs[0]["status"] == "pending" and logs[0]["medication_name"] == "Aspirin"


def test_alarm_reaches_frontend_and_answer_is_logged(client):
    anna, token = login(client)
    make_schedule(client, anna)
    with client.websocket_connect(f"/api/ws/client?token={token}") as ws:
        tick(client, tomorrow_at(9, 1))
        alarm = ws.receive_json()
        assert alarm["type"] == "medication_alarm"
        assert alarm["payload"]["medication_name"] == "Aspirin"
        log_id = alarm["payload"]["log_id"]

        ws.send_json({"type": "medication_response", "log_id": log_id, "status": "taken"})
        assert ws.receive_json() == {"type": "medication_logged", "payload": {"log_id": log_id, "status": "taken"}}
        ws.send_json({"type": "medication_response", "log_id": log_id, "status": "not_taken"})
        assert ws.receive_json()["type"] == "error"  # already answered

    log = client.get("/api/medication-logs", headers=anna).json()[0]
    assert log["status"] == "taken" and log["responded_at"] is not None


def test_pending_alarm_is_resent_on_connect(client):
    anna, token = login(client)
    make_schedule(client, anna)
    tick(client, tomorrow_at(9, 1))  # nobody connected
    with client.websocket_connect(f"/api/ws/client?token={token}") as ws:
        assert ws.receive_json()["type"] == "medication_alarm"


def test_alarm_goes_only_to_the_owner(client):
    anna, anna_token = login(client, "Anna")
    _, bob_token = login(client, "Bob")
    make_schedule(client, anna)
    with client.websocket_connect(f"/api/ws/client?token={bob_token}") as bob_ws, \
         client.websocket_connect(f"/api/ws/client?token={anna_token}") as anna_ws:
        tick(client, tomorrow_at(9, 1))
        assert anna_ws.receive_json()["type"] == "medication_alarm"
        bob_ws.send_json({"type": "bogus"})
        assert bob_ws.receive_json()["type"] == "error"  # first message Bob got is his own error, no alarm


def test_unanswered_alarm_becomes_missed_and_can_be_answered_late(client):
    anna, token = login(client)
    make_schedule(client, anna)
    tick(client, tomorrow_at(9, 0))
    with client.websocket_connect(f"/api/ws/client?token={token}") as ws:
        assert ws.receive_json()["type"] == "medication_alarm"
        tick(client, tomorrow_at(9, 45))
        assert ws.receive_json()["type"] == "medication_missed"
    log = client.get("/api/medication-logs", headers=anna).json()[0]
    assert log["status"] == "missed"
    r = client.post(f"/api/medication-logs/{log['id']}/respond", headers=anna, json={"status": "taken"})
    assert r.status_code == 200 and r.json()["status"] == "taken"
    assert client.post(f"/api/medication-logs/{log['id']}/respond", headers=anna, json={"status": "taken"}).status_code == 409


def test_old_dose_is_logged_missed_without_alarm(client):
    anna, _ = login(client)
    make_schedule(client, anna)
    tick(client, tomorrow_at(12, 0))  # backend was "off" at 09:00
    assert client.get("/api/medication-logs", headers=anna).json()[0]["status"] == "missed"


def test_schedule_created_after_todays_time_waits_for_tomorrow(client):
    anna, _ = login(client)
    make_schedule(client, anna, "00:00")  # today's 00:00 has already passed when it is created
    tick(client, datetime.now().astimezone())
    assert client.get("/api/medication-logs", headers=anna).json() == []
    tick(client, tomorrow_at(0, 1))
    assert client.get("/api/medication-logs", headers=anna).json()[0]["status"] == "pending"


def test_inactive_schedule_gives_no_alarm_and_history_survives_deletion(client):
    anna, _ = login(client)
    sid = make_schedule(client, anna)
    client.patch(f"/api/medication-schedules/{sid}", headers=anna, json={"active": False})
    tick(client, tomorrow_at(9, 1))
    assert client.get("/api/medication-logs", headers=anna).json() == []
    client.patch(f"/api/medication-schedules/{sid}", headers=anna, json={"active": True})
    tick(client, tomorrow_at(9, 1))
    client.delete(f"/api/medication-schedules/{sid}", headers=anna)
    log = client.get("/api/medication-logs", headers=anna).json()[0]
    assert log["schedule_id"] is None and log["medication_name"] == "Aspirin"


def test_client_socket_rejects_bad_token(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ws/client?token=bad"):
            pass


def test_broken_schedule_does_not_block_other_alarms(client):
    """An orphaned schedule (client row gone) must not stop alarms for everyone else."""
    import sqlite3

    anna, _ = login(client, "Anna")
    make_schedule(client, anna)
    raw = sqlite3.connect(client.app.state.db.path)  # separate connection, foreign keys off by default
    raw.execute("INSERT INTO medication_schedules (client_id, medication_name, dosage, time_of_day, active, created_at) "
                "VALUES (999, 'Ghost', '', '09:00', 1, '2000-01-01 00:00:00')")
    raw.commit()
    raw.close()

    tick(client, tomorrow_at(9, 1))  # must not raise
    names = [l["medication_name"] for l in client.get("/api/medication-logs", headers=anna).json()]
    assert names == ["Aspirin"]
