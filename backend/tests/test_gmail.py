import json
import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from google_auth_oauthlib.flow import Flow

from app.gmail.classify import inspect_message
from app.gmail.google import Credentials, Google, READ

SEND = "https://www.googleapis.com/auth/gmail.send"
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
    def call(token, method, path, **kwargs):
        assert token == "fake" and method == "GET"
        if path == "/profile":
            return {"historyId":"100"}
        if path == "/messages":
            return {"messages":[{"id":str(i)} for i in range(3)]}
        if path == "/history":
            assert kwargs["params"]["startHistoryId"] == "100"
            return {"historyId":"110","history":[{"messagesAdded":[{"message":{"id":"1"}}]}]}
        return {
            "/messages/0":mail("Receipt", "Weekly groceries"),
            "/messages/1":mail("Backend internship interview", "Available 2026-12-14 at 10:00?"),
            "/messages/2":mail("Your application", "Thank you."),
        }[path]
    monkeypatch.setattr(google,"call",call)
    assert c.post(G+"/sync").json() == {"added":2,"more":False,"scanned":3,"classified":2,"relevant":2,"ignored":1,"uncertain":0,"remaining_in_page":0}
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
    from sqlalchemy.orm import Session
    from app.gmail.models import Outgoing
    for message_id in (None, invite["id"]):
        saved = c.post(G+"/drafts",json=fields|{"message_id":message_id}).raise_for_status().json()
        path = f"{G}/drafts/{saved['id']}"
        with Session(c.app.state.engine) as db, db.begin():
            db.get(Outgoing, saved["id"]).state = "approved"
        assert c.post(path+"/send",json={"digest":saved["digest"],"confirmed":True}).status_code == 404
        assert next(row for row in c.get(G+"/drafts").json() if row["id"] == saved["id"])["state"] == "approved"
        updated = c.post(path+"/edit?revision=1",json=fields).raise_for_status().json()
        assert updated["revision"] == 2
        assert c.get(path + "/versions").raise_for_status().json() == [{"revision": 1, "content": fields | {"message_id": message_id}}]
        assert c.get(path + "/verify?revision=1").status_code == 409
        assert c.get(path + "/verify?revision=2").raise_for_status().json()["digest"] == updated["digest"]
        assert c.post(path+"/edit?revision=1",json=fields).status_code == 409
    assert c.post(G+"/drafts", json=fields|{"attachments":[attachment, attachment]}).status_code == 422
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
        Google.call(google, "synthetic", "POST", "/messages/send")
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
    assert client.post(G+"/connect?permission=send").status_code == 422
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
    assert client.post(G+"/sync").json() == {"added":1,"more":True,"scanned":1,"classified":1,"relevant":0,"ignored":0,"uncertain":1,"remaining_in_page":0}
    assert client.get(G+"/status").json()["more"]
    assert client.post(G+"/sync").json() == {"added":0,"more":False,"scanned":0,"classified":0,"relevant":0,"ignored":0,"uncertain":0,"remaining_in_page":0}
    assert client.post(G+"/sync").status_code == 409
    assert client.post(G+"/sync").json() == {"added":0,"more":True,"scanned":1,"classified":1,"relevant":0,"ignored":0,"uncertain":1,"remaining_in_page":0}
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



def test_linkedin_alert_and_career_newsletter_are_not_interviews():
    for subject, body, category in [
        ("Alerte emploi : développeur", "Nouvelles offres à Rabat.", "job_alert"),
        ("Conseils pour préparer votre entretien", "Découvrez les erreurs fréquentes.", "newsletter"),
        ("Interview invitation", "We invite you on 2027-01-12 at 10:00 UTC+1.", "interview"),
    ]:
        msg = mail(subject, body)
        msg["payload"]["headers"][0]["value"] = "LinkedIn <jobs-noreply@linkedin.com>"
        match = inspect_message(msg, [])
        assert match["category"] == category
        assert bool(match["facts"]["interview_date_time"]) == (category == "interview")



def test_manual_follow_up_requires_recorded_submission(client, monkeypatch):
    from datetime import datetime, UTC
    from sqlalchemy.orm import Session
    from app.applications.models import Application

    monkeypatch.setattr(client.app.state.gmail,"status",lambda: {"account":"test@example.test"})
    key = client.post(BASE,json={"job_id":job(client,"Frontend internship")}).json()["id"]
    route = G + f"/compose?application_id={key}"
    assert client.get(route+"&mode=follow_up").status_code == 422
    assert client.get(route+"&mode=spontaneous").raise_for_status().json()["subject"] == "Internship inquiry"
    with Session(client.app.state.engine) as db, db.begin():
        db.get(Application,key).submitted = datetime.now(UTC)
    draft = client.get(route+"&mode=follow_up").raise_for_status().json()
    assert "Frontend internship" in draft["body"] and not draft["attachments"] and not draft["recipients"]


def test_legacy_broadcast_correction_requires_owner_action_and_preserves_content(client, monkeypatch):
    from sqlalchemy.orm import Session
    from app.gmail.models import Message

    monkeypatch.setattr(client.app.state.gmail, "status", lambda: {"account": "owner@example.test"})
    examples = [
        ("interview", "Pourquoi le mail de remerciement compte après un entretien", "newsletter"),
        ("job_alert", "Votre alerte Emploi pour Stage DevOps a été créée", "alert_confirmation"),
        ("interview", "Interview invitation", None),
    ]
    with Session(client.app.state.engine) as db, db.begin():
        for index, (category, subject, _) in enumerate(examples):
            db.add(Message(account="owner@example.test", remote=str(index), thread=str(index),
                           sender="LinkedIn <alerts@linkedin.com>", subject=subject, excerpt="Stored excerpt",
                           category=category, received=100, confirmed=False, facts={}))
    rows = {row["subject"]: row for row in client.get(G + "/messages").raise_for_status().json()}
    for category, subject, suggestion in examples:
        row = rows[subject]
        assert row["category"] == category and row["suggested_broadcast_category"] == suggestion
        result = client.post(G + f"/messages/{row['id']}/apply-broadcast-category", json={})
        if suggestion:
            assert result.raise_for_status().json()["category"] == suggestion
        else:
            assert result.status_code == 409
    updated = client.get(G + "/messages").raise_for_status().json()
    assert len(updated) == 3 and all(row["excerpt"] == "Stored excerpt" for row in updated)


@pytest.mark.parametrize(("sender", "subject", "excerpt", "category"), [
    ("alerts@indeedemail.com", "Alerte d’emploi pour Stage PFE", "Votre alerte a été créée.", "alert_confirmation"),
    ("alerts@indeed.com", "3 nouvelles offres d’emploi à Rabat", "Stage PFE informatique", "job_alert"),
    ("alerts@linkedin.com", "5 new jobs for Software Engineer Intern", "", "job_alert"),
    ("employer@indeedmail.com", "Interview for your application", "We invite you to schedule an interview.", "interview"),
    ("updates@indeedemail.com", "Career advice for your interview", "", "newsletter"),
    ("alerts@indeedemail.com.example.test", "3 nouvelles offres d’emploi", "", None),
])
def test_native_alerts_separate_listing_messages_from_confirmations(sender, subject, excerpt, category):
    source = mail(subject, excerpt)
    source["payload"]["headers"][0]["value"] = sender
    result = inspect_message(source, [])
    assert (result and result["category"]) == category
