from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import httpx
import pytest
from sqlalchemy.orm import Session

from app.gmail.google import Google
from app.gmail.models import Outgoing
from app.profile.access import access_key
from test_profile import authorize, client, directory, local


def test_lock_revokes_dashboard_session(client):
    client.post("/api/profile/unlock").raise_for_status()
    token = client.cookies.get("jobagent_profile")
    client.post("/api/profile/lock").raise_for_status()
    del client.headers["x-jobagent-key"]
    client.cookies.set("jobagent_profile", token)
    assert client.get("/api/profile", headers={"x-jobagent-client":"dashboard"}).status_code == 401


def test_private_key_links_and_oversized_credentials(directory):
    # Only synthetic files in the disposable workspace.
    key = directory / "other"
    key.write_text("A"*43)
    key.chmod(0o600)
    (directory/"profile.key").symlink_to(key)
    with pytest.raises(OSError):
        access_key(directory)
    google = Google(directory)
    token = google.directory/"token.json"
    token.write_bytes(b" " * 65537)
    token.chmod(0o600)
    with pytest.raises(ValueError):
        google.read("token.json")


def test_docs_use_local_scripts_and_block_framing(client):
    page = client.get("/docs")
    assert 'src="/docs-assets/swagger-ui-bundle.js"' in page.text
    assert 'src="https://' not in page.text and page.headers["x-frame-options"] == "DENY"
    assert client.get("/docs-assets/swagger-ui.css").is_success
    assert client.get("/docs-assets/profile.key").status_code == 404


def test_gmail_response_budget_and_crash_recovery(directory, monkeypatch):
    factory = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: factory(transport=httpx.MockTransport(
        lambda _: httpx.Response(200, content=b"x" * 200)), **kw))
    google = Google(directory)
    with pytest.raises(ValueError, match="size limit"):
        google.call("synthetic", "GET", "/profile", limit=80)
    with local(directory) as c:
        with Session(c.app.state.engine) as db, db.begin():
            db.add(Outgoing(account="test@example.test", revision=1, content={}, state="sending", digest="x"*64))
    with local(directory) as c:
        with Session(c.app.state.engine) as db:
            assert db.get(Outgoing,1).state == "uncertain"


def test_racing_profile_edits(directory):
    with local(directory) as c:
        authorize(c,directory)
        rev = c.get("/api/profile").json()["revision"]
        gate = Barrier(2)
        def save(value):
            gate.wait(timeout=5)
            return c.post("/api/profile/entries",json={"revision":rev,"fact":{"section":"name","value":value,"fields":{}}}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, ("Synthetic One","Synthetic Two")))
        assert sorted(results) == [204, 409]
