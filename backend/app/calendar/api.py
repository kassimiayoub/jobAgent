from datetime import UTC, datetime, timedelta
import re
from urllib.parse import quote
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Request
from googleapiclient.errors import HttpError
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.applications.models import Application
from app.applications.workflow import write
from app.calendar.invitations import body_text, evidence
from app.calendar.models import CalendarSettings, Interview
from app.discovery.models import Job
from app.discovery.rules import fold, safe_url
from app.gmail.models import Message
from app.gmail.classify import broadcast_category, has_interview_intent

router = APIRouter(prefix="/api/profile/calendar", tags=["Calendar"])
DEFAULT_ZONE = "Africa/Casablanca"
ACTIVE = ("draft", "synced", "pending", "external")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


def zone(value):
    try:
        return ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError):
        raise ValueError("Use a valid IANA timezone, for example Africa/Casablanca.") from None


class Settings(Input):
    calendar_id: str | None = Field(default=None, max_length=300)
    timezone: str = Field(default=DEFAULT_ZONE, max_length=75)

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        zone(value)
        return value


class Details(Input):
    company: str = Field(min_length=1, max_length=160)
    position: str = Field(min_length=1, max_length=180)
    kind: Literal["interview", "technical_test"] = "interview"
    timezone: str = Field(default=DEFAULT_ZONE, max_length=75)
    start: datetime
    end: datetime | None = None
    location: str = Field(default="", max_length=300)
    meeting_url: str = Field(default="", max_length=1280)
    notes: str = Field(default="", max_length=5000)
    application_id: int | None = Field(default=None, gt=0)
    message_id: int | None = Field(default=None, gt=0)

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        zone(value)
        return value

    @field_validator("company", "position")
    @classmethod
    def name(cls, value):
        if not (value := " ".join(value.split())):
            raise ValueError("Enter a company and position.")
        return value

    @field_validator("meeting_url")
    @classmethod
    def link(cls, value):
        if value and (not value.startswith("https://") or not safe_url(value)):
            raise ValueError("Enter a valid HTTPS meeting link.")
        return value


class Change(Input):
    revision: int = Field(ge=1)
    details: Details


class Confirm(Input):
    revision: int = Field(ge=1)
    confirmed: Literal[True]
    action: Literal["publish", "cancel"]
    account: str | None = Field(default=None, max_length=1024)
    calendar_id: str | None = Field(default=None, max_length=1024)
    accept_conflicts: bool = False


def instant(value, name):
    local_zone = zone(name)
    if value.tzinfo is not None:
        return value.astimezone(local_zone)
    first, last = (value.replace(tzinfo=local_zone, fold=index) for index in (0, 1))
    if first.utcoffset() != last.utcoffset():
        raise HTTPException(422, "This local time is ambiguous or does not exist. Enter an explicit UTC offset.")
    return first


def config(db, owner):
    row = db.get(CalendarSettings, 1)
    return (row.timezone if row else DEFAULT_ZONE,
            row.calendar_id if row and owner and row.owner == owner else None)


def active_selection(state):
    owner = state.calendar.status()["account"]
    with Session(state.engine) as db:
        _, selected = config(db, owner)
    if not selected:
        raise HTTPException(409, "Connect Google Calendar and select an owned calendar first.")
    return owner, selected


def call(state, owner, resource, method, **params):
    try:
        return state.calendar.perform(owner, resource, method, **params)
    except HttpError as exc:
        status = int(exc.resp.status)
        if status in (404, 409, 410, 412):
            raise HTTPException(status, "Calendar event or version changed. Synchronize before retrying.") from None
        if status in (401, 403):
            raise HTTPException(409, "Check Calendar permission and reconnect if needed.") from None
        raise HTTPException(502, "Google Calendar returned an error. Try again later.") from None
    except Exception:
        raise HTTPException(502, "Could not reach Google Calendar. Check the connection before retrying.") from None


def calendars(state, owner):
    result = []
    params = dict(minAccessRole="owner", maxResults=100, fields="nextPageToken,items(id,summary,primary,timeZone)")
    for _ in range(3):
        page = call(state, owner, "calendarList", "list", **params)
        result.extend(page.get("items", []))
        if not page.get("nextPageToken"):
            break
        params["pageToken"] = page["nextPageToken"]
    return result


@router.get("/status")
def status(request: Request):
    state = request.app.state
    try:
        result = state.calendar.status()
    except (OSError, ValueError):
        raise HTTPException(503, "Check permissions on the local Calendar files.") from None
    with Session(state.engine) as db:
        timezone, selected = config(db, result["account"])
    return {k: result[k] for k in ("configured", "account", "pending", "error")} | {
        "timezone": timezone, "calendar_id": selected,
    }


@router.post("/connect")
def connect(request: Request):
    try:
        return {"url": request.app.state.calendar.begin()}
    except Exception:
        raise HTTPException(422, "Install a private Google Desktop OAuth client file for Calendar.") from None


@router.post("/disconnect")
def disconnect(request: Request):
    state = request.app.state
    with state.calendar_ops:
        state.calendar.disconnect()
    return {"connected": False}


@router.get("/calendars")
def choices(request: Request):
    state = request.app.state
    owner = state.calendar.status()["account"]
    return calendars(state, owner) if owner else []


@router.post("/settings")
def settings(body: Settings, request: Request):
    state = request.app.state
    with state.calendar_ops:
        owner = state.calendar.status()["account"]
        if body.calendar_id and (not owner or not any(item["id"] == body.calendar_id for item in calendars(state, owner))):
            raise HTTPException(422, "Choose a calendar owned by the connected account.")
        with write(state.engine) as db:
            db.merge(CalendarSettings(id=1, owner=owner, calendar_id=body.calendar_id, timezone=body.timezone))
    return {"saved": True}


def data(row):
    return {
        "id": row.id, "revision": row.revision, "state": row.state,
        "account": row.owner, "calendar_id": row.calendar_id,
        "application_id": row.application_id, "message_id": row.message_id, **row.details,
    }


@router.get("/interviews")
def interviews(request: Request, upcoming: bool = False, after: int = 0):
    now = int(datetime.now(UTC).timestamp())
    stmt = select(Interview)
    if upcoming:
        stmt = stmt.where(Interview.state.in_(ACTIVE), or_(Interview.starts >= now, Interview.ends > now))
        stmt = stmt.order_by(Interview.starts).limit(8)
    else:
        stmt = stmt.where(Interview.id > after).order_by(Interview.id).limit(100)
    with Session(request.app.state.engine) as db:
        return [data(row) for row in db.scalars(stmt)]


def validate_details(db, state, details):
    if details.application_id and not db.get(Application, details.application_id):
        raise HTTPException(404, "Application unavailable.")
    if details.message_id:
        m = db.get(Message, details.message_id)
        if not m or m.category not in {"interview", "technical_test"} or m.account != state.gmail.status()["account"]:
            raise HTTPException(404, "Recruiter message unavailable.")
    start = instant(details.start, details.timezone)
    end = instant(details.end, details.timezone) if details.end else None
    if details.kind == "interview" and end is None:
        raise HTTPException(422, "Enter the actual end time or confirm the planned duration.")
    if end and end.timestamp() <= start.timestamp():
        raise HTTPException(422, "End time must follow the start time.")
    stored = details.model_dump(mode="json", exclude={"application_id", "message_id"})
    stored.update(start=start.isoformat(), end=end.isoformat() if end else None)
    return stored, int(start.timestamp()), int(end.timestamp()) if end else None


@router.post("/interviews")
def create(body: Details, request: Request):
    state = request.app.state
    with state.calendar_ops, write(state.engine) as db:
        details, start, end = validate_details(db, state, body)
        if body.message_id:
            existing = db.scalar(select(Interview).where(Interview.message_id == body.message_id))
            if existing:
                return data(existing)
        for existing in db.scalars(select(Interview).where(Interview.starts == start, Interview.state.in_(ACTIVE))):
            if all(fold(existing.details[k]) == fold(details[k]) for k in ("company", "position", "kind")):
                return data(existing)
        row = Interview(uid=uuid4().hex, revision=1, details=details, starts=start, ends=end,
                        application_id=body.application_id, message_id=body.message_id, state="draft")
        db.add(row)
        db.flush()
        return data(row)


def current(db, key, revision):
    row = db.get(Interview, key)
    if not row:
        raise HTTPException(404, "Interview unavailable.")
    if row.revision != revision or row.state in {"external", "cancelled"}:
        raise HTTPException(409, "This interview changed or is managed in Google Calendar. Refresh before continuing.")
    return row


@router.post("/interviews/{key}/edit")
def edit(key: int, body: Change, request: Request):
    state = request.app.state
    with state.calendar_ops, write(state.engine) as db:
        row = current(db, key, body.revision)
        if body.details.message_id != row.message_id:
            raise HTTPException(422, "The original recruiter message association is fixed.")
        # Once imported, an existing message link requires no further Gmail access for edits.
        details = body.details.model_copy(update={"message_id": None})
        row.details, row.starts, row.ends = validate_details(db, state, details)
        row.application_id = details.application_id
        row.state = "pending" if row.remote else "draft"
        row.revision += 1
        return data(row)


@router.get("/invitations")
def invitations(request: Request):
    state = request.app.state
    owner = state.gmail.status()["account"]
    if not owner:
        return []
    with Session(state.engine) as db:
        rows = db.scalars(select(Message).where(Message.account == owner,
            Message.category.in_(["interview", "technical_test"])).order_by(Message.id.desc()).limit(50))
        return [invitation(m) for m in rows if (m.confirmed or not broadcast_category(m.sender, m.subject, m.excerpt, {}))
                and (m.confirmed or m.category != "interview" or has_interview_intent(m.subject, m.excerpt))]


def invitation(message, extra=""):
    def labeled(pattern):
        found = re.search(pattern, extra, re.I)
        return found[1].strip()[:160] if found else ""

    return {
        "id": message.id, "category": message.category, "subject": message.subject,
        "company": message.facts.get("company") or labeled(r"(?:company|entreprise)\s*:\s*([^\n.;]{2,160})"),
        "position": message.facts.get("position") or labeled(r"(?:position|role|poste)\s*:\s*([^\n.;]{2,160})"),
        "application_id": message.application_id,
    } | evidence(" ".join((message.subject, message.excerpt, extra)))


@router.post("/invitations/{key}/content")
def more_content(key: int, request: Request):
    state = request.app.state
    try:
        owner, token = state.gmail.access()
    except Exception:
        raise HTTPException(409, "Connect Gmail read access first.") from None
    with Session(state.engine) as db:
        m = db.get(Message, key)
        if not m or m.account != owner or m.category not in {"interview", "technical_test"} or not m.confirmed and broadcast_category(m.sender, m.subject, m.excerpt, {}):
            raise HTTPException(404, "Recruiter message unavailable.")
    try:
        payload = state.gmail.call(token, "GET", "/messages/" + quote(m.remote, safe=""),
            params={"format": "full", "fields": "payload"}, limit=1_000_000)
        return invitation(m, body_text(payload.get("payload", {})))
    except Exception:
        raise HTTPException(502, "Could not read additional message content.") from None


def event_body(row):
    details = row.details
    start = datetime.fromisoformat(details["start"])
    # A deadline without a duration is sent as a one-minute calendar marker.
    end = datetime.fromisoformat(details["end"]) if details["end"] else start + timedelta(minutes=1)
    label = "Interview" if details["kind"] == "interview" else "Technical test deadline"
    return {
        "summary": f"{label} · {details['company']} · {details['position']}",
        "start": {"dateTime": start.isoformat(), "timeZone": details["timezone"]},
        "end": {"dateTime": end.isoformat(), "timeZone": details["timezone"]},
        "location": details["location"],
        "description": details["meeting_url"],
        "extendedProperties": {"private": {"jobagent": row.uid}},
        "reminders": {"useDefault": True},
    }


def lookup(state, owner, calendar_id, remote):
    try:
        return call(state, owner, "events", "get", calendarId=calendar_id, eventId=remote)
    except HTTPException as exc:
        if exc.status_code in (404, 410):
            return None
        raise


def conflicts(state, owner, calendar_id, body, remote=None):
    page = call(state, owner, "events", "list", calendarId=calendar_id,
        timeMin=body["start"]["dateTime"], timeMax=body["end"]["dateTime"], singleEvents=True,
        maxResults=30, fields="nextPageToken,items(id,status,transparency,summary)")
    return bool(page.get("nextPageToken") or any(
        event["id"] != remote and event.get("transparency") != "transparent" and event.get("status") != "cancelled"
        for event in page.get("items", [])
    ))


def same_event(remote, wanted):
    for key in ("start", "end"):
        if not remote.get(key, {}).get("dateTime") or (
            datetime.fromisoformat(remote[key]["dateTime"]) != datetime.fromisoformat(wanted[key]["dateTime"])
        ):
            return False
    return all(remote.get(key, "") == wanted.get(key, "") for key in ("summary", "location", "description"))


@router.post("/interviews/{key}/confirm")
def confirm(key: int, body: Confirm, request: Request):
    state = request.app.state
    with state.calendar_ops:
        owner = state.calendar.status()["account"]
        with Session(state.engine) as db:
            row = current(db, key, body.revision)
            remote, calendar_id, etag, uid = row.remote, row.calendar_id, row.etag, row.uid
            if remote and row.owner != owner:
                raise HTTPException(409, "Reconnect the Calendar account that owns this interview.")
            if body.action == "cancel" and not remote:
                payload = None
            else:
                payload = event_body(row)
        if remote or body.action == "publish":
            if not remote:
                owner, calendar_id = active_selection(state)
            if (body.account, body.calendar_id) != (owner, calendar_id):
                raise HTTPException(409, "Calendar destination changed. Refresh and confirm again.")
        if body.action == "cancel":
            if remote:
                existing = lookup(state, owner, calendar_id, remote)
                if existing and existing.get("status") != "cancelled":
                    if (existing.get("extendedProperties", {}).get("private", {}).get("jobagent") != uid
                            or not etag or existing.get("etag") != etag):
                        raise HTTPException(409, "The Calendar event changed. Synchronize and review it first.")
                    call(state, owner, "events", "delete", calendarId=calendar_id, eventId=remote,
                         sendUpdates="none", etag=etag)
            with write(state.engine) as db:
                row = current(db, key, body.revision)
                row.state, row.revision = "cancelled", row.revision + 1
                return data(row)
        if not remote:
            remote = "j" + uid
        if conflicts(state, owner, calendar_id, payload, remote) and not body.accept_conflicts:
            raise HTTPException(409, "The selected calendar has an overlapping event. Review and explicitly confirm the conflict.")
        existing = lookup(state, owner, calendar_id, remote)
        if existing:
            if existing.get("extendedProperties", {}).get("private", {}).get("jobagent") != uid:
                raise HTTPException(409, "The existing event cannot be verified as this interview.")
            if same_event(existing, payload):
                result = existing
            elif not etag or existing.get("etag") != etag:
                raise HTTPException(409, "The Calendar event changed. Synchronize and review it first.")
            else:
                result = call(state, owner, "events", "patch", calendarId=calendar_id, eventId=remote,
                              body=payload, sendUpdates="none", etag=etag)
        else:
            if etag:
                raise HTTPException(409, "This event was removed in Google Calendar. Synchronize before continuing.")
            # Pin the account, calendar and ID before dispatch so a lost response is retry-safe.
            with write(state.engine) as db:
                row = current(db, key, body.revision)
                row.owner, row.calendar_id, row.remote = owner, calendar_id, remote
            result = call(state, owner, "events", "insert", calendarId=calendar_id,
                          body=payload | {"id": remote}, sendUpdates="none")
        with write(state.engine) as db:
            row = current(db, key, body.revision)
            row.etag, row.state, row.revision = result["etag"], "synced", row.revision + 1
            row.details = {key: value for key, value in row.details.items() if key != "calendar_change"}
            return data(row)


def import_remote(event, timezone):
    start, end = event.get("start", {}), event.get("end", {})
    zone_name = start.get("timeZone") or timezone

    def parse(part):
        value = part.get("dateTime") or part.get("date")
        return instant(datetime.fromisoformat(value), zone_name) if value else None

    starts, ends = parse(start), parse(end)
    if starts is None:
        return None
    title = event.get("summary", "")
    name = fold(title)
    kind = "technical_test" if any(t in name for t in ("technical test", "test technique", "coding test")) else "interview"
    company, position = "", title[:180]
    if marker := event.get("extendedProperties", {}).get("private", {}).get("jobagent"):
        pieces = title.split(" · ", 2)
        if len(pieces) == 3:
            _, company, position = pieces
    else:
        marker = None
    links = evidence(" ".join((event.get("hangoutLink") or "", event.get("description") or "")))["links"]
    return ({
        "company": company, "position": position, "kind": kind, "timezone": zone_name,
        "start": starts.isoformat(), "end": ends.isoformat() if ends else None, "all_day": "date" in start,
        "location": event.get("location", "")[:300], "meeting_url": next(iter(links), ""), "notes": "",
    }, int(starts.timestamp()), int(ends.timestamp()) if ends else None, marker)


@router.post("/sync")
def sync(request: Request):
    state = request.app.state
    with state.calendar_ops:
        owner, selected = active_selection(state)
        now = datetime.now(UTC)
        params = {"calendarId": selected, "timeMin": now.isoformat(),
                  "timeMax": (now + timedelta(days=90)).isoformat(),
                  "singleEvents": True, "showDeleted": True, "maxResults": 100}
        events = []
        for _ in range(3):
            page = call(state, owner, "events", "list", **params)
            events.extend(page.get("items", []))
            if not page.get("nextPageToken"):
                break
            params["pageToken"] = page["nextPageToken"]
        touched = 0
        missing = []
        known = {event["id"] for event in events}
        with Session(state.engine) as db:
            zone_name, _ = config(db, owner)
            # Calendar omits some deleted events from windowed queries. Verify a small batch directly.
            missing = list(db.scalars(select(Interview.remote).where(
                Interview.owner == owner, Interview.calendar_id == selected,
                Interview.state.in_(("synced", "pending")),
                Interview.starts >= int(now.timestamp()), Interview.remote.not_in(known),
            ).limit(6)))
        for remote in missing:
            event = lookup(state, owner, selected, remote)
            events.append(event or {"id": remote, "status": "cancelled"})
        with write(state.engine) as db:
            for event in events:
                row = db.scalar(select(Interview).where(
                    Interview.owner == owner, Interview.calendar_id == selected, Interview.remote == event["id"]))
                if event.get("status") == "cancelled":
                    if row and row.state != "cancelled":
                        row.state, row.revision = "cancelled", row.revision + 1
                        touched += 1
                    continue
                if not row and not any(term in fold(event.get("summary", "")) for term in ("interview", "entretien", "technical test", "test technique", "coding test")):
                    continue
                if row and row.state == "draft":
                    continue
                if row and row.etag == event.get("etag"):
                    continue
                try:
                    parsed = import_remote(event, zone_name)
                except (ValueError, HTTPException):
                    continue
                if not parsed:
                    continue
                details, start, end, marker = parsed
                if row is None:
                    row = Interview(owner=owner, calendar_id=selected, remote=event["id"], uid=uuid4().hex,
                                    revision=0, details={}, state="external")
                    db.add(row)
                if row.state != "pending":
                    # Keep recruiting labels and private notes for events created here.
                    if marker == row.uid:
                        details.update(company=row.details["company"], position=row.details["position"],
                                       kind=row.details["kind"], notes=row.details["notes"])
                    row.details, row.starts, row.ends = details, start, end
                else:
                    row.details = row.details | {"calendar_change": "Google Calendar changed while local edits were pending. Review the external event before publishing."}
                row.etag, row.revision = event.get("etag"), row.revision + 1
                touched += 1
        return {"updated": touched, "partial": bool(page.get("nextPageToken"))}
