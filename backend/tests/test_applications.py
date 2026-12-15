from io import BytesIO
import json
from zipfile import ZipFile

from test_profile import authorize, client, directory, local, save

BASE = "/api/profile/applications"
DOCS = "/api/profile/documents"


def job(client, slug, description="Required: Python."):
    return client.post(
        "/api/profile/discovery/jobs/manual",
        json={
            "url": "https://example.org/" + slug.replace(" ", "-").lower(),
            "title": slug,
            "company": "Example",
            "description": description,
        },
    ).json()["id"]


def test_prepare_approve_and_track(directory):
    with local(directory) as c:
        assert c.get(BASE + "/stats").status_code == 401
        authorize(c, directory)
        save(c, "name", "Synthetic Candidate")
        save(c, "skill", "Python")
        save(c, "answer", "Can you work in Rabat?", fields={"answer": "Yes, from July"})
        role = job(
            c,
            "Backend internship",
            "Required: Python.\nCan you work in Rabat?\nWhen can you start?",
        )
        other = job(c, "Other internship")
        doc_options = {"job_id": role, "kind": "letter"}
        prepared = c.post(DOCS + "/draft", json=doc_options).json()
        letter = c.post(
            DOCS,
            json=doc_options
            | {"entries": prepared["selected"], "revision": prepared["revision"]},
        ).json()["id"]
        other_options = doc_options | {"job_id": other}
        prepared = c.post(DOCS + "/draft", json=other_options).json()
        incompatible = c.post(
            DOCS,
            json=other_options
            | {"entries": prepared["selected"], "revision": prepared["revision"]},
        ).json()["id"]
        created = c.post(BASE, json={"job_id": role}).json()
        assert c.post(BASE, json={"job_id": role}).json() == created
        url = f"{BASE}/{created['id']}"

        def detail():
            return c.get(url).json()

        def change(status, **extra):
            return c.post(
                url + "/status",
                json={"status": status, "revision": detail()["revision"]} | extra,
            )

        assert change("applied", confirmed=True).status_code == 409
        assert change("preparing").is_success
        row = detail()
        assert (
            row["letter_id"] == letter
            and row["contents"]["name"] == "Synthetic Candidate"
        )
        assert row["contents"]["answers"] == [
            {"question": "Can you work in Rabat?", "answer": "Yes, from July"},
            {"question": "When can you start?", "answer": ""},
        ]
        assert "Answer: When can you start?" in row["missing"]
        assert change("awaiting_approval").status_code == 422
        assert c.post(
            url + "/generate-cv", json={"revision": row["revision"]}
        ).is_success
        row = detail()
        row["contents"]["answers"][1]["answer"] = "July 1"
        body = {
            k: row[k]
            for k in ("revision", "contents", "cv_id", "letter_id", "email_id")
        }
        assert (
            c.post(url + "/edit", json=body | {"letter_id": incompatible}).status_code
            == 422
        )
        assert c.post(url + "/edit", json=body).is_success
        assert c.post(url + "/edit", json=body).status_code == 409
        assert change("awaiting_approval").is_success
        assert change("approved").status_code == 422
        assert change("approved", confirmed=True).status_code == 422
        assert change("approved", confirmed=True, acknowledge_quality=True).is_success
        assert change("approved", confirmed=True).status_code == 409
        approved = detail()
        next_draft = c.post(DOCS + "/draft", json={"job_id": role, "kind": "letter"}).json()
        newer = c.post(DOCS, json={
            "job_id": role, "kind": "letter", "revision": next_draft["revision"],
            "entries": next_draft["selected"], "draft": "Revised synthetic letter",
        }).raise_for_status().json()
        assert newer["id"] != approved["letter_id"]
        assert detail()["approval"] == approved["approval"]
        assert detail()["letter_id"] == approved["letter_id"]
        assert c.post(f"{DOCS}/{letter}/delete", json={}).status_code == 409
        assert (
            c.get(
                url + "/package", headers={"Origin": "https://untrusted.example"}
            ).status_code
            == 403
        )
        with ZipFile(BytesIO(c.get(url + "/package").content)) as archive:
            facts = json.loads(archive.read("private/application.json"))
            assert facts["approval"] == detail()["approval"]
            assert any(doc["id"] == letter for doc in facts["documents"])
            assert "July 1" in archive.read("private/screening-answers.txt").decode()
            assert {
                "recruiter/Synthetic-Candidate_CV_Example.pdf",
                "recruiter/Synthetic-Candidate_Motivation-Letter_Example.pdf",
                "private/application-email.txt",
                "private/screening-answers.txt",
                "private/application.json",
            } == set(archive.namelist())
            assert any(doc.get("pdf_sha256") for doc in facts["documents"])
        with ZipFile(BytesIO(c.get(url + "/package?scope=recruiter").content)) as recruiter:
            assert set(recruiter.namelist()) == {
                "Synthetic-Candidate_CV_Example.pdf", "Synthetic-Candidate_Motivation-Letter_Example.pdf",
            }
            assert all(recruiter.read(name).startswith(b"%PDF") for name in recruiter.namelist())
        pdf_path = next(
            path
            for path in (directory / "documents").iterdir()
            if not path.suffix and path.read_bytes().startswith(b"%PDF")
        )
        original = pdf_path.read_bytes()
        pdf_path.write_bytes(original + b"changed")
        assert change("applied", confirmed=True).status_code == 409
        pdf_path.write_bytes(original)
        assert change("applied").status_code == 422
        assert detail()["submitted"] is None
        assert change("preparing").is_success
        assert detail()["approval"] is None
        assert change("awaiting_approval").is_success
        assert change("approved", confirmed=True).status_code == 422
        assert change("approved", confirmed=True, acknowledge_quality=True).is_success
        assert change(
            "applied", confirmed=True, note="Submitted on the original site"
        ).is_success
        assert change("applied", confirmed=True).status_code == 409
        assert change("interview_scheduled").is_success
        assert c.get(BASE + "/stats").json() == dict(
            applied=1, responded=1, response_rate=100, awaiting=0, interviews=1
        )
        assert change("accepted").is_success
        assert change("archived").is_success
        assert (
            c.get(BASE + "?status=archived&q=backend").json()["items"][0]["id"]
            == created["id"]
        )
    with local(directory) as c:
        authorize(c, directory)
        persisted = c.get(url).json()
        assert persisted["status"] == "archived"
        assert persisted["approval"] and persisted["cv_id"] and persisted["submitted"]
        assert any(
            h["detail"] == "Submitted on the original site"
            for h in persisted["history"]
        )


def test_package_readiness_and_latest_suggestions(client):
    save(client, "name", "Camille Éxample")
    save(client, "skill", "Python")
    role = job(client, "Web intern", "Required: Python and Docker.")
    path = BASE + "/" + str(client.post(BASE, json={"job_id": role}).json()["id"])

    def detail():
        return client.get(path).raise_for_status().json()

    def advance(status, confirmed=False, acknowledge_quality=False):
        return client.post(path + "/status", json={
            "revision": detail()["revision"], "status": status, "confirmed": confirmed,
            "acknowledge_quality": acknowledge_quality,
        })

    advance("preparing").raise_for_status()
    assert not detail()["ready_for_review"]
    assert detail()["analysis_state"] == "missing"
    assert any("Docker" in item for item in detail()["requirements_to_review"])
    assert client.post(path + "/generate-cv", json={"revision": detail()["revision"]}).is_success
    assert not detail()["ready_for_review"]
    client.post(path + "/generate-letter", json={"revision": detail()["revision"]}).raise_for_status()
    existing = detail()["letter_id"]
    advance("awaiting_approval").raise_for_status()
    assert advance("approved", True).status_code == 422
    advance("approved", True, acknowledge_quality=True).raise_for_status()
    approval = detail()["approval"]
    assert client.post(path + "/generate-letter", json={"revision": detail()["revision"]}).status_code == 409
    with ZipFile(BytesIO(client.get(path + "/package").content)) as archive:
        assert "private/screening-answers.txt" not in archive.namelist()
    options = {"job_id": role, "kind": "letter"}
    draft = client.post(DOCS + "/draft", json=options).json()
    version = client.post(DOCS, json=options | {
        "revision": draft["revision"], "entries": draft["selected"],
        "draft": "A reviewed update to the motivation letter.",
    }).raise_for_status().json()["id"]
    selected = detail()
    assert selected["letter_id"] == existing and selected["approval"] == approval
    assert any(doc["id"] == version and doc["suggested"] for doc in selected["documents"])
    save(client, "skill", "Docker").raise_for_status()
    assert any(doc["id"] == existing and doc["freshness"] == "outdated" for doc in detail()["documents"])
    advance("preparing").raise_for_status()
    row = detail()
    edit = {key: row[key] for key in ("revision", "contents", "cv_id", "email_id")}
    client.post(path + "/edit", json=edit | {"letter_id": version}).raise_for_status()
    assert detail()["approval"] is None
    assert client.post(f"{DOCS}/{existing}/delete", json={}).status_code == 409
    assert any(event["action"] == "Status updated" and event["status"] == "approved" for event in detail()["history"])
    assert advance("applied", True).status_code == 409


def test_record_external_submission_without_generated_package(client):
    role = job(client, "Backend internship")
    key = client.post(BASE, json={"job_id": role}).raise_for_status().json()["id"]
    path = f"{BASE}/{key}"
    row = client.get(path).raise_for_status().json()
    revision = row["revision"]
    assert client.post(path + "/external-submission", json={"revision": revision, "confirmed": False}).status_code == 422
    assert client.post(path + "/external-submission", json={"revision": revision, "confirmed": True}).raise_for_status().json()["status"] == "applied"
    updated = client.get(path).raise_for_status().json()
    assert updated["approval"] is None and updated["cv_id"] is None
    assert updated["history"][0]["action"] == "Owner recorded an external submission"
    assert client.post(path + "/external-submission", json={"revision": revision, "confirmed": True}).status_code == 409
