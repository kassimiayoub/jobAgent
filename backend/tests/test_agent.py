import asyncio
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.models import Clock, Run
from app.applications.models import Application
from app.documents.models import Document
from app.discovery.models import SourceLimit
from test_discovery import ROW
from test_profile import authorize, client, directory, local, save

BASE = "/api/profile/agent"
DISC = "/api/profile/discovery"


def status(c):
    return c.get(BASE).raise_for_status().json()


def configure(c, **fields):
    c.post(BASE + "/policy", json=status(c)["policy"] | fields).raise_for_status()


def control(c, action):
    return c.post(BASE + "/control/" + action, json={}).raise_for_status()


def launch(c, task, dry=False):
    return c.post(BASE + "/run", json={"task": task, "dry": dry}).raise_for_status().json()["id"]


def wait(c, key, active=False):
    end = time.monotonic() + 30
    while time.monotonic() < end:
        row = next(r for r in status(c)["history"] if r["id"] == key)
        if (row["status"] == "running" if active else row["ended"]):
            return row
        time.sleep(.03)
    raise AssertionError("Workflow did not reach the expected state")


def preset(c):
    return c.post(DISC + "/presets", json={"name": "Synthetic", "config": {
        "sources": ["arbeitnow"], "keyword": "Stage PFE", "location": "Morocco",
    }}).raise_for_status().json()["id"]


def test_review_workflow(client, monkeypatch):
    c = client
    monkeypatch.setenv("JOBAGENT_MATCH_PROVIDER", "rules")
    save(c, "name", "Synthetic Candidate")
    save(c, "email", "candidate@example.org")
    save(c, "skill", "Python")
    save(c, "project", "Booking API", fields={
        "responsibilities": "Implemented request validation for a REST API in Python.",
        "wording_en": "Implemented request validation for a REST API in Python.",
    })
    configure(c, mode="autonomous", presets=[preset(c)], minimum_score=1, language="en",
              analysis_limit=1, daily_packages=1, enabled_tasks=["discovery", "analysis", "preparation"])
    calls = []
    async def fetch(*args):
        calls.append(1)
        data = ROW | {"plain": "Responsibilities: Develop REST API endpoints. Required: Python."}
        return {"rows": [data, data, data | {"id": "other", "job_url": "https://example.org/other",
                                             "title": data["title"] + " II"}]}
    c.app.state.discovery.fetch = fetch
    assert c.post(BASE + "/run", json={}).status_code == 409
    preview = wait(c, launch(c, "workflow", True))
    assert preview["counts"] == {"planned_searches": 1} and not calls
    control(c, "start")
    run = wait(c, launch(c, "workflow"))
    assert run["status"] == "completed", run
    assert run["counts"] == {"discovered": 2, "analyzed": 1}
    assert calls == [1]
    wait(c, launch(c, "analysis"))
    assert c.post(BASE + "/run", json={"task": "preparation"}).status_code == 409
    with Session(c.app.state.engine) as db:
        assert db.scalar(select(func.count(Application.id))) == 0
        assert db.scalar(select(func.count(Document.id))) == 0
    assert status(c)["totals"]["prepared"] == status(c)["pending"] == 0


def test_scheduler_controls_and_cooldown(client):
    c = client
    configure(c, mode="assisted", presets=[preset(c)])
    with Session(c.app.state.engine) as db, db.begin():
        db.add(SourceLimit(source="arbeitnow", available=time.time()+600))
        db.get(Clock, "discovery").due = 0
    async def forbidden(*args):
        raise AssertionError("source called during cooldown")
    c.app.state.discovery.fetch = forbidden
    control(c, "start")
    run = status(c)["history"][0]
    assert wait(c, run["id"])["status"] == "partial"
    search = c.get(DISC + "/searches").json()[0]
    assert search["status"] == "paused" and search["reports"][0]["next_offset"] == 0
    control(c, "pause")
    assert c.post(BASE + "/run", json={}).status_code == 409
    control(c, "resume")
    assert c.post(BASE + "/run", json={"task": "preparation"}).status_code == 409
    with Session(c.app.state.engine) as db, db.begin():
        db.get_one(SourceLimit, "arbeitnow").available = 0
        from app.discovery.models import Search
        search_row = db.get_one(Search, search["id"])
        search_row.reports = [search_row.reports[0] | {"deferred_until": 0}]
    async def in_flight(*args):
        await asyncio.Event().wait()
    c.app.state.discovery.fetch = in_flight
    key = launch(c, "discovery")
    wait(c, key, active=True)
    assert c.post(BASE + "/run", json={}).status_code == 409
    control(c, "cancel")
    assert wait(c, key)["status"] == "cancelled"


def test_recovery_and_failed_integration(directory, monkeypatch):
    with local(directory) as c:
        authorize(c, directory)
        configure(c, mode="assisted", enabled_tasks=["gmail"])
        control(c, "start")
        assert "disconnected" in wait(c, launch(c, "gmail"))["detail"]
        with Session(c.app.state.engine) as db, db.begin():
            db.add(Run(task="gmail", status="running", step="gmail", started=1, dry=False,
                       scheduled=True, cancel=False, detail="", counts={}))
    with local(directory) as c:
        authorize(c, directory)
        assert status(c)["history"][0]["status"] == "interrupted"
        monkeypatch.setattr(c.app.state.gmail, "status", lambda: {"account":"synthetic"})
        with Session(c.app.state.engine) as db, db.begin():
            db.get(Clock, "gmail").due = 0
        control(c, "start")
        row = status(c)["history"][0]
        failed = wait(c, row["id"])
        assert failed["status"] == "failed" and "synthetic" not in failed["detail"]
        clock = next(s for s in status(c)["schedules"] if s["task"] == "gmail")
        assert clock["retries"] == 1 and clock["due"] > time.time()


def test_sync_and_scheduled_notification_boundaries(client, monkeypatch):
    from app.agent.workflow import calendar, gmail
    from app.applications.workflow import write
    from app.calendar.models import Interview
    from app.discovery.service import event
    from app.telegram.models import Delivery
    from app.telegram.worker import Config

    c = client
    worker = c.app.state.telegram
    cfg = Config("synthetic-token", 100, True, 80, ("errors", "reminders"))
    with write(worker.engine) as db:
        worker.cursor(db, cfg.owner)
        event(db, "Agent workflow failed")
        db.add(Interview(uid="synthetic", revision=1, starts=int(time.time())+900, state="draft",
                         details={"kind":"technical_test","company":"Example","position":"Intern","timezone":"UTC"}))
    monkeypatch.setattr(worker, "config", lambda: cfg)
    async def fake_call(*args, **kwargs):
        return []
    monkeypatch.setattr(worker.bot, "call", fake_call)
    calls = []
    for name, adapter, result in (("gmail", gmail, {"added": 2}), ("calendar", calendar, {"updated": 1})):
        monkeypatch.setattr(adapter, "status", lambda _: {"account":"synthetic","calendar_id":"test"})
        def sync(_, name=name, result=result):
            calls.append(name)
            return result
        monkeypatch.setattr(adapter, "sync", sync)
    configure(c, mode="assisted", enabled_tasks=["gmail","calendar","notifications","reminders"])
    control(c, "start")
    assert wait(c, launch(c, "workflow", True))["status"] == "completed"
    assert not calls
    assert wait(c, launch(c, "workflow"))["counts"] == {"messages":2, "events":1}
    assert calls == ["gmail","calendar"]
    wait(c, launch(c, "reminders"))
    wait(c, launch(c, "notifications"))
    with Session(worker.engine) as db:
        keys = list(db.scalars(select(Delivery.key)))
    assert len(keys) == 2 and {k.split(":")[0] for k in keys} == {"error", "reminder"}
