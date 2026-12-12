import base64
import json
import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
from google_auth_oauthlib.flow import Flow

from app.applications.workflow import write
from app.gmail.models import Message
from test_profile import client, directory

BASE = "/api/profile/calendar"


def test_calendar_owner_workflow(client, monkeypatch):
    google = client.app.state.calendar
    owner = ["calendar@example.test"]
    monkeypatch.setattr(google, "status", lambda: {
        "account": owner[0], "configured": True, "pending": False, "error": None,
    })
    saved = {}
    actions = []
    overlapping = [True]
    uncertain = [True]

    def perform(account, resource, method, **params):
        assert account == owner[0]
        if resource == "calendarList":
            return {"items": [{"id": "owner-calendar", "summary": "Interviews"}]}
        key = params.get("eventId")
        if method == "list":
            return {"items": list(saved.values()) + ([{"id": "conflict"}] if overlapping[0] else [])}
        if method == "get":
            return saved.get(key)
        actions.append(method)
        assert params["sendUpdates"] == "none"
        if method == "insert":
            event = params["body"]
            saved[event["id"]] = event | {"etag": "first"}
            if uncertain[0]:
                uncertain[0] = False
                raise TimeoutError
            return saved[event["id"]]
        assert params["etag"] == saved[key]["etag"]
        if method == "patch":
            saved[key] |= params["body"] | {"etag": "second"}
            return saved[key]
        if method == "delete":
            del saved[key]

    monkeypatch.setattr(google, "perform", perform)
    assert client.get(BASE + "/calendars").json()[0]["id"] == "owner-calendar"
    assert client.post(BASE+"/settings", json={"calendar_id":"foreign"}).status_code == 422
    client.post(BASE + "/settings", json={"calendar_id":"owner-calendar"}).raise_for_status()
    body = {
        "company":"Synthetic Company", "position":"Web intern", "start":"2090-01-12T12:00",
        "end":"2090-01-12T12:45", "notes":"Private preparation", "meeting_url":"https://meet.example.test/room",
    }
    route = BASE + "/interviews"
    assert client.post(route, json=body | {"meeting_url":"javascript:alert(1)"}).status_code == 422
    assert client.post(route, json=body | {"timezone":"not/a-zone"}).status_code == 422
    assert client.post(route, json=body | {"timezone":"America/New_York","start":"2027-11-07T01:30"}).status_code == 422
    row = client.post(route, json=body).raise_for_status().json()
    assert row["timezone"] == "Africa/Casablanca"
    assert client.post(route, json=body).json()["id"] == row["id"]
    confirm = route + f"/{row['id']}/confirm"
    publish = {"revision":1, "confirmed":True, "action":"publish", "account":owner[0], "calendar_id":"owner-calendar"}
    assert client.post(confirm,json=publish | {"calendar_id":"previous-calendar"}).status_code == 409 and not actions
    assert client.post(confirm,json=publish | {"confirmed":False}).status_code == 422
    assert client.post(confirm,json=publish).status_code == 409 and not actions
    publish["accept_conflicts"] = True
    assert client.post(confirm,json=publish).status_code == 502
    row = client.post(confirm,json=publish).raise_for_status().json()
    assert actions == ["insert"]
    assert "Private preparation" not in str(saved)
    assert row["state"] == "synced" and row["revision"] == 2
    assert client.post(confirm,json=publish).status_code == 409
    overlapping[0] = False
    key = next(iter(saved))
    owner[0] = "other@example.test"
    assert client.get(BASE+"/status").json()["calendar_id"] is None
    assert client.post(confirm,json=publish | {"revision":2}).status_code == 409
    owner[0] = "calendar@example.test"
    update = {"revision":2,"details":body|{"location":"Updated meeting room"}}
    row = client.post(route+f"/{row['id']}/edit",json=update).raise_for_status().json()
    assert saved[key].get("location") != "Updated meeting room"
    row = client.post(confirm,json=publish | {"revision":row["revision"]}).raise_for_status().json()
    assert actions == ["insert","patch"]
    assert saved[key]["location"] == "Updated meeting room"
    external = {"id":"external", "summary":"Interview with another team","etag":"x",
                "start":{"dateTime":"2090-02-01T09:00:00Z"}, "end":{"dateTime":"2090-02-01T09:30:00Z"}}
    saved["external"] = external
    assert client.post(BASE+"/sync").json()["updated"] == 1
    assert client.post(BASE+"/sync").json()["updated"] == 0
    assert len(client.get(route+"?upcoming=true").json()) == 2
    row = client.post(confirm,json={"revision":row["revision"],"confirmed":True,"action":"cancel", "account":owner[0], "calendar_id":"owner-calendar"}).raise_for_status().json()
    assert row["state"] == "cancelled" and actions[-1] == "delete"


def test_calendar_oauth_and_gmail_content(client, directory, monkeypatch):
    google = client.app.state.calendar
    path = directory/"calendar"/"client.json"
    path.write_text(json.dumps({"installed":{"client_id":"calendar-test.apps.googleusercontent.com", "client_secret":"protected"}}))
    path.chmod(0o600)
    credentials = SimpleNamespace(granted_scopes=google.read_scopes, refresh_token="private-refresh",
                                  to_json=lambda: json.dumps({"token":"private-token"}))
    def exchange(flow, code, **kwargs):
        assert code == "demo" and flow.code_verifier
    monkeypatch.setattr(Flow,"fetch_token",exchange)
    monkeypatch.setattr(Flow,"credentials",property(lambda _: credentials))
    monkeypatch.setattr(google,"identify",lambda _: "calendar@example.test")
    query = parse_qs(urlsplit(client.post(BASE+"/connect",json={}).json()["url"]).query)
    assert query["code_challenge_method"] == ["S256"]
    assert set(query["scope"][0].split()) == set(google.read_scopes)
    with httpx.Client(trust_env=False) as local:
        assert local.get(query["redirect_uri"][0],params={"state":"invalid","code":"demo"}).status_code == 400
        local.get(query["redirect_uri"][0],params={"state":query["state"][0],"code":"demo"}).raise_for_status()
    for _ in range(100):
        if not google.status()["pending"]:
            break
        time.sleep(0.01)
    assert "private-token" not in client.get(BASE+"/status").text
    assert (path.parent/"token.json").stat().st_mode & 0o777 == 0o600
    assert not (directory/"gmail"/"token.json").exists()
    client.post(BASE+"/disconnect",json={}).raise_for_status()
    assert not (path.parent/"token.json").exists()
    gmail = client.app.state.gmail
    identity = "mail@example.test"
    monkeypatch.setattr(gmail,"status",lambda: {"account":identity})
    monkeypatch.setattr(gmail,"access",lambda: (identity,"synthetic"))
    text = "Company: Example. Position: Software intern. Proposed 2027-03-10 at 10:30 UTC+01:00. https://meet.example.test/synthetic"
    monkeypatch.setattr(gmail,"call",lambda *args, **kwargs: {"payload":{
        "mimeType":"text/plain","body":{"data":base64.urlsafe_b64encode(text.encode()).decode()},
    }})
    with write(client.app.state.engine) as db:
        row = Message(account=identity, remote="id", thread="thread", sender="hr@example.test", subject="Interview",
                      excerpt="", received=1000,category="interview",confirmed=False,facts={})
        db.add(row)
        db.flush()
        message = row.id
    data = client.post(BASE+f"/invitations/{message}/content").raise_for_status().json()
    assert data["dates"] == ["2027-03-10"] and data["times"] == ["10:30"]
    assert data["company"] == "Example" and data["position"] == "Software intern"
    assert data["indication"] == "proposed" and data["timezones"] == ["UTC+01:00"]
    assert data["links"] == ["https://meet.example.test/synthetic"]
    assert client.get(BASE+"/interviews").json() == []
    assert client.post(BASE+"/sync",headers={"Origin":"https://not-local.example"}).status_code == 403
