import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    """TestClient with the app lifespan running against a fresh temporary SQLite file."""
    monkeypatch.setenv("DOG_DATABASE_PATH", str(tmp_path / "dog.db"))
    monkeypatch.setenv("DOG_ALARM_ENABLED", "false")  # tests call alarms.tick() themselves
    get_settings.cache_clear()
    from app.main import app

    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()
