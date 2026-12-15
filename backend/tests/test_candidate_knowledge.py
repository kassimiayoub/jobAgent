from test_applications import DOCS, job
from test_profile import authorize, client, directory, local, save, snapshot


def test_localized_drafts_are_separate_revision_bound_and_persistent(directory):
    route = "/api/profile/localization"
    with local(directory) as c:
        authorize(c, directory)
        save(c, "name", "Example Candidate").raise_for_status()
        save(c, "project", "Example project", fields={"responsibilities": "Wrote tests in Python."}).raise_for_status()
        fact = next(row for row in snapshot(c)["entries"] if row["section"] == "project")
        wording = {"fr": "J’ai écrit des tests en Python.", "en": "I wrote tests in Python."}
        batch = {"revision": snapshot(c)["revision"], "entries": [
            {"id": fact["id"], "language": language, "wording": text} for language, text in wording.items()
        ]}
        opts = {"language": "en", "kind": "cv"}
        baseline = c.post(DOCS + "/draft", json=opts).raise_for_status().json()
        c.post(route + "/drafts/batch", json=batch).raise_for_status()
        assert c.post(DOCS + "/draft", json=opts).json()["revision"] == baseline["revision"]
        assert c.post(route + "/drafts/batch", json=batch).status_code == 409
    with local(directory) as c:
        authorize(c, directory)
        item, = c.get(route + "/fr").json()["items"]
        assert item["draft"] == wording["fr"] and item["status"] == "pending"
        save(c, "project", fact["value"], fields={"responsibilities": "Wrote integration tests in Python."},
             entry_id=fact["id"]).raise_for_status()
        approval = {"entries": [{"id": fact["id"], "wording": wording["fr"]}]}
        assert c.post(route + "/fr", json=approval | {"revision": snapshot(c)["revision"]}).status_code == 409
        c.post(route + "/drafts/batch", json=batch | {"revision": snapshot(c)["revision"]}).raise_for_status()
        c.post(route + "/fr", json=approval | {"revision": snapshot(c)["revision"]}).raise_for_status()
        assert c.post(route + "/fr", json=approval | {"revision": snapshot(c)["revision"]}).status_code == 409
    with local(directory) as c:
        authorize(c, directory)
        item, = c.get(route + "/fr").json()["items"]
        assert item["status"] == "approved" and item["draft"] is None and item["approved"] == wording["fr"]
        assert c.get(route + "/en").json()["items"][0]["status"] == "pending"


def test_broad_role_uses_verified_foundations_and_legacy_education(client):
    for kind, value in (("name", "Example Candidate"), ("programming", "TypeScript"), ("skill", "typescript"),
                        ("skill", "API integration"), ("skill", "Git"), ("skill", "Nginx"),
                        ("education", "Software Development Studies | Example School | 2024–2027")):
        save(client, kind, value).raise_for_status()
    save(client, "project", "Group workspace", fields={"features": "Uses Gemini for document assistance.",
                                                        "technologies": "Gemini, Python"}).raise_for_status()
    key = job(client, "Applied AI Internship", "Responsibilities: Integrate AI agents and automate internal workflows. "
                                              "Qualifications: Good programming skills.")
    plan = client.post(DOCS + "/draft", json={"job_id": key, "language": "fr"}).raise_for_status().json()
    entries = {row["id"]: row["value"] for row in plan["entries"]}
    values = [entries[key] for key in plan["selected"]]
    assert "TypeScript" in values and "API integration" in values
    assert not set(values) & {"Nginx", "Gemini", "Python", "typescript"}
    profile = snapshot(client)
    assert any(skill["name"] == "TypeScript" and len(skill["ids"]) == 2
               for group in profile["skill_groups"] for skill in group["skills"])
    education, = profile["education_display"].values()
    assert education["institution"] == "Example School" and education["dates"] == "2024–2027"
