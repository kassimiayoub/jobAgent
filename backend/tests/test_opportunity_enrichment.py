from sqlalchemy.orm import Session
import pytest

from app.discovery.rules import Config, normalize
from app.discovery.service import store_job
from test_jooble import RESULT, KEY, LINK
from test_discovery import BASE
from test_profile import client, directory, save


@pytest.fixture
def embedded(client):
    from app.discovery.jooble import parse_response

    source = RESULT | {"title": "Embedded Systems Verification Intern", "snippet": "<p>Join our team.</p>"}
    fields = normalize(parse_response({"totalCount":1, "jobs":[source]}, KEY, 1)["rows"][0],
                       Config(keyword="", location="Morocco"), [])
    with Session(client.app.state.engine) as db, db.begin():
        job, _ = store_job(db, "jooble", fields)
        return job.id, fields


def test_owner_enriches_existing_opportunity_without_losing_excerpt(client, embedded):
    key, fields = embedded
    save(client, "programming", "C").raise_for_status()
    save(client, "duration", "6 months").raise_for_status()
    path = BASE + f"/jobs/{key}"
    client.post(path + "/state", json={"state": "shortlisted"}).raise_for_status()
    excerpt = client.post(path + "/analyze", json={}).raise_for_status().json()
    assert all(excerpt[field] is None for field in ("role_score", "technical_score", "evidence_coverage", "score"))
    assert client.post(path + "/enrich", json={
        "employer_url":"https://synthetic.wd5.myworkdayjobs.com/en-US/synthetic/job/Embedded_R54321",
        "company": "Synthetic Systems", "location": "Oujda, Morocco", "duration_months": 6,
        "published":"2026-11-25", "description": (
            "Responsibilities\nReview Git repositories. Build C programs and test scripts.\n"
            "Required Skills\nC programming, Python, FPGA, RTL, and VHDL.\n"
            "Preferred Skills\nQuestaSim and Makefiles."
        ),
    }).status_code == 200

    enriched = client.get(path).json()
    assert enriched["analysis_state"] == "stale" and enriched["analysis"] is None
    assert enriched["previous_analysis"] == excerpt
    assert enriched["analysis_stale_reason"] == "Opportunity evidence changed"
    assert enriched["original_description"] == "<p>Join our team.</p>"
    assert enriched["source"] == "jooble" and enriched["jooble_url"] == LINK
    assert enriched["state"] == "shortlisted" and enriched["description_source"] == "owner"
    assert enriched["requisition"] == "R54321" and enriched["published"] == "2026-11-25"

    with Session(client.app.state.engine) as db, db.begin():
        store_job(db, "jooble", fields | {"description": "Provider refreshed its short excerpt."})
    assert client.get(BASE + "/jobs").json()["total"] == 1
    assert client.get(path).json()["description"] == enriched["description"]
    analysis = client.post(path + "/analyze", json={}).raise_for_status().json()
    assert analysis["matching"] == ["C"]
    assert set(analysis["required_gaps"]) == {"Python", "FPGA", "RTL", "VHDL"}
    assert set(analysis["preferred_gaps"]) == {"QuestaSim", "Makefiles"}
    assert analysis["conditions"]["Duration · 6 months"] == "supported"
    saved = client.get(path).json()
    assert saved["analysis_state"] == "current" and saved["previous_analysis"] == excerpt


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", " http://127.0.0.1/x ", "https://localhost./x",
    "https://192.168.1.1/x", "https://[::1]/x", "https://2130706433/x",
    "https://services.internal/x", "https://example.org:8080/x",
    "https://user:pass@example.org/x", "https://user@example.org/x",
])
def test_enrichment_public_links_only(client, embedded, url):
    key, _ = embedded
    path = BASE + f"/jobs/{key}"
    assert client.post(path + "/enrich", json={"employer_url":url}).status_code == 422
    assert client.get(path).json()["employer_url"] is None


def test_metadata_and_shortlist_keep_analysis_current_until_verified_evidence_changes(client, embedded):
    key, fields = embedded
    path = BASE + f"/jobs/{key}"
    client.post(path + "/analyze", json={}).raise_for_status()
    with Session(client.app.state.engine) as db, db.begin():
        store_job(db, "jooble", fields | {"jooble_origin":"example.org"})
    client.post(path + "/enrich", json={"employer_url":"https://example.org/careers/123"}).raise_for_status()
    client.post(path + "/state", json={"state":"shortlisted"}).raise_for_status()
    assert client.get(path).json()["analysis_state"] == "current"
    save(client, "name", "Synthetic Person").raise_for_status()
    assert client.get(path).json()["analysis_state"] == "current"
    save(client, "programming", "C").raise_for_status()
    detail = client.get(path).json()
    assert detail["analysis_stale_reason"] == "Verified candidate evidence changed" and detail["previous_analysis"]
    assert client.get(BASE + "/jobs").json()["items"][0]["analysis_state"] == "stale"
