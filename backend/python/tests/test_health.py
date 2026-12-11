def test_root(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["status"] == "running"


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_status_lists_services(client):
    r = client.get("/api/status")
    assert r.status_code == 200
    assert set(r.json()["services"]) == {"robot", "vision", "database"}


def test_cors_allows_dev_frontend(client):
    r = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_status_reports_database_ok(client):
    assert client.get("/api/status").json()["services"]["database"]["state"] == "ok"
