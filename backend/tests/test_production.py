from pathlib import Path
import sqlite3

from alembic.config import Config
from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from app.maintenance import restore, snapshot, validate
from app.workspace import workspace_lock
from test_profile import directory


def test_production_routes_and_workspace_lock(directory, tmp_path):
    frontend = tmp_path / "frontend"
    (frontend / "assets").mkdir(parents=True)
    (frontend / "assets" / "index.js").write_text("export {}")
    (frontend / "index.html").write_text("<title>JobAgent</title>")
    app = create_app(directory, frontend=frontend)
    headers = {"origin": "http://127.0.0.1:8000"}
    with TestClient(app, base_url="http://127.0.0.1:8000") as browser:
        for url in ("/", "/jobs/7", "/applications/12", "/interviews"):
            response = browser.get(url)
            assert response.status_code == 200 and "JobAgent" in response.text
            assert response.headers["cache-control"] == "no-cache"
        assert browser.get("/assets/index.js").text == "export {}"
        for url in ("/api/missing", "/data/profile.key", "/assets/missing"):
            assert browser.get(url).status_code == 404
        assert browser.get("/api/health").json()["status"] == "ready"
        assert browser.get("/api/profile/documents").status_code == 401
        assert browser.get("/api/profile/calendar/status").status_code == 401
        assert browser.get("/api/health", headers={"Host": "other.test"}).status_code == 400
        assert browser.get("/api/health", headers={"Origin": "https://other.test"}).status_code == 403
        with browser.websocket_connect("ws://127.0.0.1:8000/api/events", headers=headers) as socket:
            assert socket.receive_json()["type"] == "activity"
        with pytest.raises(RuntimeError, match="Workspace is busy"):
            with workspace_lock(directory):
                pass


def test_restore_preserves_documents_and_secrets_and_disables_automation(directory):
    docs = directory / "documents"
    docs.mkdir(mode=0o700)
    token = "a" * 32
    original = docs / token
    original.write_bytes(b"synthetic document")
    original.chmod(0o600)
    credential = directory / "profile.key"
    credential.write_text("local only")
    db_path = directory / "workspace.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.execute("INSERT INTO agent_control VALUES (1, 'enabled', '{}')")
        db.execute("INSERT INTO activity VALUES (1, 'original', '2026-12-12')")
    with workspace_lock(directory, recovery=True):
        name = snapshot(directory)
        path, _ = validate(directory, name)
        assert not (path / credential.name).exists()
        original.write_bytes(b"changed")
        with sqlite3.connect(db_path) as db:
            db.execute("UPDATE activity SET message='changed'")
        safety = restore(directory, name, Config(str(Path("alembic.ini").resolve())))
        assert validate(directory, safety)
        assert original.read_bytes() == b"synthetic document"
        assert credential.read_text() == "local only"
        with sqlite3.connect(db_path) as db:
            assert db.execute("SELECT message FROM activity").fetchone() == ("original",)
            assert db.execute("SELECT state FROM agent_control").fetchone() == ("disabled",)
        (path / "documents" / token).write_bytes(b"corrupt")
        with pytest.raises(RuntimeError, match="manifest"):
            validate(directory, name)


def test_history_retention_keeps_totals_and_queued_work(directory, monkeypatch):
    from sqlalchemy import select

    from app.agent import scheduler
    from app.agent.models import Run
    from app.applications.workflow import write
    from app.database import make_engine

    monkeypatch.setattr(scheduler, "HISTORY_LIMIT", 2)
    with write(make_engine(directory)) as db:
        for status in ("completed", "completed", "completed", "completed", "queued"):
            db.add(Run(task="analysis", status=status, step="", detail="", started=1,
                       dry=False, scheduled=False, cancel=False, counts={"analyzed": 1}))
        db.flush()
        scheduler.compact_history(db)
        scheduler.compact_history(db)
        rows = list(db.scalars(select(Run).order_by(Run.id)))
        assert [row.status for row in rows] == ["rollup", "completed", "completed", "queued"]
        assert rows[0].counts == {"analyzed": 2}


def test_restore_with_damaged_database(directory):
    config = Config("alembic.ini")
    with workspace_lock(directory, recovery=True):
        name = snapshot(directory)
        (directory / "workspace.sqlite3").write_bytes(b"synthetic damage")
        safety = restore(directory, name, config)
        assert safety.startswith("damaged-")
        assert (directory / "backups" / safety / "workspace.sqlite3").read_bytes() == b"synthetic damage"
        with sqlite3.connect(directory / "workspace.sqlite3") as db:
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_restore_preserves_documents_when_workspace_database_is_missing(directory):
    config = Config("alembic.ini")
    with workspace_lock(directory, recovery=True):
        name = snapshot(directory)
        (directory / "workspace.sqlite3").unlink()
        docs = directory / "documents"
        docs.mkdir(mode=0o700)
        orphan = docs / ("b"*32)
        orphan.write_bytes(b"synthetic orphan")
        orphan.chmod(0o600)
        safety = restore(directory, name, config)
        assert (directory / "backups" / safety / "documents" / orphan.name).read_bytes() == b"synthetic orphan"
