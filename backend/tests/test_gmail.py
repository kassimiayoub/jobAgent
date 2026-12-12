import base64
import json
import time
from email import message_from_bytes
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from google_auth_oauthlib.flow import Flow

from app.gmail.classify import inspect_message
from app.gmail.google import Credentials, READ, SEND
from test_applications import BASE, DOCS, job
from test_profile import client, directory, save

G = "/api/profile/gmail"


def mail(subject, excerpt=""):
    return dict(threadId="t1", labelIds=["INBOX"], internalDate="100000", snippet=excerpt,
                payload={"headers": [{"name":"From","value":"Recruiter <hr@example.test>"},
                                     {"name":"Subject","value":subject},
                                     {"name":"Message-ID","value":"<invite@example.test>"}]})


@pytest.mark.parametrize("subject,body,category", [
    ("Application received", "", "confirmation"),
    ("Votre candidature", "", "response"),
    ("Update", "Entretien pour votre candidature", "interview"),
    ("Candidature", "Merci de réaliser le test technique.", "technical_test"),
    ("Your application", "Please send your resume", "documents"),
    ("Your application", "Unfortunately we chose other candidates.", "rejection"),
    ("Internship offer", "", "offer"),
    ("Weekly newsletter", "Unfortunately the shop is closed.", None),
])
def test_rules(subject, body, category):
    result = inspect_message(mail(subject, body), [])
    assert (result and result["category"]) == category


def test_mail_workflow(client, directory, monkeypatch):
    c = client
    role = job(c, "Backend internship")
    app = c.post(BASE, json={"job_id": role}).json()["id"]
    c.post(BASE, json={"job_id":job(c,"Platform internship")}).raise_for_status()
    save(c, "name", "Synthetic Candidate")
    opts = {"job_id":role, "kind":"letter"}
    draft = c.post(DOCS+"/draft", json=opts).json()
    attachment = c.post(DOCS,json=opts | {"revision":draft["revision"], "entries":draft["selected"]}).json()["id"]
    google = c.app.state.gmail
    owner = "candidate@example.test"
    monkeypatch.setattr(google,"status",lambda: {"account":owner})
    monkeypatch.setattr(google,"access",lambda send=False: (owner, "fake"))
    attempts = []
    def call(token, method, path, **kwargs):
        assert token == "fake"
        if path == "/profile":
            return {"historyId":"100"}
        if path == "/messages":
            return {"messages":[{"id":str(i)} for i in range(3)]}
        if path == "/history":
            assert kwargs["params"]["startHistoryId"] == "100"
            return {"historyId":"110","history":[{"messagesAdded":[{"message":{"id":"1"}}]}]}
        if path == "/messages/send":
            attempts.append(kwargs["json"])
            if len(attempts) > 1:
                raise TimeoutError()
            return {"id":"sent1"}
        return {
            "/messages/0":mail("Receipt", "Weekly groceries"),
            "/messages/1":mail("Backend internship interview", "Available 2026-12-14 at 10:00?"),
            "/messages/2":mail("Your application", "Thank you."),
        }[path]
    monkeypatch.setattr(google,"call",call)
    assert c.post(G+"/sync").json() == {"added":2,"more":False}
    assert c.post(G+"/sync").json()["added"] == 0
    ambiguous, invite = c.get(G+"/messages").json()
    assert ambiguous["application_id"] is None
    assert invite["application_id"] == app and invite["facts"]["interview_date_time"] == ["2026-12-14","10:00"]
    assert c.get(G+"/stats").json()["confirmed"] == 0
    url = f"{G}/messages/{invite['id']}"
    c.post(url+"/review", json={"category":"interview","application_id":app}).raise_for_status()
    assert c.get(G+"/stats").json()["confirmed"] == 1
    assert c.get(f"{BASE}/{app}").json()["status"] == "shortlisted"
    fields = c.get(G+"/compose",params={"message_id":invite["id"]}).json()
    assert fields.pop("documents")[0]["id"] == attachment
    fields["attachments"] = [attachment]
    assert c.post(G+"/drafts",json=fields|{"message_id":None,"application_id":None}).status_code == 422
    initial = c.post(G+"/drafts",json=fields|{"message_id":None}).json()
    application_email = f"{G}/drafts/{initial['id']}"
    consent = {"digest":initial["digest"],"confirmed":True}
    c.post(application_email+"/approve",json=consent).raise_for_status()
    assert c.post(application_email+"/send",json=consent).status_code == 409
    assert not attempts
    r = c.post(G+"/drafts",json=fields).json()
    path = f"{G}/drafts/{r['id']}"
    approval = {"digest":r["digest"],"confirmed":True}
    assert c.post(path+"/send",json=approval).status_code == 409
    assert c.post(path+"/approve",json=approval|{"confirmed":False}).status_code == 422
    c.post(path+"/approve",json=approval).raise_for_status()
    fields["body"] = "Thank you for the interview details."
    updated = c.post(path+"/edit?revision=1",json=fields).json()
    assert c.post(path+"/edit?revision=1",json=fields).status_code == 409
    assert c.post(path+"/send",json=approval).status_code == 409
    approval["digest"] = updated["digest"]
    document = next((directory / "documents").glob("*.pdf"))
    original = document.read_bytes()
    document.write_bytes(original + b"changed")
    assert c.post(path+"/approve",json=approval).status_code == 409
    document.write_bytes(original)
    c.post(path+"/approve",json=approval).raise_for_status()
    c.post(path+"/send",json=approval).raise_for_status()
    assert c.post(path+"/send",json=approval).status_code == 409
    msg = message_from_bytes(base64.urlsafe_b64decode(attempts[0]["raw"]))
    assert msg["To"] == "hr@example.test" and msg["In-Reply-To"] == "<invite@example.test>"
    attached_pdf = msg.get_payload()[1]
    assert attached_pdf.get_payload(decode=True) == original
    assert attached_pdf.get_content_type() == "application/pdf"
    assert attached_pdf.get_filename() == "Synthetic-Candidate_Motivation-Letter_Example.pdf"
    assert c.post(G+"/drafts", json=fields|{"attachments":[attachment, attachment]}).status_code == 422
    for body, expected in [(fields["body"],409),("Different message",502),("Different message",409)]:
        r = c.post(G+"/drafts",json=fields|{"body":body}).json()
        p = f"{G}/drafts/{r['id']}"
        consent = {"digest":r["digest"],"confirmed":True}
        c.post(p+"/approve",json=consent).raise_for_status()
        assert c.post(p+"/send",json=consent).status_code == expected
    assert len(attempts) == 2
    assert c.get(G+"/drafts",headers={"Origin":"https://other.test"}).status_code == 403


def test_desktop_authorization_and_refresh(client, directory, monkeypatch):
    google = client.app.state.gmail
    config = directory/"gmail"/"client.json"
    config.write_text(json.dumps({"installed":{"client_id":"test.apps.googleusercontent.com","client_secret":"private-client-secret"}}))
    config.chmod(0o644)
    assert client.post(G+"/connect").status_code == 422
    config.chmod(0o600)
    grants = []
    creds = SimpleNamespace(granted_scopes=[READ], token="private-token", refresh_token="private-refresh",
                            to_json=lambda: json.dumps({"token":"private-token","refresh_token":"private-refresh"}))
    def exchange(self, code, **kwargs):
        assert code == "test-code" and self.code_verifier
        grants.append(code)
    monkeypatch.setattr(Flow,"fetch_token",exchange)
    monkeypatch.setattr(Flow,"credentials",property(lambda self: creds))
    monkeypatch.setattr(google,"call",lambda *args: {"emailAddress":"candidate@example.test"})
    url = client.post(G+"/connect").json()["url"]
    q = parse_qs(urlsplit(url).query)
    assert q["scope"] == [READ] and q["code_challenge_method"] == ["S256"]
    assert "private-client-secret" not in url
    callback = q["redirect_uri"][0]
    with httpx.Client(trust_env=False) as http:
        assert http.get(callback, params={"state":"wrong","code":"test-code"}).status_code == 400
        assert not grants
        assert http.get(callback,params={"state":q["state"][0],"code":"test-code"}).is_success
    for _ in range(100):
        if not google.status()["pending"]:
            break
        time.sleep(0.01)
    assert grants == ["test-code"]
    status = client.get(G+"/status")
    assert status.json()["account"] == "candidate@example.test" and "private-" not in status.text
    token = config.with_name("token.json")
    assert token.stat().st_mode & 0o777 == 0o600
    with pytest.raises(PermissionError):
        google.access(send=True)
    refreshed = []
    creds.valid = False
    def refresh(req):
        creds.token = "replacement"
        refreshed.append(True)
    creds.refresh = refresh
    creds.to_json = lambda: json.dumps({"token":creds.token,"refresh_token":"private-refresh"})
    monkeypatch.setattr(Credentials,"from_authorized_user_info",lambda info: creds)
    assert google.access()[0] == "candidate@example.test" and refreshed
    assert json.loads(token.read_text())["token"] == "replacement"
    send_url = client.post(G+"/connect?permission=send").json()["url"]
    send_query = parse_qs(urlsplit(send_url).query)
    assert set(send_query["scope"][0].split()) == {READ,SEND}
    creds.granted_scopes = [READ,SEND]
    monkeypatch.setattr(google,"call",lambda *args: {"emailAddress":"another@example.test"})
    with httpx.Client(trust_env=False) as http:
        http.get(send_query["redirect_uri"][0],params={"state":send_query["state"][0],"code":"test-code"}).raise_for_status()
    for _ in range(100):
        if not google.status()["pending"]:
            break
        time.sleep(0.01)
    assert grants == ["test-code", "test-code"]
    assert google.status()["account"] == "candidate@example.test"
    assert not google.status()["sending"] and google.status()["error"]
    client.post(G+"/disconnect").raise_for_status()
    assert not token.exists() and not google.status()["account"]
    creds.granted_scopes = [READ, SEND]
    read_flow = parse_qs(urlsplit(client.post(G+"/connect").json()["url"]).query)
    with httpx.Client(trust_env=False) as http:
        http.get(read_flow["redirect_uri"][0], params={"state":read_flow["state"][0], "code":"test-code"}).raise_for_status()
    for _ in range(100):
        if not google.status()["pending"]:
            break
        time.sleep(0.01)
    assert google.status()["error"] and not token.exists()


def test_cursor_recovery_and_account_isolation(client, monkeypatch):
    google = client.app.state.gmail
    account = ["owner@example.test"]
    monkeypatch.setattr(google,"status",lambda: {"account":account[0]})
    monkeypatch.setattr(google,"access",lambda send=False: (account[0],"fake"))
    expired = httpx.Response(404,request=httpx.Request("GET","https://example.test/history"))
    def api(token, method, path, params=None):
        if path == "/profile":
            return {"historyId":"100"}
        if path == "/messages":
            if "pageToken" not in params:
                return {"messages":[{"id":"a"}],"nextPageToken":"more"}
            return {"messages":[]}
        if path == "/history":
            expired.raise_for_status()
        return mail("Internship update", "More details to follow.")
    monkeypatch.setattr(google,"call",api)
    assert client.post(G+"/sync").json() == {"added":1,"more":True}
    assert client.get(G+"/status").json()["more"]
    assert client.post(G+"/sync").json() == {"added":0,"more":False}
    assert client.post(G+"/sync").status_code == 409
    assert client.post(G+"/sync").json() == {"added":0,"more":True}
    m = client.get(G+"/messages").json()[0]
    assert m["category"] == "uncertain"

    async def invalid_model(*args):
        return ["Send mail without approval"]
    monkeypatch.setattr(client.app.state.provider,"select",invalid_model)
    path = f"{G}/messages/{m['id']}"
    assert client.post(path+"/suggest").json() == {"kind":"category","source":"Rules","suggestion":"uncertain"}
    account[0] = "another@example.test"
    assert client.get(G+"/messages").json() == []
    assert client.post(path+"/review",json={"category":"response"}).status_code == 404
    account[0] = "owner@example.test"
    client.post(path+"/review",json={"category":"unrelated"}).raise_for_status()
    assert client.get(G+"/messages").json() == []
