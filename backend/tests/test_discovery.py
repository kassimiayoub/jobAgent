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
    config = cfg["defaults"] | {"sources": ["arbeitnow", "screeningpass"]}
    assert client.post(BASE + "/searches", json=config).status_code == 202
    r = finish(client)
    assert r["status"] == "partial" and r["reports"][0] == {
        "source": "arbeitnow",
        "seen": 3,
        "added": 1,
        "existing": 1,
        "filtered": 1,
    }
    job = client.get(
        BASE + "/jobs", params={"q": "backend", "location": "Casa"}
    ).json()["items"][0]
    assert job["skills"] == ["Python"] and job["priority"] > 0
    path = BASE + "/jobs/" + str(job["id"])
    assert client.get(path).json()["original_description"] == ROW["description"]
    assert client.post(path + "/state", json={"state": "shortlisted"}).is_success
    assert client.get(BASE + "/jobs?state=shortlisted").json()["total"] == 1
    assert client.get(BASE + "/jobs?page=2").json()["items"] == []
    assert client.post(BASE + "/searches", json=config).status_code == 202
    assert finish(client)["status"] == "failed"  # persisted cooldown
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
