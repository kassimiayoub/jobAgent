import subprocess
from pathlib import Path
from test_profile import authorize, client, directory, local, save

BASE = "/api/profile/documents"


def test_real_pdf_versions_and_access(directory, tmp_path):
    with local(directory) as c:
        assert c.get(BASE).status_code == 401
        authorize(c, directory)
        for section, value, fields in [
            ("name", "Camille Exemple", {}),
            ("email", "camille@example.org", {}),
            ("education", "Informatique", {"institution": "Université Exemple"}),
            ("skill", "Python", {}),
            ("repository", "Imported tools", {"languages": "Rust"}),
            ("project", "Other project", {"technologies": "COBOL"}),
            (
                "project",
                'Example API #read("input.json")',
                {"technologies": "Python", "features": "Structured requests"},
            ),
        ]:
            assert save(c, section, value, fields=fields).is_success
        job = c.post(
            "/api/profile/discovery/jobs/manual",
            json={
                "url": "https://example.org/cv",
                "title": "Backend intern",
                "company": "Synthetic Company",
                "description": "Required: Python.",
            },
        ).json()["id"]
        options = {
            "job_id": job,
            "language": "fr",
            "template": "engineeringresumes-compact",
        }
        d = c.post(BASE + "/draft", json=options).json()
        selected = [r for r in d["entries"] if r["id"] in d["selected"]]
        assert not any(r["value"] == "Other project" for r in selected)
        data = options | {"revision": d["revision"], "entries": d["selected"]}
        assert c.post(BASE, json=data | {"entries": [99999]}).status_code == 422
        first = c.post(BASE, json=data)
        assert first.status_code == 201, first.text
        second = c.post(BASE, json=data)
        assert second.json()["version"] == 2
        key = first.json()["id"]
        url = f"{BASE}/{key}/file"
        pdf = c.get(url)
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.headers["content-disposition"].startswith("inline")
        assert (
            c.get(url + "?download=true")
            .headers["content-disposition"]
            .startswith("attachment")
        )
        path = tmp_path / "test.pdf"
        path.write_bytes(pdf.content)
        extracted = subprocess.check_output(
            ["pdftotext", "-layout", str(path), "-"], text=True
        )
        for fact in (
            "Camille Exemple",
            "Université Exemple",
            "Formation",
            '#read("input.json")',
            "Compétences techniques",
            "Python",
        ):
            assert fact in extracted
        assert all(
            excluded not in extracted
            for excluded in ("COBOL", "Rust", "JOBAGENTLITERAL")
        )
        info = subprocess.check_output(["pdfinfo", str(path)], text=True)
        assert (
            next(
                line for line in info.splitlines() if line.startswith("Pages:")
            ).split()[-1]
            == "1"
        )
        assert (
            c.get(url, headers={"Origin": "https://another.example"}).status_code == 403
        )
        assert save(c, "skill", "Docker").is_success
        assert c.post(BASE, json=data).status_code == 409
    with local(directory) as c:
        authorize(c, directory)
        assert [r["version"] for r in c.get(BASE).json()] == [2, 1]
        assert c.post(f"{BASE}/{key}/delete", json={}).status_code == 204
        assert c.get(f"{BASE}/{key}/file").status_code == 404
        assert len(list((Path(directory) / "documents").iterdir())) == 1


def test_english_master_and_personalized_drafts(client):
    save(client, "name", "Alex Example")
    save(client, "skill", "TypeScript")
    save(client, "project", "Synthetic UI", fields={"technologies": "TypeScript"})
    base = client.post(BASE + "/draft", json={}).json()
    cv = client.post(
        BASE, json={"revision": base["revision"], "entries": base["selected"]}
    )
    assert cv.is_success and cv.json()["job_id"] is None
    for kind, language, expected in [
        ("email", "en", "Subject: Application"),
        ("letter", "fr", "Objet : Candidature"),
    ]:
        options = {"kind": kind, "language": language}
        prepared = client.post(BASE + "/draft", json=options).json()
        assert expected in prepared["draft"] and "TypeScript" in prepared["draft"]
        edited = prepared["draft"] + "\nOwner edit"
        row = client.post(
            BASE,
            json=options
            | {
                "revision": prepared["revision"],
                "entries": prepared["selected"],
                "draft": edited,
            },
        ).json()
        response = client.get(f"{BASE}/{row['id']}/file")
        assert response.text == edited and response.headers["content-type"].startswith(
            "text/plain"
        )
