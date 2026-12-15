import asyncio
import time
from datetime import UTC, datetime
import httpx
import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.discovery.models import Search, SourceLimit
from app.discovery.rules import Config, normalize
from app.discovery.sources import SourceError, fetch
from test_profile import client, directory, local, authorize, save

BASE = "/api/profile/discovery"
ROW = {
    "id": "synthetic",
    "title": "Stage PFE développeur backend",
    "company": "Synthetic employer",
    "location": "Casablanca, Maroc",
    "date_posted": str(datetime.now(UTC).date()),
    "job_url": "https://example.org/jobs/1?utm_source=test",
    "description": "<p>Python · 6 mois</p>",
    "plain": "Python · 6 mois",
}


def finish(c):
    for _ in range(100):
        row = c.get(BASE + "/searches").json()[0]
        if row["status"] != "running":
            return row
        time.sleep(0.01)
    pytest.fail("Search did not finish")


def test_api_discovery(client):
    assert save(client, "skill", "Python").is_success
    assert save(client, "destination", "Morocco").is_success
    cfg = client.get(BASE + "/config").json()
    assert cfg["defaults"]["location"] == "Morocco" and cfg["skills"] == ["Python"]

    async def mocked(source, config):
        if source == "screeningpass":
            return {"error": "Source returned HTTP 429", "cooldown": 120}
        return {"rows": [ROW, ROW, ROW | {"job_url": "javascript:invalid"}]}

    client.app.state.discovery.fetch = mocked
    config = cfg["defaults"] | {
        "keywords": ["Stage PFE"],
        "locations": ["Morocco"],
        "sources": ["arbeitnow", "screeningpass"],
    }
    assert client.post(BASE + "/searches", json=config).status_code == 202
    r = finish(client)
    assert r["status"] == "partial" and r["reports"][0] == {
        "source": "arbeitnow",
        "keyword": "Stage PFE",
        "location": "Morocco",
        "distinct": 1,
        "seen": 3,
        "added": 1,
        "existing": 1,
        "filtered": 1,
        "rejections": {"duplicate": 1, "missing_fields": 1},
    }
    job = client.get(
        BASE + "/jobs", params={"q": "backend", "location": "Casa"}
    ).json()["items"][0]
    assert job["skills"] == ["Python"] and job["priority"] > 0
    assert job["availability"] == "unverified" and job["last_seen"] and job["availability_verified_at"] is None
    path = BASE + f"/jobs/{job['id']}"
    assert client.post(path + "/availability", json={"unavailable": True}).json()["availability"] == "closed"
    assert client.get(path).json()["availability"] == "closed"
    assert client.post(path + "/availability", json={"unavailable": False}).json()["availability"] == "open"

    path = BASE + "/jobs/" + str(job["id"])
    assert client.get(path).json()["original_description"] == ROW["description"]
    assert client.post(path + "/state", json={"state": "shortlisted"}).is_success
    assert client.get(BASE + "/jobs?state=shortlisted").json()["total"] == 1
    assert client.get(BASE + "/jobs?page=2").json()["items"] == []
    assert client.post(BASE + "/searches", json=config).status_code == 202
    queued = client.get(BASE + "/searches").json()[0]
    assert queued["status"] == "running"
    assert (
        client.get(BASE + "/sources").json()["screeningpass"]["available"] > time.time()
    )
    assert client.post(f"{BASE}/searches/{queued['id']}/cancel", json={}).is_success
    with Session(client.app.state.engine) as db, db.begin():
        db.execute(delete(SourceLimit))
    client.post(BASE + "/searches", json=config)
    assert finish(client)["reports"][0]["added"] == 0
    assert client.get(path).json()["state"] == "shortlisted"
    client.post(path + "/state", json={"state": "dismissed"})
    assert client.get(BASE + "/stats").json()["relevant"] == 0


def test_cancel_and_recovery(directory):
    with local(directory) as c:
        authorize(c, directory)

        async def slow(*args):
            await asyncio.sleep(20)

        c.app.state.discovery.fetch = slow
        key = c.post(BASE + "/searches", json={}).json()["id"]
        assert c.post(BASE + "/searches", json={}).status_code == 409
        assert c.post(f"{BASE}/searches/{key}/cancel", json={}).is_success
        assert finish(c)["status"] == "cancelled"
        with Session(c.app.state.engine) as db, db.begin():
            db.add(
                Search(
                    started=datetime.now(UTC), status="running", config={}, reports=[]
                )
            )
    with local(directory) as c:
        authorize(c, directory)
        assert finish(c)["status"] == "interrupted"


def test_validation(client):
    assert (
        client.post(BASE + "/searches", json={"sources": ["linkedin"]}).status_code
        == 422
    )
    assert client.post(BASE + "/searches", json={"sources": []}).status_code == 422
    assert client.get(BASE + "/jobs?size=5000").status_code == 422
    del client.headers["X-JobAgent-Key"]
    assert client.get(BASE + "/config").status_code == 401
    assert client.post(BASE + "/searches", json={}).status_code == 401


@pytest.mark.parametrize(
    "params",
    [
        {"days": 1},
        {"kind": "apprenticeship"},
        {"skill": "Java"},
        {"location": "France"},
        {"months": 4},
    ],
)
def test_filters(params):
    cfg = Config(**({"location": "Morocco"} | params))
    assert (
        normalize(
            ROW | {"date_posted": "2001-01-01"} if "days" in params else ROW, cfg, []
        )
        is None
    )


def test_public_source_transport():
    def upstream(req):
        assert req.url.host == "www.arbeitnow.com"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "slug": "1",
                        "title": "Software Intern",
                        "company_name": "Synthetic",
                        "url": "https://example.org/1",
                        "location": "Paris",
                        "description": "<p>Python</p>",
                        "created_at": 1700000000,
                        "remote": True,
                        "job_types": ["Internship"],
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(upstream)) as client:
        row = fetch("arbeitnow", Config(), client)[0]
        assert row["plain"] == "Python" and row["is_remote"]
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(429, headers={"Retry-After": "900"})
        )
    ) as c:
        with pytest.raises(SourceError) as err:
            fetch("arbeitnow", Config(), c)
        assert err.value.cooldown == 900


def test_screeningpass_contract(monkeypatch):
    monkeypatch.setattr("app.discovery.sources.time.sleep", lambda _: None)
    key = "0c9ab03c-0188-43af-9c6e-d31360fc0732"

    def upstream(request):
        if request.url.path.endswith(key + "/"):
            return httpx.Response(
                200,
                json={
                    "title": "Stage PFE backend",
                    "company": "Example",
                    "id": key,
                    "url": "https://example.org/careers/12",
                    "description": "<p>Original text</p>",
                    "location": "Paris",
                    "published_at": "2026-12-01",
                    "contract_type": "internship",
                    "contract_duration_min_months": 4,
                    "contract_duration_max_months": 6,
                },
            )
        assert request.url.params["contract_type"] == "internship"
        return httpx.Response(200, json={"jobs": [{"id": key}]})

    cfg = Config(months=5, days=0, sources=["screeningpass"])
    with httpx.Client(transport=httpx.MockTransport(upstream)) as c:
        result = normalize(fetch("screeningpass", cfg, c)[0], cfg, [])
        assert result["description"] == "Original text"
        assert result["original_description"] == "<p>Original text</p>"


def test_licensed_jobspy_parser(monkeypatch):
    cfg = Config(days=0)
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(
                200,
                text="""
        <li data-id-storage-target="item" data-id-storage-item-id="42">
        <div data-cy="serpCard" data-analytics-values-param="{}"></div>
        <a data-cy="offerTitle" href="/fr-fr/emplois/42.html" aria-label="Stage PFE"><h3><p>Stage PFE</p><span>Example</span></h3></a>
        <div><div data-cy="contractCard">Stage</div></div><div data-cy="localisationCard">Paris - 75</div><div>il y a 2 jours</div>
        </li>""",
            )
        )
    ) as c:
        monkeypatch.delenv("JOBAGENT_HELLOWORK_LICENSED", raising=False)
        with pytest.raises(SourceError):
            fetch("hellowork", cfg, c)
        monkeypatch.setenv("JOBAGENT_HELLOWORK_LICENSED", "1")
        row = fetch("hellowork", cfg, c)[0]
        assert row["id"] == "hw-42" and row["title"] == "Stage PFE"


def test_saved_queries_and_manual_links(directory):
    with local(directory) as c:
        authorize(c, directory)
        save(c, "framework", "FastAPI")
        defaults = c.get(BASE + "/config").json()["defaults"]
        assert "Backend Developer Intern" in defaults["keywords"]
        assert defaults["locations"][:3] == ["Morocco", "France", "Remote"]
        body = {"name": "Morocco and remote", "config": defaults}
        saved = c.post(BASE + "/presets", json=body)
        assert saved.status_code == 201
        assert c.post(BASE + "/presets", json=body).status_code == 409
        assert (
            c.post(
                BASE + "/presets", json=body | {"config": {"keywords": [" "]}}
            ).status_code
            == 422
        )
        for url in [
            "javascript:alert(1)",
            "https://user:pass@example.org/a",
            "file:///tmp/x",
        ]:
            assert c.post(BASE + "/jobs/manual", json={"url": url}).status_code == 422
        link = "https://example.org/job/manual"
        result = c.post(
            BASE + "/jobs/manual", json={"url": link + "?utm_source=test"}
        ).json()
        assert result["created"]
        c.post(f"{BASE}/jobs/{result['id']}/state", json={"state": "shortlisted"})
        assert c.post(BASE + "/jobs/manual", json={"url": link}).json() == result | {
            "created": False
        }
    with local(directory) as c:
        authorize(c, directory)
        assert c.get(f"{BASE}/jobs/{result['id']}").json()["state"] == "shortlisted"
        preset = c.get(BASE + "/presets").json()[0]
        assert preset["config"] == defaults
        assert c.post(f"{BASE}/presets/{preset['id']}/remove", json={}).is_success
        assert c.get(BASE + "/presets").json() == []


def test_queued_source_resumes_and_fixed_board_shared(client):
    calls = []

    async def fake(source, cfg):
        calls.append((source, cfg.keyword, cfg.location))
        return {"rows": [ROW]} if source == "nuitee" else {"rows": []}

    client.app.state.discovery.fetch = fake
    with Session(client.app.state.engine) as db, db.begin():
        db.add(SourceLimit(source="arbeitnow", available=time.time() + 0.45))
    cfg = dict(
        sources=["arbeitnow", "nuitee"],
        keywords=["Stage PFE", "Backend", "backend"],
        locations=["Morocco", "Remote"],
        days=0,
    )
    client.post(BASE + "/searches", json=cfg)
    run = finish(client)
    assert [x[0] for x in calls] == ["nuitee", "arbeitnow"]
    assert len(run["reports"]) == 8 and run["status"] == "completed"
    assert sum(r["added"] for r in run["reports"]) == 1
    assert sum(r["existing"] for r in run["reports"]) == 1
    assert all(not r["error"] for r in client.get(BASE + "/sources").json().values())


@pytest.mark.parametrize(
    ("source", "payload", "city"),
    [
        (
            "nuitee",
            {
                "jobs": [
                    {
                        "id": 18,
                        "title": "Software Intern",
                        "location": {"name": "Casablanca"},
                        "content": "&lt;p&gt;Python&lt;/p&gt;",
                        "absolute_url": "https://example.org/n",
                    }
                ]
            },
            "Morocco",
        ),
        (
            "scaleway",
            [
                {
                    "id": "l",
                    "text": "Software Intern",
                    "categories": {"location": "Paris", "commitment": "Internship"},
                    "country": "FR",
                    "description": "<p>Python</p>",
                    "hostedUrl": "https://example.org/l",
                    "workplaceType": "remote",
                }
            ],
            "France",
        ),
    ],
)
def test_public_employer_feeds(source, payload, city):
    cfg = Config(keyword="Software", location=city, days=0)
    with httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload))
    ) as transport:
        fields = normalize(fetch(source, cfg, transport)[0], cfg, ["Python"])
    assert fields["skills"] == ["Python"] and fields["description"] == "Python"


def test_smartrecruiters_morocco(monkeypatch):
    monkeypatch.setattr("app.discovery.sources.time.sleep", lambda _: None)

    def upstream(r):
        assert r.url.path.startswith("/v1/companies/ALTEN/postings")
        if r.url.path.endswith("/postings"):
            assert r.url.params["country"] == "ma"
            return httpx.Response(200, json={"content": [{"id": "42"}]})
        return httpx.Response(
            200,
            json={
                "name": "Stage PFE",
                "id": "42",
                "company": {"name": "ALTEN"},
                "location": {"country": "ma", "city": "Rabat"},
                "applyUrl": "https://example.org/post/42",
                "jobAd": {"sections": {"jobDescription": {"text": "Python"},
                                      "qualifications": {"text": "Knowledge of Docker."}}},
                "releasedDate": "2026-01-01",
            },
        )

    cfg = Config(keyword="Stage PFE", location="Morocco", days=0)
    with httpx.Client(transport=httpx.MockTransport(upstream)) as transport:
        listing = normalize(fetch("alten", cfg, transport)[0], cfg, [])
        assert listing["location"] == "Rabat, Morocco"
        assert "Qualifications:" in listing["description"]
        assert "Qualifications:" not in listing["original_description"]


def test_query_api_dispatch_and_retry_after(client, monkeypatch):
    from types import SimpleNamespace

    clock = [time.time()]
    monkeypatch.setattr(
        "app.discovery.service.time", SimpleNamespace(time=lambda: clock[0])
    )
    calls = []

    async def fake(source, cfg):
        calls.append((source, cfg.keyword, cfg.location, clock[0]))
        if len(calls) == 1:
            return {
                "error": "HTTP 429: provider rate limit",
                "cooldown": 90,
                "rate_limited": True,
            }
        return {"rows": [ROW]}

    client.app.state.discovery.fetch = fake
    client.post(
        BASE + "/searches",
        json=dict(
            sources=["alten", "nuitee"],
            keywords=["stage", "backend"],
            locations=["Morocco", "Remote"],
            days=0,
        ),
    )
    # Advance a virtual provider clock only after a different board has been served.
    for _ in range(200):
        if len(calls) >= 2:
            break
        time.sleep(0.01)
    assert [c[0] for c in calls[:2]] == ["alten", "nuitee"]
    assert client.get(BASE + "/sources").json()["alten"]["available"] == clock[0] + 90
    # Interrupt this waiter and exercise the remaining combinations using a fresh
    # run with an advancing clock. Real waits are covered by the queue-resume test.
    key = client.get(BASE + "/searches").json()[0]["id"]
    assert client.post(f"{BASE}/searches/{key}/cancel", json={}).is_success

    def advance():
        clock[0] += 120
        return clock[0]

    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=advance))
    calls.clear()
    client.post(
        BASE + "/searches",
        json=dict(
            sources=["alten"],
            keywords=["stage", "backend"],
            locations=["Morocco", "Remote"],
            days=0,
        ),
    )
    run = finish(client)
    assert run["status"] == "completed" and len(run["reports"]) == 4
    assert [(k, loc) for _, k, loc, _ in calls] == [
        ("stage", "Morocco"),
        ("stage", "Morocco"),
        ("backend", "Morocco"),
        ("stage", "Remote"),
        ("backend", "Remote"),
    ]
    assert sum(r["distinct"] for r in run["reports"]) == 1


def test_discovery_resumes_unfinished_units_without_replaying_completed_queries(client):
    from datetime import UTC, datetime

    cfg = Config(sources=["arbeitnow"], keywords=["Stage PFE","backend"], locations=["Morocco"])
    completed = {"source":"arbeitnow","keyword":"Stage PFE","location":"Morocco","added":0}
    with Session(client.app.state.engine) as db, db.begin():
        row = Search(started=datetime.now(UTC), config=cfg.model_dump(), reports=[completed], status="paused")
        db.add(row)
        db.flush()
        key = row.id
    calls = []
    async def fetch(_, config):
        calls.append(config.keyword)
        return {"rows":[ROW]}
    client.app.state.discovery.fetch = fetch
    assert client.post(f"{BASE}/searches/{key}/resume",json={}).raise_for_status().json()["id"] == key
    result = finish(client)
    assert result["status"] == "completed" and len(result["reports"]) == 2
    assert calls == ["backend"]


def test_manual_linkedin_lead_completes_existing_canonical_listing(client):
    path = BASE + "/jobs/manual"
    initial = client.post(path,json={"url":"https://www.linkedin.com/jobs/view/example-12345/?trackingId=secret"}).raise_for_status().json()
    new = client.post(path,json={"url":"https://linkedin.com/jobs/view/12345", "title":"Backend internship",
        "company":"Synthetic Lab","location":"Casablanca, Morocco","description":"Python API work.",
        "published":datetime.now(UTC).date().isoformat()}).raise_for_status().json()
    assert initial["id"] == new["id"] and not new["created"]
    details = client.get(f"{BASE}/jobs/{initial['id']}").json()
    assert details["description"] == "Python API work." and details["source"] == "linkedin-manual"


def test_equivalent_smartrecruiters_keywords_share_one_request(client):
    queries = []

    async def mocked(source, config):
        queries.append((source, config.keyword, config.location))
        return {"rows": [ROW]}

    client.app.state.discovery.fetch = mocked
    client.post(BASE + "/searches", json={
        "sources": ["coface"], "keywords": ["Stage PFE", "Stage PFE informatique"],
        "locations": ["Morocco"], "days": 0,
    }).raise_for_status()
    run = finish(client)
    assert run["status"] == "completed" and len(run["reports"]) == 2
    assert queries == [("coface", "stage", "Morocco")]
    assert sum(report["added"] for report in run["reports"]) == 1


def test_theodo_uses_documented_casablanca_board_query():
    def upstream(request):
        assert request.url.host == "api.lever.co"
        assert request.url.path == "/v0/postings/theodo"
        assert request.url.params["location"] == "Casablanca"
        return httpx.Response(200, json=[{
            "id": "synthetic", "text": "Software Intern", "country": "MA",
            "categories": {"location": "Casablanca", "commitment": "Internship"},
            "hostedUrl": "https://jobs.lever.co/theodo/example", "description": "<p>Python</p>",
        }])

    cfg = Config(keyword="stage", location="Morocco", days=0, sources=["theodo"])
    with httpx.Client(transport=httpx.MockTransport(upstream)) as transport:
        fields = normalize(fetch("theodo", cfg, transport)[0], cfg, ["Python"])
    assert fields["company"] == "Theodo" and fields["skills"] == ["Python"]


def test_resume_provider_cursor_keeps_results_and_deduplicates(client):
    cfg = Config(sources=["scalian"], keywords=["stage"], locations=["Morocco"], days=0, limit=100)
    with Session(client.app.state.engine) as db, db.begin():
        from app.discovery.service import record_batch
        row = Search(started=datetime.now(UTC), config=cfg.model_dump(), reports=[], status="paused")
        db.add(row)
        db.flush()
        unit = cfg.model_copy(update={"location": "Morocco", "keyword": "stage"})
        record_batch(db, row, "scalian", unit, {"rows": [ROW], "next_offset": 20}, [], set())
        key = row.id

    calls = []

    async def next_page(source, config):
        calls.append((source, config._page_offset))
        return {"rows": [ROW, ROW | {"id": "page-two", "title": "Stage PFE backend page two",
                                     "job_url": "https://example.org/jobs/2"}]}

    client.app.state.discovery.fetch = next_page
    assert client.post(f"{BASE}/searches/{key}/resume", json={}).is_success
    run = finish(client)
    assert run["status"] == "completed" and calls == [("scalian", 20)]
    report, = run["reports"]
    assert report["pages"] == 2 and report["added"] == 2 and report["distinct"] == 2
    assert report["rejections"]["duplicate"] == 1 and "next_offset" not in report
    assert "job_ids" not in report


def test_public_provider_offsets_are_forwarded():
    from app.discovery.sources import fetch_page

    def upstream(request):
        if request.url.host == "api.smartrecruiters.com":
            assert request.url.params["offset"] == "20"
            assert request.url.params["limit"] == "20"
            return httpx.Response(200, json={"content": [], "totalFound": 20})
        assert request.url.host == "api.lever.co"
        assert request.url.params["skip"] == "20"
        return httpx.Response(200, json=[])

    with httpx.Client(transport=httpx.MockTransport(upstream)) as transport:
        for source in ("scalian", "theodo"):
            config = Config(limit=100, sources=[source], location="Morocco")
            config._page_offset = 20
            assert fetch_page(source, config, transport) == {"rows": []}


def test_paging_budget_reports_partial_results(client, monkeypatch):
    from types import SimpleNamespace

    clock = [datetime.now(UTC).timestamp()]
    calls = []

    def advance():
        clock[0] += 120
        return clock[0]

    async def fake(source, cfg):
        calls.append(cfg._page_offset)
        return {"rows": [ROW | {"location": "Paris, France"}], "next_offset": cfg._page_offset + 20}

    monkeypatch.setattr("app.discovery.service.time", SimpleNamespace(time=advance))
    client.app.state.discovery.fetch = fake
    client.post(BASE + "/searches", json={"sources": ["scalian"], "location": "Morocco", "limit": 100}).raise_for_status()
    run = finish(client)
    assert run["status"] == "partial"
    assert calls == list(range(0, 160, 20))
    report, = run["reports"]
    assert report["pages"] == 8 and report["filtered"] == 8
    assert report["limit_reason"] == "Provider page budget reached" and "next_offset" not in report


def test_overview_metrics_use_local_search_and_source_records(client):
    from app.agent.models import Control
    from app.discovery.service import record_batch

    cfg = Config(location="Morocco", days=0, sources=["scalian"])
    with Session(client.app.state.engine) as db, db.begin():
        report = Search(started=datetime.now(UTC), status="completed", config=cfg.model_dump(), reports=[])
        db.add(report)
        db.flush()
        record_batch(db, report, "scalian", cfg, {"rows": [ROW]}, [], set())
        policy = db.get_one(Control, 1)
        policy.policy = {**policy.policy, "timezone": "UTC"}
    values = client.get(BASE + "/stats").raise_for_status().json()
    assert values["today"] == 1
    assert values["activity"][-1] == {"date": datetime.now(UTC).date().isoformat(), "searches": 1, "added": 1}
    assert values["sources"] == [{"label": "Scalian · SmartRecruiters", "count": 1}]
    assert values["review"] == 1 and values["strong"] == 0
