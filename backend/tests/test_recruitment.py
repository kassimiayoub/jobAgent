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
