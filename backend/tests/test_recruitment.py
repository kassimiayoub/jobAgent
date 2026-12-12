from app.documents.knowledge import retrieve
from test_applications import job
from test_profile import client, directory, save


def test_guidance_and_preference_revision(client):
    docs = "/api/profile/documents"
    preference = docs + "/writing-preference"
    save(client, "name", "Synthetic Candidate")
    save(client, "skill", "PostgreSQL")
    role = job(client, "Backend internship", "Required: PostgreSQL.")
    options = {"job_id": role, "language": "fr", "kind": "letter"}
    first = client.post(docs + "/draft", json=options).raise_for_status().json()
    assert first["knowledge"]["role"] == "backend"
    assert "PostgreSQL" in first["knowledge"]["skills"]
    profile = client.get("/api/profile").json()
    assert client.get(preference).json() == {"revision": 0, "style": "standard"}
    assert client.post(preference,json={"revision":0,"style":"concise"}).raise_for_status().json()["revision"] == 1
    assert client.post(preference,json={"revision":0,"style":"standard"}).status_code == 409
    second = client.post(docs + "/draft", json=options).raise_for_status().json()
    assert second["revision"] != first["revision"]
    assert client.get("/api/profile").json() == profile
    client.post(preference,json={"revision":1,"style":"standard"}).raise_for_status()
    assert client.get(preference).json()["style"] == "standard"
    assert retrieve(None, "en")["role"] is None


def test_structured_education_does_not_leak_import_format(client):
    save(client, "name", "Synthetic Candidate")
    save(client, "education", "Software Development studies | Import data | Currently studying",
         fields={"institution": "Example School"})
    draft = client.post("/api/profile/documents/draft", json={"kind":"letter","language":"fr"}).raise_for_status().json()
    assert "Formation en développement logiciel à Example School." in draft["draft"]
    assert "|" not in draft["draft"] and "Currently studying" not in draft["draft"]


def test_role_fixtures_and_document_quality_checks(client):
    from app.documents.quality import layout_warnings, public_text
    cases = {
        "Backend internship": ("backend", "Python"),
        "Frontend internship": ("frontend", "React"),
        "Full-stack internship": ("full_stack", "TypeScript"),
        "Systems programming internship": ("systems", "C++"),
        "DevOps internship": ("devops", "Docker"),
        "AI automation internship": ("ai", "pandas"),
    }
    save(client, "name", "Synthetic Candidate")
    for skill in {skill for _, skill in cases.values()}:
        save(client,"skill",skill)
    for title, (role, skill) in cases.items():
        key = job(client,title,f"Required: {skill}.")
        for language in ("fr","en"):
            options = {"job_id":key,"language":language,"kind":"email"}
            draft = client.post("/api/profile/documents/draft",json=options).raise_for_status().json()
            assert draft["knowledge"]["role"] == role
            assert skill in draft["draft"] and public_text(draft["draft"])
    assert layout_warnings(["Main content", "Spoken languages"], "cv")
    assert not layout_warnings(["Single page"], "letter")
    rejected = client.post("/api/profile/documents",json=options|{"revision":draft["revision"],"entries":draft["selected"],
        "draft":"Private verification notes: unverified role."})
    assert rejected.status_code == 422


def test_saved_search_location_limits_preparation(client):
    from datetime import date
    from sqlalchemy.orm import Session
    from app.agent.models import Policy
    from app.agent.workflow import candidates
    from app.discovery.models import Job, SavedSearch

    keys = [job(client, "Backend internship"), job(client, "Frontend internship")]
    with Session(client.app.state.engine) as db, db.begin():
        for key, location in zip(keys, ("Casablanca, Morocco", "Lyon, France")):
            row = db.get(Job, key)
            row.location, row.published, row.priority = location, date.today(), 1
        search = SavedSearch(name="Morocco", config={"locations":["Morocco"]})
        db.add(search)
        db.flush()
        policy = Policy(presets=[search.id])
        assert list(db.scalars(candidates(db, policy).with_only_columns(Job.id))) == keys[:1]
        assert set(db.scalars(candidates(db, policy.model_copy(update={"cross_location_fallback":True})).with_only_columns(Job.id))) == set(keys)
