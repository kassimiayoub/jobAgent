from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from starlette.websockets import WebSocketDisconnect

from app.main import create_app


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBAGENT_DATA_DIR", str(tmp_path))
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    return create_app(tmp_path)


def test_health_journal_and_restart(workspace):
    with TestClient(workspace, base_url="http://localhost") as client:
        assert client.get("/api/health").json()["revision"] == "0019_opportunity_enrichment"
        assert client.get("/api/activity").json()[0]["message"] == "Workspace service started"
    with TestClient(workspace, base_url="http://localhost") as client:
        latest = client.get("/api/activity?limit=1").json()[0]["id"]
        older = client.get(f"/api/activity?before={latest}").json()
        assert len(older) == 1
        assert older[0]["id"] < latest
        assert client.get("/api/activity?limit=101").status_code == 422


def test_browser_boundaries(workspace):
    with TestClient(workspace, base_url="http://localhost") as client:
        assert client.get("/api/activity", headers={"origin": "https://example.com"}).status_code == 403
        assert client.get("/api/activity", headers={"host": "example.com"}).status_code == 400
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("ws://localhost/api/events", headers={"origin": "https://example.com"}):
                pass
        with client.websocket_connect("ws://localhost/api/events", headers={"origin": "http://localhost:5173"}) as socket:
            assert socket.receive_json() == {"type": "activity", "latest": 1}


def test_unready_database(workspace):
    with TestClient(workspace, base_url="http://localhost") as client:
        with workspace.state.engine.begin() as connection:
            connection.execute(text("DELETE FROM alembic_version"))
        assert client.get("/api/health").status_code == 503
