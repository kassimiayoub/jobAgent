from test_profile import client, directory, save
from app.matching.provider import Selection
from pydantic import ValidationError
import pytest

BASE = "/api/profile/discovery"


def test_matching_lifecycle(client):
    class Fake:
        model = "synthetic"
        calls = 0

        async def available(self):
            return True

        async def select(self, requirements, evidence):
            self.calls += 1
            assert "Python" in evidence
            assert "private@example.org" not in str(evidence)
            if self.calls == 1:
                return ["unsupported requirement"]
            return requirements[:1]

    provider = Fake()
    client.app.state.provider = provider
    save(client, "email", "private@example.org")
    save(client, "skill", "Python")
    save(client, "project", "Example API", fields={"technologies": "Python"})
    key = client.post(
        BASE + "/jobs/manual",
        json={
            "url": "https://example.org/test",
            "title": "Backend intern",
            "description": "Required: Python and Docker. Preferred: SQL. English. 6 months.",
        },
    ).json()["id"]
    path = f"{BASE}/jobs/{key}"

    def analyze(extra=""):
        r = client.post(path + "/analyze" + extra, json={})
        assert r.is_success
        return r.json()

    a = analyze()
    assert a["matching"] == ["Python"] and set(a["missing"]) == {"Docker", "SQL"}
    assert a["required_skills"] == ["Python", "Docker"]
    assert a["preferred_skills"] == ["SQL"] and a["preferred_gaps"] == ["SQL"]
    assert a["required_gaps"] == ["Docker"]
    assert all("SQL" not in concern for concern in a["concerns"])
    assert (
        a["projects"] == ["Example API"]
        and 0 < a["score"] < 100
        and provider.calls == 0
    )
    client.post(path + "/state", json={"state": "shortlisted"})
    assert analyze()["status"] == "Fallback"
    assert analyze()["status"] == "Fallback" and provider.calls == 1
    assert analyze("?retry=true")["status"] == "AI assisted"
    assert analyze()["highlights"] and provider.calls == 2
    assert (
        client.get(BASE + "/jobs?sort=match_score").json()["items"][0]["match_score"]
        == a["score"]
    )
    assert client.get(BASE + "/agent").json()["connection"] == "Connected"
    save(client, "skill", "Docker")
    assert client.get(path).json()["analysis"] is None
    assert analyze()["score"] > a["score"]


def test_strict_model_selection():
    with pytest.raises(ValidationError):
        Selection.model_validate({"requirements": ["1"], "command": "send"})


def test_ollama_contract_and_invalid_response(monkeypatch):
    import asyncio
    import json
    import httpx
    from app.matching.provider import Ollama

    calls = []

    def respond(req):
        payload = json.loads(req.content)
        calls.append(payload)
        return httpx.Response(
            200, json={"message": {"content": '{"requirements":[99]}'}}
        )

    transport = httpx.MockTransport(respond)
    client_class = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client_class(transport=transport, **kwargs),
    )
    with pytest.raises(ValueError):
        asyncio.run(Ollama().select(["Required · Python"], ["Python"]))
    assert len(calls) == 2
    assert calls[0]["keep_alive"] == 0 and calls[0]["think"] is False
    assert calls[0]["options"]["num_ctx"] == 2048


def test_contextual_french_requirements_and_contributions(client):
    for skill in ("C", "Vue.js", "AWS", "JavaScript", "HTML", "CSS"):
        assert save(client, "skill", skill).is_success
    for section, value, fields in [
        ("education", "Bachelor in computing", {"institution": "University of Example"}),
        ("project", "IRC service", {"details": "Built a C socket server."}),
        ("project", "Workflow portal", {"features": "Implemented AI and automation in the web dashboard", "technologies": "React"}),
        ("project", "Web platform", {"responsibilities": "Developed the backend API and web frontend in JavaScript", "technologies": "HTML, CSS"}),
        ("destination", "Casablanca; France / télétravail", {}),
        ("duration", "4–6 months", {}),
    ]:
        assert save(client, section, value, fields=fields).is_success
    text = (
        "Présentation de l'équipe Nous sommes partenaire de AWS. "
        "Vos missions Développer des fonctionnalités web en JavaScript, HTML et CSS. "
        "Vos atouts pour nous rejoindre Vous aimez expérimenter avec l’IA et l’automatisation. "
        "Vous êtes étudiant en école d’ingénieur, de commerce ou à l’université, ou en reconversion professionnelle. "
        "Vous cherchez un stage de 6 mois à partir de 2027. "
        "Vous avez idéalement des bases en JavaScript, HTML, CSS ou dans un autre langage. "
        "Vous bénéficierez d’une formation complète à ServiceNow et d’une expérience pratique. "
        "Pourquoi nous rejoindre ? C’est une équipe qui partage son point de vue sur AWS."
    )
    key = client.post(BASE + "/jobs/manual", json={
        "url": "https://example.test/web", "title": "Stage – Développeur Web (ServiceNow)",
        "description": text, "location": "Toulouse, France",
    }).json()["id"]
    result = client.post(f"{BASE}/jobs/{key}/analyze", json={}).json()
    assert set(result["matching"]) == {"JavaScript", "HTML", "CSS"}
    assert "Optional · ServiceNow" in result["requirements"]
    assert not any(label.endswith((" · C", " · Vue", " · AWS")) for label in result["requirements"])
    assert set(result["projects"][:2]) == {"Web platform", "Workflow portal"}
    assert "IRC service" not in result["projects"]
    assert {"Role interest · Web development", "Role interest · AI", "Role interest · Automation",
            "Start · 2027", "Duration · 6 months"} <= set(result["requirements"])
    assert any("university" in item for item in result["evidence"])
    assert not result["concerns"]
    assert "Verify start · 2027" in result["unknown"]
    assert all(excerpt in text for label, excerpt in result["supporting"].items() if not label.startswith("Location"))


def test_short_skill_terms_and_preferred_context():
    from app.matching.rules import technologies

    assert not technologies("C’est notre point de vue. Go home. Think of R&D.")
    requirements = technologies("Required: programming in C, R and Go. Preferred: Vue.js.")
    assert {key: item[1] for key, item in requirements.items()} == {
        "c": "Required", "r": "Required", "go": "Required", "vue": "Preferred"
    }


def test_relevance_dates_and_normalized_preferences(client, monkeypatch):
    from datetime import date
    from sqlalchemy.orm import Session
    from app.discovery.models import Job

    monkeypatch.setenv("JOBAGENT_DISCOVERY_DAYS", "30")
    save(client, "destination", "Maroc; France / télétravail, Morocco")
    defaults = client.get(BASE + "/config").json()["defaults"]
    assert defaults["days"] == 30 and defaults["locations"] == ["Morocco", "France", "Remote"]
    for index, title in enumerate(("Stage comptabilité", "Stage développeur web", "Stage développeur backend", "Stage")):
        client.post(BASE + "/jobs/manual", json={
            "url": f"https://example.test/{index}",
            "title": title,
            "description": "Our company sells accounting software. Audit balance sheets.",
        }).raise_for_status()
    with Session(client.app.state.engine) as db, db.begin():
        db.get(Job, 2).published = date.today()
        db.get(Job, 3).published = date(2020, 1, 1)
    stats = client.get(BASE + "/stats").json()
    assert {key: stats[key] for key in ("total", "relevant", "stale", "irrelevant", "unanalyzed")} == {
        "total": 4, "relevant": 1, "stale": 1, "irrelevant": 1, "unanalyzed": 4,
    }
    rows = client.get(BASE + "/jobs?relevance=relevant").json()["items"]
    assert {r["freshness"] for r in rows} == {"recent", "stale"}
    assert client.get(BASE + "/jobs?relevance=irrelevant").json()["items"][0]["id"] == 1


def test_date_and_location_comparisons():
    from app.discovery.rules import destination_list, location_matches
    from app.matching.rules import timing

    assert timing("15 fevrier 2027") == (2027, 2, 15)
    assert timing("05/07/2027") == (2027, 7, 5)
    assert timing("2027-07-05") == (2027, 7, 5)
    assert destination_list(["Casablanca, Morocco; France / télétravail"]) == ["Casablanca", "France", "Remote"]
    assert location_matches("Morocco", "Casablanca")
    assert not location_matches("Casablanca", "Rabat, Morocco")
    assert not location_matches("Remote", "Paris (hybrid)")
    assert location_matches("Remote", "France", remote=True)


def test_alternative_and_start_range_do_not_inflate_suitability():
    from types import SimpleNamespace
    from app.matching.rules import evaluate
    job = SimpleNamespace(title="Stage consultant", location="Lyon, France", description=(
        "Vos atouts pour nous rejoindre : Stage de 6 mois démarrant entre janvier et mars 2027. "
        "Vous avez idéalement de bonnes bases en JavaScript, HTML, CSS ou dans un autre langage de programmation. "
        "L'entretien évaluera votre niveau d'anglais."
    ))
    result = evaluate(job, [SimpleNamespace(section="skill",value="JavaScript",fields={})])
    assert result["technical_score"] == 100
    assert result["score"] is None and result["basis"].startswith("Technical 2/2")
    assert "Start · 2027-01 to 2027-03" in result["requirements"]
    assert "Language · English assessment" in result["unresolved_requirements"]


def test_technical_environment_is_separate_from_standalone_required_skills():
    from types import SimpleNamespace

    from app.matching.rules import evaluate

    posting = SimpleNamespace(title="Embedded software internship", location="Casablanca, Morocco", description=(
        "Key Responsibilities\nDesign an interface.\n"
        "Technical Environment\nGit\nPython (plus)\nConan (knowledge appreciated)\n"
        "Candidate Profile\nFinal-year Engineering or Master’s student. Familiarity with CMake.\n"
        "Required Skills\nGood knowledge of C++17 and Embedded Linux.\n"
        "Soft Skills\nStrong communication.\n"
    ))
    result = evaluate(posting, [])
    assert result["responsibilities"] == ["Design an interface."]
    assert result["required_skills"] == ["C++", "Embedded Linux"]
    assert result["preferred_skills"] == ["Python", "CMake"]
    assert "Optional · Git" in result["requirements"]
    assert "Education · engineering school / master" in result["requirements"]


def test_semantic_role_evidence_keeps_team_and_transfer_scope(client, monkeypatch):
    monkeypatch.setenv("JOBAGENT_MATCH_PROVIDER", "rules")
    save(client, "programming", "C++").raise_for_status()
    save(client, "skill", "Linux").raise_for_status()
    save(client, "project", "Synthetic Docs", fields={
        "features": "The collaborative project integrates the Gemini API for AI-assisted documents.",
        "responsibilities": "Worked on setup. Individual ownership has not been confirmed.",
    }).raise_for_status()
    save(client, "project", "Synthetic IRC", fields={
        "responsibilities": "Implemented IRC commands in C++.",
    }).raise_for_status()

    def assess(slug, title, description):
        job = client.post(BASE + "/jobs/manual", json={
            "url": f"https://example.test/{slug}", "title": title, "description": description,
            "location": "Casablanca, Morocco",
        }).raise_for_status().json()["id"]
        path = f"{BASE}/jobs/{job}"
        result = client.post(path + "/analyze", json={}).raise_for_status().json()
        assert client.get(path).json()["analysis_state"] == "current"
        assert client.get(path).json()["analysis"] == result
        return result

    ai = assess("ai", "AI Engineer Internship",
                "Responsibilities: Develop AI agents and LLM applications. Automate workflows. Qualifications: Final-year engineering student.")
    assert 0 < ai["score"] < 100 and ai["technical_score"] is None
    assert any(row["candidate"] == "Synthetic Docs" and row["scope"] == "team_context"
               for row in ai["role_evidence"] if row["topic"] == "AI application development")
    assert not ai["matching"] and ai["unresolved_requirements"]
    embedded = assess("embedded", "Embedded Software Internship",
                      "Responsibilities: Develop embedded software. Required: C++ or Java and Embedded Linux.")
    assert embedded["matching"] == ["C++"]
    assert embedded["required_gaps"] == ["Embedded Linux"]
    assert embedded["transferable"] and "Synthetic IRC" in embedded["projects"]
    generic = assess("generic", "Stage PFE", "Qualifications: Final-year engineering student. Duration: 6 months.")
    assert generic["score"] is None and generic["technical_score"] is None
    assert "Review software relevance" in generic["recommendation"]


def test_list_and_detail_mark_old_analysis_stale_together(client):
    from sqlalchemy.orm import Session
    from app.discovery.models import Job

    saved = client.post(BASE + "/jobs/manual", json={
        "url": "https://example.test/legacy", "title": "Backend internship", "description": "Required: Python.",
    }).raise_for_status().json()["id"]
    with Session(client.app.state.engine) as db, db.begin():
        job = db.get(Job, saved)
        job.match_score, job.analysis = 67, {"version": "matching-v5", "score": 67}
    listed = client.get(BASE + "/jobs").json()["items"][0]
    detail = client.get(f"{BASE}/jobs/{saved}").json()
    assert listed["analysis_state"] == detail["analysis_state"] == "stale"
    assert listed["match_score"] is detail["match_score"] is detail["analysis"] is None


def test_repeated_programming_evidence_and_project_scope():
    from types import SimpleNamespace
    from app.matching.rules import evaluate

    posting = SimpleNamespace(title="Software engineering internship", location="", priority=1, description=(
        "Responsibilities\nDevelop software and integrate generative AI.\n"
        "Required Skills\nJavaScript and Gemini API."
    ))
    records = [
        SimpleNamespace(id=1, section="programming", value="JavaScript", fields={}),
        SimpleNamespace(id=2, section="project", value="Synthetic Docs",
                        fields={"features": "Gemini-assisted summarization, rewriting and translation."}),
    ]
    duplicate = SimpleNamespace(id=3, section="skill", value="JS", fields={})
    result = evaluate(posting, records)
    assert evaluate(posting, [*records, duplicate]) == result
    assert result["matching"] == ["JavaScript"] and result["required_gaps"] == ["Gemini API"]
    assert "Synthetic Docs" in result["projects"]
    ai, = [row for row in result["role_evidence"] if row["topic"] == "AI application development"]
    assert ai["scope"] == "team_context" and ai["fact_id"] == 2
