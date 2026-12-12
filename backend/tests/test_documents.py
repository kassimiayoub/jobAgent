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
        ("letter", "en", "Subject: Application"),
        ("email", "fr", "Objet : Candidature"),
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


def test_bilingual_documents_from_verified_contributions(client, tmp_path):
    import re

    tail = "This final sentence remains visible in the rendered document."
    long_summary = ("I document verified design decisions and explain the tradeoffs behind implementation. " * 46) + tail
    for section, value, fields in [
        ("name", "Camille Exemple", {}),
        ("email", "camille@example.org", {}),
        ("summary", long_summary, {"wording_fr": "Je documente les décisions de conception.", "wording_en": long_summary}),
        ("education", "Computer Science", {"institution": "Institut Exemple", "dates": "2024–2027", "wording_fr": "Étude des systèmes distribués."}),
        ("experience", "Software development intern", {"employer": "Example Lab", "dates": "2025", "wording_fr": "J’ai développé une API de suivi.", "responsibilities": "Developed a web API using JavaScript."}),
        ("language", "C++", {}),
        ("language", "JavaScript", {}),
        ("skill", "javascript", {}),
        ("language", "R", {}),
        ("language", "French", {"level": "Fluent"}),
        ("project", "IRC example", {"responsibilities": "Wrote a networking service in C++."}),
        ("project", "Web platform", {"responsibilities": "Developed a web frontend using JavaScript.", "wording_fr": "J’ai développé une interface web."}),
        ("project", "Workflow portal", {"features": "Implemented a web dashboard for AI automation.", "wording_fr": "J’ai automatisé le suivi des documents.", "technologies": "React"}),
    ]:
        assert save(client, section, value, fields=fields).is_success
    profile = client.get("/api/profile").json()
    assert {row["value"] for row in profile["entries"] if row["section"] == "programming"} == {"C++", "JavaScript"}
    assert len(profile["language_review"]) == 1
    job = client.post("/api/profile/discovery/jobs/manual", json={
        "url": "https://example.org/quality", "title": "Stage Développeur Web",
        "company": "Example Employer", "location": "Toulouse, France",
        "description": "Vos missions : Développer des fonctionnalités web en JavaScript. Tester les changements. Votre profil : JavaScript requis. Vous aimez l’IA et l’automatisation.",
    }).json()["id"]

    def save_document(options, extra=None):
        prepared = client.post(BASE + "/draft", json=options).json()
        response = client.post(BASE, json=options | {"revision": prepared["revision"], "entries": prepared["selected"]} | (extra or {}))
        return prepared, response.raise_for_status().json()

    def extract(doc, query=""):
        pdf = client.get(f"{BASE}/{doc['id']}/file" + query).raise_for_status()
        assert pdf.headers["content-type"] == "application/pdf"
        path = tmp_path / f"quality-{doc['id']}.pdf"
        path.write_bytes(pdf.content)
        text = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], text=True)
        info = subprocess.check_output(["pdfinfo", str(path)], text=True)
        return path, text, info

    prepared, french = save_document({"job_id": job, "language": "fr"})
    rows = {row["id"]: row["value"] for row in prepared["entries"]}
    assert {"Workflow portal", "Web platform"} <= {rows[i] for i in prepared["selected"]}
    assert "IRC example" not in {rows[i] for i in prepared["selected"]}
    assert all(str(key) in prepared["reasons"] for key in prepared["selected"])
    path, text, info = extract(french)
    assert "A4" in info and re.search(r"Pages:\s+1\b", info)
    for item in ("Profil", "Langues parlées", "Français · Courant", "Étude des systèmes distribués.",
                 "Example Lab", "Institut Exemple", "Camille Exemple", "Langages de programmation"):
        assert item in " ".join(text.split())
    spoken = text.split("Langues parlées", 1)[1]
    assert "JavaScript" not in spoken and "C++" not in spoken
    assert text.split("Langages de programmation", 1)[1].count("JavaScript") == 1

    _, english = save_document({"language": "en"})
    _, english_text, english_info = extract(english)
    assert tail in " ".join(english_text.split()) and "Spoken Languages" in english_text
    assert re.search(r"Pages:\s+1\b", english_info)
    assert any("compacted" in issue for issue in english["quality_suggestions"])
    assert english_text.count("behind implementation") == 1

    # The PDF layer itself is lossless, even when asked to render intentionally repetitive prose.
    from app.documents.content import Options, cv_data
    from app.documents.render import render_pdf
    from app.profile.schema import Record
    from asyncio import run

    records = [Record.model_validate(row) for row in profile["entries"]]
    payload = cv_data(Options(), records)
    payload["cv"]["sections"]["Profile"] = [long_summary]
    stress = run(render_pdf(payload, tmp_path))
    stress_text = subprocess.check_output(["pdftotext", "-", "-"], input=stress).decode()
    assert tail in " ".join(stress_text.split())
    normalized = " ".join(re.sub(r"(?<=\w)[-\u00ad]\s*\n\s*(?=\w)", "", stress_text).split())
    assert normalized.count("behind implementation") == 46
    assert len([page for page in stress_text.split("\f") if page.strip()]) > 1

    letter_draft, letter = save_document({"job_id": job, "language": "fr", "kind": "letter"})
    letter_path, letter_text, letter_info = extract(letter, "?format=pdf")
    letter_content = " ".join(letter_text.split())
    assert "Example Employer" in letter_content and "développement de nouvelles fonctionnalités" in letter_content
    assert re.search(r"Pages:\s+1\b", letter_info)
    assert client.get(f"{BASE}/{letter['id']}/file").text == letter_draft["draft"]
    for candidate in (path, letter_path):
        target = tmp_path / candidate.stem
        subprocess.run(["pdftoppm", "-r", "100", "-f", "1", "-singlefile", str(candidate), str(target)], check=True)
        magic, width, height, maximum, pixels = target.with_suffix(".ppm").read_bytes().split(maxsplit=4)
        assert magic == b"P6" and maximum == b"255" and int(width) < int(height)
        rgb = iter(pixels)
        assert any(b > r + 30 and b > g + 15 for r, g, b in zip(rgb, rgb, rgb))

    email, _ = save_document({"job_id": job, "language": "en", "kind": "email"})
    assert "Subject: Application — Web Development Internship" in email["draft"]
    assert "Dear hiring team," in email["draft"] and "JavaScript" in email["draft"]
    assert len(email["draft"]) < len(letter_draft["draft"])
    (tmp_path / "synthetic-application-email.txt").write_text(email["draft"], encoding="utf-8")
