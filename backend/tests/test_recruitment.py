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
    assert "Ma formation en développement logiciel à Example School constitue la base de ma candidature." in draft["draft"]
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


def test_planned_evidence_and_quality_status_through_documents_api(client):
    base = "/api/profile/documents"
    save(client, "name", "Synthetic Candidate").raise_for_status()
    save(client, "email", "candidate@example.org").raise_for_status()
    save(client, "project", "Beacon", fields={
        "responsibilities": "Built Docker images and documented deployment steps.",
        "technologies": "Docker, Nginx",
        "wording_fr": "J’ai préparé des images Docker et documenté les étapes de déploiement.",
        "wording_en": "Built Docker images and documented deployment steps.",
    }).raise_for_status()
    save(client, "skill", "Python").raise_for_status()
    key = job(client, "DevOps internship",
              "Responsibilities: Deploy services using Docker. Document deployment steps. Required: Docker.")

    def prepare_and_save(kind, **extra):
        options = {"job_id": key, "language": "fr", "kind": kind} | extra
        plan = client.post(base + "/draft", json=options).raise_for_status().json()
        data = options | {"entries": plan["selected"], "revision": plan["revision"]}
        return plan, data, client.post(base, json=data).raise_for_status().json()

    plan, _, cv = prepare_and_save("cv")
    project = next(row["id"] for row in plan["entries"] if row["value"] == "Beacon")
    assert cv["evidence_references"]["connections"][0]["profile_id"] == project
    raw_pdf = client.get(f"{base}/{cv['id']}/file").raise_for_status().content
    from subprocess import check_output
    text = check_output(["pdftotext", "-", "-"], input=raw_pdf).decode()
    assert all(item in text for item in ("Stage · DevOps", "Docker", "Beacon"))
    assert "Nginx" not in text and "Python" not in text
    assert "Technologies utilisées en projet" in text

    letter, _, result = prepare_and_save("letter")
    assert not result["quality_issues"]
    assert result["evidence_references"]["duties"][0]["excerpt"].startswith("Deploy services")
    assert "j’ai préparé des images Docker" in letter["draft"]
    email, data, _ = prepare_and_save("email", attachments=["cv"])
    assert "mon CV en pièce jointe" in email["draft"]
    assert "ma lettre de motivation" not in email["draft"]
    changed = email["draft"].replace("Je reste à votre disposition pour un entretien.",
                                     "I built a cloud platform for hundreds of users.")
    edited = client.post(base, json=data | {"draft": changed}).raise_for_status().json()
    assert not edited["evidence_references"]
    assert any("owner edits" in issue for issue in edited["quality_issues"])
    assert any("mixed-language" in issue for issue in edited["quality_issues"])
    assert client.post(base, json=data | {"draft": changed + "\nwording_en: private"}).status_code == 422


def test_distinct_cv_summary_facts_are_held_for_review(client):
    from subprocess import check_output
    base = "/api/profile/documents"
    summary = " ".join(
        f"I explained the engineering context and documented the reasoning behind example {index}."
        for index in range(8)
    ) + " The final verified fact concerns a separate implementation."
    save(client, "name", "Synthetic Candidate").raise_for_status()
    save(client, "email", "candidate@example.org").raise_for_status()
    save(client, "education", "Computer Science").raise_for_status()
    save(client, "summary", summary, fields={"wording_en": summary}).raise_for_status()
    contribution = "Wrote integration tests for a REST API."
    for project in ("Atlas project", "Beacon project"):
        save(client, "project", project, fields={"wording_en": contribution}).raise_for_status()
    plan = client.post(base + "/draft", json={}).raise_for_status().json()
    cv = client.post(base, json={"entries": plan["selected"], "revision": plan["revision"]}).raise_for_status().json()
    assert any("profile is too long" in issue for issue in cv["quality_issues"])
    pdf = client.get(f"{base}/{cv['id']}/file").raise_for_status().content
    text = " ".join(check_output(["pdftotext", "-", "-"], input=pdf).decode().split())
    assert text.count("engineering context") == 8
    assert "The final verified fact concerns a separate implementation." in text
    assert "Atlas project" in text and "Beacon project" in text
    assert text.count(contribution) == 2
    assert "Remove repeated sentences or bullets." in cv["quality_issues"]
