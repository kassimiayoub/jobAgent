"""Production-shaped scenarios using isolated databases and mock transports."""

import asyncio
from datetime import UTC, datetime, timedelta
import time
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.models import Clock
from app.calendar.models import Interview
from app.discovery import jooble
from app.discovery.models import Job, JoobleUsage, Search, SourceLimit
from app.discovery.rules import relevance_label, relevance_priority
from app.gmail.models import Message
from app.telegram.messages import command_reply
from app.telegram.models import Delivery
from test_agent import configure, control, status, wait
from test_applications import BASE as APPLICATIONS, DOCS
from test_discovery import BASE, finish
from test_gmail import G
from test_jooble import RESULT, credential
from test_profile import client, directory, save, snapshot
from test_telegram import configured


def test_closed_aggregator_survives_rediscovery_and_cannot_alert(client, credential, configured, monkeypatch):
    runner = client.app.state.discovery
    worker, _ = configured
    cfg = worker.config()
    from app.applications.workflow import write
    with write(runner.engine) as db:
        worker.cursor(db, cfg.owner)
    result = RESULT | {
        "title": "Backend Coverage Intern",
        "company": "Software Engineering · Intern",
        "snippet": "Develop a web API.",
        "updated": (datetime.now(UTC) - timedelta(days=90)).isoformat(),
    }
    stamp = [time.time()]
    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=lambda: stamp[0]))

    async def fetch(_, config):
        return jooble.parse_response({"jobs": [result], "totalCount": 1}, "fake-token", 1)

    runner.fetch = fetch
    config = {"sources": ["jooble"], "keyword": "backend internship", "location": "Morocco"}
    client.post(BASE + "/searches", json=config).raise_for_status()
    finish(client)
    row, = client.get(BASE + "/jobs").json()["items"]
    assert row["published"] is None and row["last_seen"] and row["jooble_updated"]
    assert row["availability"] == "potentially_stale" and row["availability_verified_at"] is None
    assert row["original_company"] == result["company"] and row["company"] == ""
    path = BASE + f"/jobs/{row['id']}"
    client.post(path + "/enrich", json={"company": "Example Employer",
                                          "description": "This job is no longer accepting applications."}).raise_for_status()
    closed = client.get(path).json()
    assert closed["availability"] == "closed" and closed["availability_source"] == "owner"
    assert closed["availability_verified_at"] and closed["original_company"] == result["company"]
    stamp[0] += 61
    result["updated"] = datetime.now(UTC).isoformat()
    client.post(BASE + "/searches", json=config).raise_for_status()
    finish(client)
    assert client.get(path).json()["availability_verified_at"] == closed["availability_verified_at"]
    assert client.get(BASE + "/jobs?relevance=useful").json()["total"] == 0
    assert client.post(path + "/state", json={"state": "shortlisted"}).status_code == 409
    assert client.post(APPLICATIONS, json={"job_id": row["id"]}).status_code == 409
    worker.collect(cfg)
    with Session(runner.engine) as db:
        assert db.scalar(select(Delivery).where(Delivery.key == f"job:{row['id']}")) is None
        assert row["title"] not in command_reply(db, "/jobs", int(stamp[0]))
    opened = client.post(path + "/availability", json={"unavailable": False}).raise_for_status().json()
    assert opened["availability"] == "open" and opened["company"] == "Example Employer"


def test_technical_relevance_distinguishes_context_from_work():
    cases = [
        ("SAP Functional Consulting Intern", "Configure purchase orders with the finance team.", "transition"),
        ("Stage audit informatique", "Auditer les contrôles d’accès et la conformité.", "transition"),
        ("Cybersecurity Intern", "", "potential"),
        ("Stage audit informatique", "Développer une API pour les rapports de conformité.", "relevant"),
        ("Stage marketing", "Nous développons des applications web.", "irrelevant"),
        ("Stage PFE informatique", "Découvrez notre équipe.", "uncertain"),
    ]
    for title, body, category in cases:
        assert relevance_label(relevance_priority(title, body)) == category


def test_reviewed_localization_and_applied_ai_documents(client):
    from subprocess import check_output

    save(client, "name", "Synthetic Candidate").raise_for_status()
    save(client, "email", "candidate@example.org").raise_for_status()
    save(client, "education", "Computer Science",
         fields={"institution": "Example Institute", "dates": "2024–2027"}).raise_for_status()
    for section, value in (("programming", "C"), ("programming", "Python"), ("skill", "SQL"), ("language", "French")):
        save(client, section, value).raise_for_status()
    save(client, "project", "Workflow Lab", fields={
        "kind": "AI-assisted",
        "responsibilities": "Defined requirements for workflow automation and wrote integration tests in Python.",
        "technologies": "Python, FastAPI, Redis",
    }).raise_for_status()
    save(client, "project", "Document Portal", fields={
        "responsibilities": "Wrote integration tests in Python.",
        "features": "The team used Gemini to summarize documents.",
        "technologies": "Gemini, React",
    }).raise_for_status()
    job = client.post(BASE + "/jobs/manual", json={
        "title": "Stage PFE – AI Engineer", "company": "TRIGO", "url": "https://example.org/applied-ai",
        "description": "Vos missions : Intégrer des agents IA dans des applications internes. "
                       "Automatiser les processus de traitement de documents. Tester les workflows.",
    }).raise_for_status().json()["id"]
    opts = {"kind": "letter", "job_id": job, "language": "fr"}
    plan = client.post(DOCS + "/draft", json=opts).raise_for_status().json()
    assert plan["draft_warnings"] and any("Workflow Lab" in warning for warning in plan["draft_warnings"])
    route = "/api/profile/localization/fr"
    queued = client.get(route).raise_for_status().json()
    portal = next(item for item in queued["items"] if item["title"] == "Document Portal")
    lab = next(item for item in queued["items"] if item["title"] == "Workflow Lab")
    assert portal["suggestion"] == "J’ai écrit des tests d’intégration en Python."
    assert not lab["suggestion"]
    assert not next(row for row in snapshot(client)["entries"] if row["id"] == portal["id"])["fields"].get("wording_fr")
    localized = {"revision": queued["revision"], "entries": [
        {"id": lab["id"], "wording": "J’ai défini les besoins d’automatisation et écrit des tests d’intégration en Python dans un projet assisté par l’IA."},
        {"id": portal["id"], "wording": portal["suggestion"]},
    ]}
    client.post(route, json=localized).raise_for_status()
    assert client.post(route, json=localized).status_code == 409
    assert next(row for row in snapshot(client)["entries"] if row["id"] == lab["id"])["fields"]["responsibilities"] == lab["evidence"]["responsibilities"]
    client.post("/api/profile/localization/en", json={
        "revision": snapshot(client)["revision"], "entries": [
            {"id": lab["id"], "wording": "I defined requirements for workflow automation and wrote integration tests in Python on an AI-assisted project."},
            {"id": portal["id"], "wording": "I wrote integration tests in Python on our team project."},
        ],
    }).raise_for_status()
    for language in ("fr", "en"):
        for kind in ("cv", "letter", "email"):
            options = opts | {"kind": kind, "language": language}
            plan = client.post(DOCS + "/draft", json=options).raise_for_status().json()
            doc = client.post(DOCS, json=options | {
                "revision": plan["revision"], "entries": plan["selected"],
            }).raise_for_status().json()
            data = client.get(f"{DOCS}/{doc['id']}/file?format={'pdf' if kind != 'email' else 'text'}").raise_for_status().content
            if kind != "email":
                pages = [page for page in check_output(["pdftotext", "-", "-"], input=data).decode().split("\f") if page.strip()]
                assert len(pages) == 1
                text = " ".join(pages[0].split())
            else:
                text = data.decode()
            assert "Workflow Lab" in text and "Python" in text
            assert all(skill not in text for skill in ("Gemini", "Redis", "SQL"))
            if kind == "cv":
                assert "Example Institute" in text and "2024–2027" in text and "Document Portal" in text
            else:
                assert "TRIGO" in text
            if kind == "letter":
                assert not doc["quality_issues"]
                assert "J’aimerais apprendre" in text if language == "fr" else "I would like to learn" in text
            if kind == "email":
                assert "attached" not in text and "pièce jointe" not in text and "Document Portal" not in text


def test_reclassify_preserves_review_and_explicit_native_import(client, monkeypatch):
    account = "owner@example.test"
    monkeypatch.setattr(client.app.state.gmail, "status", lambda: {"account": account})
    rows = [
        ("Pourquoi le mail de remerciement est utile après un entretien d’embauche", "", "interview", False),
        ("Quatre conseils pour réussir sa lettre de motivation et décrocher un entretien", "", "interview", True),
        ("Nouvelles offres à Rabat", "Poste: Stage développement backend · Employeur: Atelier Exemple · Lieu: Rabat https://www.linkedin.com/jobs/view/123456", "job_alert", False),
        ("Téléchargez notre application mobile", "", "response", False),
    ]
    with Session(client.app.state.engine) as db, db.begin():
        for index, (subject, excerpt, category, confirmed) in enumerate(rows):
            db.add(Message(account=account, remote=str(index), thread=str(index), sender="alerts@" + ("jooble.org" if index == 3 else "linkedin.com"),
                           subject=subject, excerpt=excerpt, category=category, confirmed=confirmed, received=1000, facts={}))
    assert client.post(G + "/messages/reclassify").json() == {"scanned": 3, "changed": 2, "next_after": None}
    data = {row["subject"]: row for row in client.get(G + "/messages").json()}
    assert [data[row[0]]["category"] for row in rows] == ["newsletter", "interview", "job_alert", "promotion"]
    listing = data[rows[2][0]]
    assert client.get(BASE + "/jobs").json()["total"] == 0
    route = G + f"/messages/{listing['id']}/import-listing"
    key = client.post(route).raise_for_status().json()["id"]
    assert client.post(route).raise_for_status().json() == {"id": key, "created": False}
    saved = client.get(BASE + f"/jobs/{key}").json()
    assert saved["availability"] == "unverified" and saved["company_source"] == "native_alert"


def test_cancelled_queued_interview_is_skipped_before_delivery(client, configured, monkeypatch):
    from app.applications.workflow import write

    worker, _ = configured
    cfg = worker.config()
    now = int(time.time())
    with write(worker.engine) as db:
        worker.cursor(db, cfg.owner)
        interview = Interview(uid="cancel-later", revision=1, starts=now + 3600, state="synced",
                              details={"company":"Example", "position":"Intern", "kind":"interview",
                                       "timezone":"Africa/Casablanca"})
        db.add(interview)
        db.flush()
        key = f"reminder:{interview.id}:{interview.starts}"
        interview_id = interview.id
    worker.collect(cfg)
    with write(worker.engine) as db:
        assert db.get_one(Delivery, (cfg.owner, key)).state == "queued"
        db.get_one(Interview, interview_id).state = "cancelled"

    async def unexpected(*_args, **_kwargs):
        raise AssertionError("Cancelled reminder reached bot transport")

    monkeypatch.setattr(worker.bot, "call", unexpected)
    assert asyncio.run(worker.deliver(cfg, key)) == "skipped"


def test_scheduled_jooble_continues_after_utc_budget_without_starving_other_clocks(client, credential, monkeypatch):
    stamp = [datetime(2026, 12, 15, 23, 59, tzinfo=UTC).timestamp()]
    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=lambda: stamp[0]))
    monkeypatch.setattr("app.agent.scheduler.timestamp", lambda: int(stamp[0]))
    monkeypatch.setenv("JOBAGENT_JOOBLE_DAILY_BUDGET", "1")
    # These integration clocks remain independent of the discovery quota.
    pending = client.post(BASE + "/presets", json={"name": "Quota fixture", "config": {
        "sources": ["jooble"], "keyword": "backend internship", "location": "Morocco",
    }}).raise_for_status().json()["id"]
    configure(client, mode="assisted", presets=[pending], enabled_tasks=["discovery", "gmail", "calendar", "notifications"])
    calls = []
    row = jooble.parse_response({"jobs": [RESULT], "totalCount": 1}, "mock-key", 1)["rows"][0]

    async def fetch(_, cfg):
        calls.append(cfg._page_offset)
        return {"rows": [row], "next_offset": 1} if cfg._page_offset == 0 else {"rows": [row]}

    client.app.state.discovery.fetch = fetch
    with Session(client.app.state.engine) as db, db.begin():
        db.get_one(Clock, "discovery").due = int(stamp[0])
    control(client, "start")
    first = status(client)["history"][0]["id"]
    paused = wait(client, first)
    assert paused["status"] == "partial" and paused["counts"]["pending_queries"] == 1 and calls == [0]
    with Session(client.app.state.engine) as db, db.begin():
        search = db.scalar(select(Search))
        assert search.reports[0]["next_offset"] == 1
        assert db.get_one(Clock, "discovery").due == int(stamp[0]) + 60
        # Prior to midnight a separate wake can run the unrelated clocks.
        for name in ("gmail", "calendar", "notifications"):
            db.get_one(Clock, name).due = int(stamp[0])
    control(client, "start")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        finished = {r["task"] for r in status(client)["history"] if r["ended"]}
        if {"gmail", "calendar", "notifications"} <= finished:
            break
        time.sleep(.03)
    else:
        raise AssertionError("Independent integration schedules did not run")
    assert calls == [0]
    stamp[0] += 61
    control(client, "start")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with Session(client.app.state.engine) as db:
            if db.scalar(select(Search)).status == "completed":
                assert len(db.scalars(select(Search)).all()) == 1
                assert len(db.scalars(select(Job)).all()) == 1
                assert sum(db.scalars(select(JoobleUsage.requests))) == 2
                break
        time.sleep(.03)
    else:
        raise AssertionError("Scheduled discovery did not resume its page")
    assert calls == [0, 1]


def test_discovery_worker_restart_recovers_committed_jooble_page(directory, credential, monkeypatch):
    from test_profile import authorize, local

    now = [datetime(2026, 12, 15, 23, 59, tzinfo=UTC).timestamp()]
    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=lambda: now[0]))
    monkeypatch.setenv("JOBAGENT_JOOBLE_DAILY_BUDGET", "1")
    cursors = []
    raw = jooble.parse_response({"jobs": [RESULT], "totalCount": 1}, "mock-key", 1)["rows"]

    async def fetch(_, config):
        cursors.append(config._page_offset)
        return {"rows": raw, "next_offset": 1} if config._page_offset == 0 else {"rows": raw}

    with local(directory) as c:
        authorize(c, directory)
        c.app.state.discovery.fetch = fetch
        preset = c.post(BASE + "/presets", json={"name": "Restart fixture", "config": {
            "sources": ["jooble"], "keyword": "backend internship", "location": "Morocco",
        }}).raise_for_status().json()["id"]
        configure(c, mode="assisted", presets=[preset], enabled_tasks=["discovery"])
        control(c, "start")
        from test_agent import launch
        assert wait(c, launch(c, "discovery"))["status"] == "partial"
        search_id = c.get(BASE + "/searches").json()[0]["id"]
        # Simulate the status left when a process exits before its shutdown checkpoint.
        with Session(c.app.state.engine) as db, db.begin():
            search = db.get_one(Search, search_id)
            assert search.reports[0]["next_offset"] == 1
            search.status = "running"
    with local(directory) as c:
        authorize(c, directory)
        c.app.state.discovery.fetch = fetch
        assert c.get(BASE + "/searches").json()[0]["status"] == "interrupted"
        now[0] += 61
        assert wait(c, launch(c, "discovery"))["status"] == "completed"
        search, = c.get(BASE + "/searches").json()
        assert search["id"] == search_id and search["jooble_requests"] == 2 and cursors == [0, 1]
        assert c.get(BASE + "/jobs").json()["total"] == 1
