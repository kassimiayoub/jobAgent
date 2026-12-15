import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.discovery import jooble
from app.discovery.models import JoobleUsage, SourceLimit
from app.discovery.rules import Config
from test_discovery import BASE, ROW, finish
from test_profile import client, directory, save

KEY = "fake-jooble-morocco-key"
LINK = "https://ma.jooble.org/jdp/8319274?ckey=tracker"
RESULT = {
    "id": 8319274, "title": "Stage PFE développeur backend", "company": "Synthetic employer",
    "location": "Casablanca", "snippet": "<p>Develop a web API. Required: Python.</p>",
    "source": "example.test", "updated": "2026-12-12T09:45:00+01:00", "link": LINK,
}


@pytest.fixture
def credential(directory):
    path = directory / jooble.KEY_FILE
    path.write_text(KEY)
    path.chmod(0o600)
    return path


def upstream(status, body=None, retry=None, fail=False):
    calls = []

    class Connection:
        def __init__(self, host, timeout):
            assert host == "ma.jooble.org" and timeout == 8

        def set_debuglevel(self, level):
            assert level == 0

        def request(self, method, path, data, headers):
            assert method == "POST" and path == "/api/" + KEY
            assert headers["Content-Type"] == "application/json"
            calls.append(json.loads(data))
            if fail:
                raise OSError("transport failure at https://ma.jooble.org/api/" + KEY)

        def getresponse(self):
            return SimpleNamespace(status=status, read=lambda _: json.dumps(body).encode(),
                                   getheader=lambda *args: retry or "")

        def close(self):
            pass

    return Connection, calls


def test_transport_parses_snippets_dates_links_and_pagination(directory, credential, caplog):
    injected = RESULT | {"id": 50, "link": "https://evil.test/external"}
    echoed = RESULT | {"id": 200, "company": KEY, "snippet": "<p>" + KEY + "</p>"}
    restricted = RESULT | {"id": 700, "source": "ma.indeed.com"}
    connect, calls = upstream(200, {"jobs": [RESULT, injected, echoed, restricted], "totalCount": 41})
    data = jooble.request_page(directory, "Backend Developer Intern", "Maroc", 1, connect)
    assert calls == [{"keywords": "Backend Developer Intern", "location": "Maroc", "page": 2, "ResultOnPage": 20}]
    assert data["next_offset"] == 2 and data["unavailable_details"] == data["restricted_origin"] == 1
    row = data["rows"][0]
    assert row["job_url"] == LINK and row["jooble_origin"] == "example.test"
    assert "date_posted" not in row and row["jooble_updated"] == "2026-12-12T08:45:00+00:00"
    assert row["plain"] == "Develop a web API. Required: Python."
    assert KEY not in json.dumps(data) and KEY not in caplog.text


@pytest.mark.parametrize(("code", "fails", "substring"), [
    (401, False, "rejected"), (503, False, "HTTP 503"), (301, False, "HTTP 301"),
    (200, False, "invalid data"), (200, True, "[redacted]"),
])
def test_transport_failures_are_bounded_and_redacted(directory, credential, caplog, code, fails, substring):
    connect, calls = upstream(code, {"jobs": KEY}, fail=fails)
    data = jooble.request_page(directory, "Stage", "Maroc", 0, connect)
    assert substring in data["error"] and len(calls) == 1
    assert KEY not in json.dumps(data) and KEY not in caplog.text


def test_http_429_waits_for_utc_reset_and_honors_retry_after(directory, credential):
    now = datetime(2026, 12, 13, 23, 59, 0, tzinfo=UTC).timestamp()
    connect, _ = upstream(429, retry="120")
    data = jooble.request_page(directory, "stage", "Maroc", 0, connect, now)
    assert data["rate_limited"] and data["cooldown"] == 120
    assert jooble.quota_window(now)[1] == now + 60
    assert jooble.parse_response({"totalCount": 99, "jobs": [RESULT]}, KEY, 3)["limited"] is True


def test_quota_shared_by_test_and_discovery_and_resumes_next_utc_day(client, credential, monkeypatch):
    stamp = [datetime(2026, 12, 13, 23, 58, tzinfo=UTC).timestamp()]
    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=lambda: stamp[0]))
    monkeypatch.setenv("JOBAGENT_JOOBLE_DAILY_BUDGET", "1000")
    engine = client.app.state.engine
    with Session(engine) as db, db.begin():
        db.add(JoobleUsage(day=jooble.quota_window(stamp[0])[0], requests=99))
    calls = []

    async def fake(source, cfg):
        calls.append((source, cfg.keyword, cfg.location, cfg._page_offset))
        return {"rows": jooble.parse_response({"jobs": [RESULT], "totalCount": 1}, KEY, 1)["rows"]}

    client.app.state.discovery.fetch = fake
    path = BASE + "/sources/jooble/test"
    response = client.post(path, json={}).raise_for_status().json()
    assert response["ok"] and response["budget"] == response["used"] == 100
    assert client.get(BASE + "/jobs").json()["total"] == 0
    stamp[0] += 61
    started = client.post(BASE + "/searches", json={
        "sources": ["jooble"], "locations": ["Morocco", "Casablanca", "France"],
        "keywords": ["Stage PFE", "Stage PFE informatique"], "months": 6,
    }).raise_for_status().json()["id"]
    run = finish(client)
    assert run["status"] == "paused" and run["jooble_requests"] == 0 and run["planned"] == 2
    assert all(report["next_offset"] == 0 and report["deferred"] for report in run["reports"])
    assert len(calls) == 1
    stamp[0] += 61
    client.post(f"{BASE}/searches/{started}/resume", json={}).raise_for_status()
    run = finish(client)
    assert run["status"] == "completed" and run["jooble_requests"] == 1
    assert len(calls) == 2 and calls[1] == ("jooble", "Stage PFE informatique", "Maroc", 0)
    assert client.get(BASE + "/sources").json()["jooble"]["used"] == 1
    job, = client.get(BASE + "/jobs").json()["items"]
    assert job["published"] is None and job["freshness"] == "unknown" and job["availability"] == "unverified" and job["availability_verified_at"] is None
    assert job["jooble_url"] == LINK and job["jooble_origin"] == "example.test"
    assert client.get(BASE + "/stats").json()["review"] == 1
    assert KEY not in json.dumps([run, job, response])
    assert save(client, "skill", "Python").is_success
    analyzed = client.post(BASE + f"/jobs/{job['id']}/analyze", json={}).raise_for_status().json()
    assert analyzed["score"] is None and analyzed["matching"] == ["Python"]
    assert "full listing" in analyzed["eligibility"]


def test_rate_limit_preserves_cursor_and_deduplicates_after_resuming(client, credential, monkeypatch):
    stamp = [datetime(2026, 12, 13, 23, 30, tzinfo=UTC).timestamp()]
    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=lambda: stamp[0]))
    raw = jooble.parse_response({"jobs": [RESULT], "totalCount": 1}, KEY, 1)["rows"]
    calls = []

    def advance(to):
        stamp[0] = to

    async def fake(_, cfg):
        calls.append(cfg._page_offset)
        if len(calls) == 1:
            return {"rows": raw, "next_offset": 1}
        if len(calls) == 2:
            return {"error": "Jooble reported its request limit.", "rate_limited": True, "cooldown": 3600}
        return {"rows": raw + [raw[0] | {"id": "6", "title": "Stage PFE backend PHP",
                                         "job_url": "https://ma.jooble.org/jdp/6",
                                         "jooble_url": "https://ma.jooble.org/jdp/6"}]}

    runner = client.app.state.discovery
    real_query = runner.query_jooble

    async def fast_query(*args):
        result = await real_query(*args)
        if result.get("next_offset") == 1:
            # Make the normal cooldown expire before the page continuation is selected.
            advance(stamp[0] + 61)
        return result

    runner.fetch, runner.query_jooble = fake, fast_query
    key = client.post(BASE + "/searches", json={"sources": ["jooble"], "location": "Morocco"}).raise_for_status().json()["id"]
    paused = finish(client)
    assert paused["status"] == "paused" and paused["reports"][0]["next_offset"] == 1
    assert paused["jooble_requests"] == 2 and calls == [0, 1]
    advance(stamp[0] + 3601)
    client.post(f"{BASE}/searches/{key}/resume", json={}).raise_for_status()
    run = finish(client)
    assert run["status"] == "completed" and calls == [0, 1, 1]
    report, = run["reports"]
    assert report["pages"] == 2 and report["rejections"]["duplicate"] == 1 and report["added"] == 2


def test_cross_source_dedup_preserves_owner_decision_and_provenance(client, credential):
    row = jooble.parse_response({"jobs": [RESULT], "totalCount": 1}, KEY, 1)["rows"][0]
    row["job_url_direct"] = ROW["job_url"]

    async def fake(source, _):
        return {"rows": [ROW] if source == "scalian" else [row]}

    client.app.state.discovery.fetch = fake
    client.post(BASE + "/searches", json={"sources": ["scalian", "jooble"], "location": "Morocco"}).raise_for_status()
    run = finish(client)
    job, = client.get(BASE + "/jobs").json()["items"]
    assert run["status"] == "completed" and sum(report["added"] for report in run["reports"]) == 1
    assert job["source"] == "scalian" and job["jooble_url"] == LINK and not job["description_is_snippet"]
    assert job["published"] and job["url"].startswith("https://example.org")


def test_credential_permissions_and_country_plan(client, credential, monkeypatch):
    credential.chmod(0o644)
    status = client.get(BASE + "/sources").json()["jooble"]
    assert not status["configured"] and "owner-only" in status["setup"]
    assert not client.post(BASE + "/sources/jooble/test", json={}).json()["ok"]
    assert client.post(BASE + "/searches", json={"sources": ["jooble"], "location": "France"}).status_code == 422
    assert Config(sources=["jooble"], locations=["France", "Rabat", "Casablanca"]).combinations() == [
        ("jooble", "Stage PFE", "Rabat"), ("jooble", "Stage PFE", "Casablanca"),
    ]
    assert jooble.daily_budget() == 60
    monkeypatch.setenv("JOBAGENT_JOOBLE_DAILY_BUDGET", "-10")
    assert jooble.daily_budget() == 1
    with Session(client.app.state.engine) as db:
        assert db.scalar(select(JoobleUsage)) is None and db.get(SourceLimit, jooble.SOURCE) is None


def test_per_run_request_cap_leaves_daily_quota_for_other_searches(client, credential, monkeypatch):
    clock = [datetime(2026, 12, 13, 12, tzinfo=UTC).timestamp()]
    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=lambda: clock[0]))
    runner = client.app.state.discovery
    fetch_calls = []

    async def fake(_, cfg):
        fetch_calls.append((cfg.keyword, cfg._page_offset))
        return {"rows": [], "next_offset": cfg._page_offset + 1}

    query = runner.query_jooble

    async def advance(*args):
        result = await query(*args)
        clock[0] += 61
        return result

    runner.fetch, runner.query_jooble = fake, advance
    keywords = ["Stage PFE informatique", "Software Engineer Intern", "Backend Developer Intern",
                "Full Stack Developer Intern", "Stage DevOps", "Frontend Developer Intern",
                "Embedded Software Internship", "AI Application Development Internship", "Stage bases de données"]
    client.post(BASE + "/searches", json={
        "sources": ["jooble"], "location": "Morocco", "keywords": keywords,
    }).raise_for_status()
    run = finish(client)
    assert run["status"] == "partial" and run["jooble_requests"] == 8
    assert fetch_calls == [(term, 0) for term in keywords[:8]]
    assert all("next_offset" not in item and item["limit_reason"] for item in run["reports"])
    assert client.get(BASE + "/sources").json()["jooble"]["used"] == 8
