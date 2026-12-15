import time

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.applications.models import Application
from app.applications.workflow import write
from app.calendar.models import Interview
from app.database import Activity
from app.discovery.models import Job
from app.gmail.models import Message
from app.matching.rules import VERSION
from app.telegram.models import Delivery, TelegramCursor
from app.telegram.transport import Bot, BotError
from app.telegram.worker import TelegramWorker
from test_applications import BASE as APPLICATIONS, job
from test_profile import client, directory

BASE = "/api/profile/telegram"
SECRET = "123456789:abcdefghijklmnopqrstuv"
CHAT = 123456789
PREFERENCES = ["jobs", "high_match", "packages", "recruiters", "invitations", "reminders", "errors"]


@pytest.fixture
def configured(client, directory):
    worker = client.app.state.telegram
    path = directory / "telegram"
    path.mkdir(mode=0o700)
    token = path / "token"
    token.write_text(SECRET)
    token.chmod(0o600)
    result = client.post(BASE+"/settings", json={"chat_id":CHAT, "enabled":False,
                         "minimum_score":80, "notifications":PREFERENCES})
    result.raise_for_status()
    return worker, token


def test_settings_and_authorized_test_delivery(client, configured, monkeypatch):
    worker, token = configured
    token.chmod(0o644)
    assert not client.get(BASE+"/status").json()["token_configured"]
    assert client.post(BASE+"/settings",json={"chat_id":CHAT,"enabled":True}).status_code == 422
    token.chmod(0o600)
    assert client.post(BASE+"/settings",json={"chat_id":-CHAT}).status_code == 422
    attempts = []

    async def call(secret, method, **payload):
        assert secret == SECRET
        if method == "sendMessage":
            attempts.append(payload)
        return {"is_bot":True}

    monkeypatch.setattr(worker.bot,"call",call)
    assert client.post(BASE+"/test").json()["state"] == "sent"
    assert client.post(BASE+"/test").json()["state"] == "sent"
    assert len(attempts) == 1 and attempts[0]["chat_id"] == CHAT
    assert SECRET not in client.get(BASE+"/status").text
    assert client.post(BASE+"/test",headers={"Origin":"https://foreign.example"}).status_code == 403


def test_commands_and_persisted_retry_state(client, configured, monkeypatch):
    worker, _ = configured
    cfg = worker.config()

    def news(update_id, text, user=CHAT, chat=CHAT, kind="private"):
        return {"update_id":update_id,"message":{
            "text":text,"chat":{"id":chat,"type":kind},"from":{"id":user},
        }}

    batch = [
        news(1,"/status",user=42), news(2,"/jobs",kind="group"),
        news(3,"/jobs",chat=-1234), news(4,"/status"),
        news(5,"/send-email"), news(6,"/interviews"), news(7,"/jobs extra"),
    ]
    worker.ingest(cfg, batch)
    replacement = TelegramWorker(client.app.state)
    replacement.ingest(cfg, batch)
    with Session(worker.engine) as db:
        assert db.get(TelegramCursor, cfg.owner).offset == 8
        assert set(db.scalars(select(Delivery.key))) == {"command:4", "command:6"}
    attempts = []
    async def fake(*args, **kwargs):
        attempts.append(kwargs)
        if len(attempts) <= 2:
            raise BotError("Rate limited",retry_after=1)
        if len(attempts) == 3:
            return {"message_id":12}
        raise BotError("Response interrupted", uncertain=True)
    monkeypatch.setattr(worker.bot,"call",fake)
    for state in ("queued","queued","sent"):
        assert client.portal.call(worker.deliver,cfg,"command:4") == state
        with write(worker.engine) as db:
            db.get(Delivery,(cfg.owner,"command:4")).due = 0
    assert client.portal.call(worker.deliver,cfg,"command:4") == "sent"
    assert client.portal.call(worker.deliver,cfg,"command:6") == "uncertain"
    assert client.portal.call(worker.deliver,cfg,"command:6") == "uncertain"
    assert len(attempts) == 4 and all(attempt["chat_id"] == CHAT for attempt in attempts)


def test_notification_summaries_and_deduplication(client, configured, monkeypatch):
    worker, _ = configured
    cfg = worker.config()
    now = int(time.time())
    with write(worker.engine) as db:
        worker.cursor(db,cfg.owner)
    role = job(client,"Software Developer Intern")
    app = client.post(APPLICATIONS,json={"job_id":role}).json()["id"]
    with write(worker.engine) as db:
        from app.discovery.availability import record_evidence
        record_evidence(db.get(Job,role), closed=False, source="owner")
        db.get(Job,role).match_score = 92
        db.get(Job,role).analysis = {"version": VERSION, "required_gaps": []}
        application = db.get(Application,app)
        application.status = "awaiting_approval"
        for category in ("response","interview","technical_test"):
            db.add(Message(account="mail@example.test",remote=category,thread="t",sender="hidden@example.test",
                           subject="Sensitive subject",excerpt="Private recruiter body here", received=1000,
                           category=category,confirmed=False,facts={},application_id=app))
        db.add(Interview(uid="sample", revision=1, application_id=app, starts=now+3600,
                         state="synced", details={"company":"Example","position":"Intern", "kind":"technical_test",
                         "notes":"Confidential prep", "timezone":"Africa/Casablanca"}))
        db.add(Activity(message="Discovery search failed",created_at=application.created))
    monkeypatch.setattr(client.app.state.gmail,"status",lambda: {"account":"mail@example.test"})
    worker.collect(cfg)
    worker.collect(cfg)
    with Session(worker.engine) as db:
        deliveries = list(db.scalars(select(Delivery)))
        assert len(deliveries) == 8
        messages = "\n".join(row.message for row in deliveries)
    for label in ("Verified open internship", "Internship with matching evidence", "Match 92",
                  "Application awaiting approval", "Recruiter response", "Review interview invitation",
                  "Technical test deadline", "Discovery search failed"):
        assert label in messages
    for private in ("hidden@example.test","Private recruiter body","Confidential prep",SECRET):
        assert private not in messages
    assert "http://127.0.0.1:5173" in messages


def test_bot_transport_uses_fixed_api_and_sanitizes_errors(directory, monkeypatch, caplog):
    calls = []
    def reply(request):
        calls.append(request.url.host)
        return httpx.Response(429,json={"parameters":{"retry_after":28}})
    transport = httpx.MockTransport(reply)
    client_class = httpx.AsyncClient
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw: client_class(transport=transport,**kw))
    import asyncio
    with caplog.at_level("INFO", logger="httpx"), pytest.raises(BotError) as error:
        asyncio.run(Bot(directory).call(SECRET,"getMe"))
    assert error.value.retry_after == 28 and SECRET not in str(error.value)
    assert calls == ["api.telegram.org"] and SECRET not in caplog.text


def test_enabled_polling_delivers_only_to_authorized_chat(client, configured, monkeypatch):
    worker, _ = configured
    received = []

    async def fake(token, method, **payload):
        assert token == SECRET
        if method == "getUpdates":
            assert payload["allowed_updates"] == ["message"]
            return [
                {"update_id":11,"message":{"chat":{"id":55,"type":"private"},"from":{"id":55},"text":"/status"}},
                {"update_id":12,"message":{"chat":{"id":CHAT,"type":"private"},"from":{"id":CHAT},"text":"/status"}},
            ]
        received.append(payload)
        return {"message_id":1}

    monkeypatch.setattr(worker.bot,"call",fake)
    client.post(BASE+"/settings",json={"chat_id":CHAT,"enabled":True}).raise_for_status()
    for _ in range(120):
        if received:
            break
        time.sleep(0.02)
    assert len(received) == 1 and received[0]["chat_id"] == CHAT
    assert "JobAgent is running" in received[0]["text"]
    assert client.get(BASE+"/status").json()["connected"]
    client.post(BASE+"/settings",json={"chat_id":CHAT,"enabled":False}).raise_for_status()


def test_daily_summary_and_public_application_link(client, configured):
    from dataclasses import replace
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    worker, _ = configured
    cfg = replace(worker.config(), notifications=("jobs", "high_match", "daily_summary"))
    with write(worker.engine) as db:
        worker.cursor(db, cfg.owner)
    key = job(client, "Backend internship")
    with write(worker.engine) as db:
        listing = db.get(Job, key)
        listing.source = "coface"
        listing.published = datetime.now(ZoneInfo("Africa/Casablanca")).date() - timedelta(days=1)
        listing.url = "https://jobs.smartrecruiters.com/Coface/42?tracking=private"
        listing.match_score = 92
        listing.analysis = {"version": VERSION, "matching": ["Private verified evidence"], "required_skills": ["Docker"], "required_gaps": ["Docker"]}
    worker.collect(cfg)
    worker.collect(cfg)
    with Session(worker.engine) as db:
        rows = list(db.scalars(select(Delivery).where(Delivery.owner == cfg.owner)))
        assert len(rows) == 2
        digest, = [row.message for row in rows if row.key.startswith("digest:")]
        assert "Backend internship" in digest and "https://jobs.smartrecruiters.com/Coface/42" in digest
        assert "private" not in digest.lower()
        assert not any(row.key.startswith("match:") for row in rows)
        message = next(row.message for row in rows if row.key.startswith("job:"))
        assert "https://jobs.smartrecruiters.com/Coface/42" in message
        assert "Docker" in message and "1 matching verified skills" in message
        assert "private" not in message.lower()


def test_jooble_snippet_notifies_once_without_claiming_a_strong_match(client, configured):
    worker, _ = configured
    cfg = worker.config()
    with write(worker.engine) as db:
        worker.cursor(db, cfg.owner)
    key = job(client, "Software Developer Intern")
    with write(worker.engine) as db:
        listing = db.get(Job, key)
        listing.source = "jooble"
        listing.jooble_url = "https://ma.jooble.org/jdp/8306"
        listing.description_is_snippet = True
        listing.match_score = 98
        listing.analysis = {"version": VERSION, "required_gaps": []}
        listing.published = None
    worker.collect(cfg)
    worker.collect(cfg)
    with Session(worker.engine) as db:
        deliveries = list(db.scalars(select(Delivery)))
    delivery, = deliveries
    assert delivery.key == f"job:{key}"
    assert "Jooble Morocco" in delivery.message and "https://ma.jooble.org/jdp/8306" in delivery.message
    assert "provider excerpt" in delivery.message.lower() and "Publication date unknown" in delivery.message
    assert "98/100" not in delivery.message


def test_linked_duplicate_records_share_new_opportunity_notification(client, configured):
    from app.discovery.models import DuplicateReview

    worker, _ = configured
    config = worker.config()
    with write(worker.engine) as db:
        worker.cursor(db, config.owner)
    first = job(client, "Software Developer Intern")
    second = job(client, "Software Developer Intern — Platform")
    assert first != second
    with write(worker.engine) as db:
        db.add(DuplicateReview(first_id=first, second_id=second, same_opportunity=True))
    worker.collect(config)
    worker.collect(config)
    with Session(worker.engine) as db:
        keys = list(db.scalars(select(Delivery.key)))
    assert keys == [f"job:{first}"]
