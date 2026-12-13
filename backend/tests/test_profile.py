import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.main import create_app
from app.profile import api


def synthetic_pdf(lines):
    stream = b"BT /F1 12 Tf 30 700 Td " + b" 0 -18 Td ".join(
        b"(" + line.encode("ascii") + b") Tj" for line in lines) + b" ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    start = len(data)
    data.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(b"%010d 00000 n \n" % offset)
    data.extend(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start)
    return bytes(data)


@pytest.fixture
def directory(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBAGENT_DATA_DIR", str(tmp_path))
    command.upgrade(Config("alembic.ini"), "head")
    return tmp_path


def local(directory):
    return TestClient(create_app(directory), base_url="http://localhost")


def authorize(client, directory):
    client.headers.update({"X-JobAgent-Key": (directory / "profile.key").read_text().strip()})


@pytest.fixture
def client(directory):
    with local(directory) as client:
        authorize(client, directory)
        yield client


def snapshot(client):
    response = client.get("/api/profile")
    assert response.status_code == 200
    return response.json()


def save(client, section, value, **kwargs):
    revision = kwargs.pop("revision", snapshot(client)["revision"])
    fields = kwargs.pop("fields", {})
    return client.post("/api/profile/entries", json={
        "revision":revision, "fact":{"section":section, "value":value,"fields":fields}, **kwargs})


def test_crud_restart_and_conflict(directory):
    with local(directory) as c:
        authorize(c, directory)
        assert save(c, "name", "Test Person").status_code == 204
        key = snapshot(c)["entries"][0]["id"]
        assert save(c, "name", "Replace silently").status_code == 409
        assert save(c, "name", "Edited Person", entry_id=key).status_code == 204
        assert save(c, "name", "Stale", entry_id=key, revision=0).status_code == 409
        assert save(c, "answer", "When can you start?").status_code == 422
        assert save(c, "answer", "When can you start?", fields={"answer":"September"}).status_code == 204
    with local(directory) as c:
        authorize(c, directory)
        profile = snapshot(c)
        assert profile["entries"][0]["value"] == "Edited Person"
        assert "Full name" not in profile["missing"] and profile["completeness"] > 0
        assert c.delete(f"/api/profile/entries/{key}?revision={profile['revision']}").status_code == 204
        assert c.delete("/api/profile",params={"revision":snapshot(c)["revision"]}).status_code == 204
        assert not snapshot(c)["entries"]


def test_pdf_review(client):
    pdf = synthetic_pdf(["Name: Example Person", "Skills", "Python", "SQL"])
    result = client.post("/api/profile/imports/pdf", content=pdf, headers={"content-type":"application/pdf"})
    assert result.status_code == 201 and result.json()["proposals"] == 3
    profile = snapshot(client)
    assert profile["entries"] == [] and profile["completeness"] == 0
    name, skill, other = profile["proposals"]
    assert name["section"] == "name" and skill["section"] == "skill"
    assert save(client, "name", "Corrected Person",proposal_id=name["id"]).status_code == 204
    assert save(client, "name", "Replay",proposal_id=name["id"]).status_code == 404
    assert client.delete(f"/api/profile/proposals/{other['id']}",params={"revision":snapshot(client)["revision"]}).status_code == 204
    doc = profile["pdfs"][0]["id"]
    assert client.get(f"/api/profile/pdfs/{doc}").content == pdf
    assert client.delete("/api/profile",params={"revision":snapshot(client)["revision"]}).status_code == 204
    state = snapshot(client)
    assert not (state["entries"] or state["proposals"] or state["pdfs"])


@pytest.mark.parametrize("content,mime,code", [
    (b"This is plain text","application/pdf",422),
    (b"%PDF-1.4\nbroken\n%%EOF","application/pdf",422),
    (synthetic_pdf([]),"application/pdf",422),
    (b"abc","text/html",415),
    (bytes(5*1024*1024+1),"application/pdf",413),
], ids=["signature","invalid-pdf","image-only","mime","size"])
def test_invalid_pdf(client, content, mime, code):
    assert client.post("/api/profile/imports/pdf",content=content,headers={"content-type":mime}).status_code == code
    assert not snapshot(client)["pdfs"]


def test_local_access_boundary(directory):
    with local(directory) as c:
        assert c.get("/api/profile").status_code == 401
        authorize(c,directory)
        assert c.post("/api/profile/unlock").status_code == 204
        del c.headers["x-jobagent-key"]
        assert c.get("/api/profile").status_code == 401
        c.headers["x-jobagent-client"] = "dashboard"
        assert c.get("/api/profile").headers["cache-control"] == "no-store"
        assert c.get("/api/profile",headers={"Origin":"https://untrusted.test"}).status_code == 403
        assert c.delete("/api/profile?revision=0",headers={"Sec-Fetch-Site":"cross-site"}).status_code == 403
        assert c.post("/api/profile/lock").status_code == 204
        assert c.get("/api/profile").status_code == 401


def github_fixture(request):
    assert request.url.host == "api.github.com"
    paths = {
        "/users/example":{"name":"Example","bio":"Synthetic bio"},
        "/users/example/repos":[{"full_name":"example/demo","topics":["testing"]}],
        "/repos/example/demo":{"full_name":"example/demo","description":"A demo"},
        "/repos/example/demo/languages":{"Python":2000},
    }
    if request.url.path.endswith("/readme"):
        return httpx.Response(200,text="FastAPI demo. <script>untrusted text</script>")
    return httpx.Response(200,json=paths[request.url.path])


@pytest.mark.parametrize("target", ["example","https://github.com/example/demo"])
def test_github_mock(client,monkeypatch,target):
    factory = httpx.AsyncClient
    monkeypatch.setattr(api.httpx,"AsyncClient",lambda **kw: factory(transport=httpx.MockTransport(github_fixture),**kw))
    assert client.post("/api/profile/imports/github",json={"target":target}).status_code == 201
    state = snapshot(client)
    assert not state["entries"]
    repo = state["proposals"][-1]
    assert repo["section"] == "repository"
    assert repo["fields"]["languages"] == "Python"
    assert "FastAPI" in repo["fields"]["technologies"] and "untrusted" in repo["fields"]["readme"]
    assert save(client, "repository", repo["value"], fields=repo["fields"], proposal_id=repo["id"]).status_code == 204
    assert [entry["section"] for entry in snapshot(client)["entries"]] == ["repository"]


@pytest.mark.parametrize("target", ["https://localhost/internal","example/..","example/repo?token=x"])
def test_github_target_validation(client,target):
    assert client.post("/api/profile/imports/github",json={"target":target}).status_code == 422


@pytest.mark.parametrize("status, expected", [(302,502),(403,429),(404,404),(500,502)])
def test_upstream_errors_do_not_stage_partial_imports(client, monkeypatch, status, expected):
    calls = []

    def upstream(req):
        calls.append(req.url.host)
        if req.url.path == "/users/example":
            return httpx.Response(200, json={"name":"Only a proposal"})
        return httpx.Response(status, headers={"Location":"https://example.invalid/"})

    factory = httpx.AsyncClient
    monkeypatch.setattr(api.httpx, "AsyncClient", lambda **kw: factory(transport=httpx.MockTransport(upstream), **kw))
    response = client.post("/api/profile/imports/github", json={"target":"example"})
    assert response.status_code == expected
    assert calls == ["api.github.com", "api.github.com"]
    assert not snapshot(client)["proposals"]



def test_reference_cv_comparison_is_read_only(client, directory):
    assert save(client, "email", "verified@example.org").is_success
    assert save(client, "skill", "Python").is_success
    references = directory / "reference-cvs"
    references.mkdir(mode=0o700)
    pdf = references / "cv-english.pdf"
    pdf.write_bytes(synthetic_pdf(["email: other@example.org", "Technical Skills", "Python", "Rust"]))
    pdf.chmod(0o600)
    before = snapshot(client)
    result = client.post("/api/profile/reference-cvs/en/compare", content=b"").raise_for_status().json()
    assert [line["state"] for line in result["lines"]] == ["conflict", "corroborated", "additional"]
    assert snapshot(client) == before
    assert client.post("/api/profile/reference-cvs/fr/compare", content=b"").status_code == 404


def test_pdf_normalizes_header_and_compares_bilingual_evidence(client, directory):
    save(client, "name", "Camille Exemple").raise_for_status()
    save(client, "phone", "0033612345678").raise_for_status()
    save(client, "website", "https://github.com/example").raise_for_status()
    save(client, "programming", "C++").raise_for_status()
    save(client, "language", "French", fields={"level":"fluent"}).raise_for_status()
    save(client, "project", "Synthetic Docs", fields={"features":"Document translation"}).raise_for_status()
    references = directory / "reference-cvs"
    references.mkdir(mode=0o700)
    cv = references / "cv_french.pdf"
    cv.write_bytes(synthetic_pdf([
        "C A M I L L E   E X E M P L E", "Tel: +33 6 12 34 56 78", "github . com / Example",
        "Competences techniques", "C + +, Git", "C++", "Langues", "Francais: Courant",
        "Projets", "Synthetic Docs", "Profil", "Some text about the role.", "2",
    ]))
    cv.chmod(0o600)
    before = snapshot(client)
    result = client.post("/api/profile/reference-cvs/fr/compare").raise_for_status().json()
    assert [(line["text"], line["state"]) for line in result["lines"]] == [
        ("CAMILLE EXEMPLE", "corroborated"), ("+33612345678", "corroborated"),
        ("https://github.com/Example", "corroborated"), ("C++", "corroborated"), ("Git", "additional"),
        ("C++", "duplicate"), ("Francais", "corroborated"), ("Synthetic Docs", "overlap"),
        ("Some text about the role.", "additional"),
    ]
    assert snapshot(client) == before


def test_bulk_rejection_only_affects_exact_pending_ids(client):
    save(client, "name", "Verified Example").raise_for_status()
    client.post("/api/profile/imports/markdown", content=b"## Skills\n- Git\n- Docker",
                headers={"Content-Type":"text/markdown"}).raise_for_status()
    before = snapshot(client)
    first, second = before["proposals"]
    data = {"revision": before["revision"], "ids": [first["id"]]}
    url = "/api/profile/proposals/reject"
    preview = client.post(url + "/preview", json=data).raise_for_status().json()
    assert preview["items"] == [first]
    assert client.post(url, json=data).status_code == 422
    data["preview_token"] = preview["preview_token"]
    assert snapshot(client) == before
    invalid = [first["id"], before["entries"][0]["id"]]
    for invalid_ids in (invalid, [first["id"], first["id"]]):
        assert client.post(url + "/preview", json={"revision": data["revision"], "ids": invalid_ids}).status_code == 409
        assert client.post(url, json={**data, "ids": invalid_ids}).status_code == 409
    assert snapshot(client) == before
    stale = {**data, "revision": data["revision"] - 1}
    assert client.post(url + "/preview", json={"revision": stale["revision"], "ids": stale["ids"]}).status_code == 409
    assert client.post(url, json=stale).status_code == 409
    client.post(url, json=data).raise_for_status()
    after = snapshot(client)
    assert after["proposals"] == [second] and after["entries"] == before["entries"]


def test_local_project_suggestion_is_repeatable_and_needs_review(client):
    path = "/api/profile/imports/local-jobagent"
    assert client.post(path).raise_for_status().json() == {"proposals": 1, "duplicates": 0}
    assert client.post(path).raise_for_status().json() == {"proposals": 0, "duplicates": 1}
    state = snapshot(client)
    assert not state["entries"]
    suggestion, = state["proposals"]
    assert suggestion["section"] == "project" and suggestion["value"] == "JobAgent"
    assert "responsibilities" not in suggestion["fields"] and "FastAPI" in suggestion["fields"]["technologies"]
    assert client.post("/api/profile/proposals/approve", json={
        "revision": state["revision"], "ids": [suggestion["id"]],
    }).status_code == 409
