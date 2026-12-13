import hashlib
import json
import re
from email.utils import parseaddr
from typing import Literal
from urllib.parse import quote

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.applications.models import Application
from app.applications.workflow import write
from app.discovery.models import Job
from app.documents.api import read_document, filename, metadata, recruiter_filename
from app.documents.models import Document
from app.documents.content import email_parts
from app.profile.store import verified_entries
from app.gmail.classify import BROADCAST, CATEGORIES, broadcast_category, inspect_message, reply_draft
from app.gmail.models import Mailbox, Message, Outgoing

router = APIRouter(prefix="/api/profile/gmail", tags=["Gmail"])


def account(request):
    value = request.app.state.gmail.status()["account"]
    if not value:
        raise HTTPException(409, "Connect Gmail first.")
    return value


def owned(db, model, key, owner):
    row = db.get(model, key)
    if row is None or row.account != owner:
        raise HTTPException(404, "Record unavailable.")
    return row


def access(request):
    try:
        return request.app.state.gmail.access()
    except Exception:
        raise HTTPException(
            409, "Reconnect Gmail with the required permission."
        ) from None


@router.get("/status")
def status(request: Request):
    try:
        info = request.app.state.gmail.status()
    except Exception:
        raise HTTPException(
            503, "Check local Gmail credential file permissions."
        ) from None
    with Session(request.app.state.engine) as db:
        box = db.get(Mailbox, info["account"]) if info["account"] else None
        return info | {
            "sync_error": box.error if box else None,
            "more": bool(box and (box.cursor.get("page") or box.cursor.get("offset"))),
        }


@router.post("/connect")
def connect(request: Request, permission: Literal["read"] = "read"):
    try:
        return {"url": request.app.state.gmail.begin()}
    except Exception:
        raise HTTPException(
            422,
            "Install a private Desktop OAuth client file in the workspace gmail directory.",
        ) from None


@router.post("/disconnect")
def disconnect(request: Request):
    with request.app.state.gmail_ops:
        request.app.state.gmail.disconnect()
    return {"connected": False}


@router.post("/sync")
def sync(request: Request):
    state = request.app.state
    if not state.gmail_ops.acquire(blocking=False):
        raise HTTPException(409, "Gmail is busy.")
    try:
        owner, token = access(request)
        with Session(state.engine) as db:
            box = db.get(Mailbox, owner)
            cursor = dict(box.cursor) if box else {}
        call = state.gmail.call
        if not cursor:
            cursor = {
                "initial": True,
                "history": call(token, "GET", "/profile")["historyId"],
            }
        params = {"maxResults": 10}
        if cursor.get("page"):
            params["pageToken"] = cursor["page"]
        if cursor.get("initial"):
            page = call(
                token,
                "GET",
                "/messages",
                params=params | {"q": "in:inbox newer_than:30d"},
            )
            ids = [m["id"] for m in page.get("messages", [])]
        else:
            try:
                page = call(
                    token,
                    "GET",
                    "/history",
                    params=params
                    | {
                        "startHistoryId": cursor["history"],
                        "historyTypes": "messageAdded",
                    },
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code != 404:
                    raise
                with write(state.engine) as db:
                    db.get(Mailbox, owner).cursor = {}
                raise HTTPException(
                    409,
                    "Mailbox history expired. Sync again to rescan the last 30 days.",
                ) from None
            ids = [
                m["message"]["id"]
                for h in page.get("history", [])
                for m in h.get("messagesAdded", [])
            ]
        with Session(state.engine) as db:
            apps = db.execute(
                select(Application, Job).join(Job, Job.id == Application.job_id)
            ).all()
        messages = []
        # Process large history records in small resumable chunks.
        ids = list(dict.fromkeys(ids))
        offset = cursor.get("offset", 0)
        for key in ids[offset : offset + 10]:
            try:
                raw = call(
                    token,
                    "GET",
                    "/messages/" + quote(key, safe=""),
                    params={
                        "format": "full",
                        "fields": "id,threadId,labelIds,internalDate,snippet,payload/headers",
                    },
                )
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 404:
                    continue
                raise
            labels = raw.get("labelIds", [])
            if "INBOX" not in labels or "SENT" in labels:
                continue
            fields = inspect_message(raw, apps)
            if fields:
                messages.append(
                    dict(account=owner, remote=key, thread=raw["threadId"], **fields)
                )
        if offset + 10 < len(ids):
            cursor["offset"] = offset + 10
        elif page.get("nextPageToken"):
            cursor = cursor | {"page": page["nextPageToken"], "offset": 0}
        else:
            cursor = {"history": page.get("historyId", cursor["history"])}
        with write(state.engine) as db:
            added = 0
            for fields in messages:
                if not db.scalar(
                    select(Message.id).where(
                        Message.account == owner, Message.remote == fields["remote"]
                    )
                ):
                    db.add(Message(**fields))
                    added += 1
            db.merge(Mailbox(account=owner, cursor=cursor, error=None))
        return {
            "added": added,
            "scanned": min(10, max(0, len(ids) - offset)),
            "more": bool(cursor.get("page") or cursor.get("offset")),
        }
    except HTTPException:
        raise
    except Exception:
        if "owner" in locals():
            with write(state.engine) as db:
                box = db.get(Mailbox, owner)
                if not box:
                    box = Mailbox(account=owner, cursor={})
                    db.add(box)
                box.error = "Sync failed. Check the connection and retry."
        raise HTTPException(
            502, "Gmail sync failed. The last committed checkpoint is preserved."
        ) from None
    finally:
        state.gmail_ops.release()


def legacy_broadcast(message):
    if message.category not in {"interview", "job_alert"}:
        return None
    category = broadcast_category(message.sender, message.subject, message.excerpt, {})
    return category if category and category != message.category else None


@router.get("/messages")
def messages(request: Request, before: int | None = None):
    stmt = (
        select(Message)
        .where(Message.account == account(request), Message.category != "unrelated")
        .order_by(Message.id.desc())
        .limit(30)
    )
    if before:
        stmt = stmt.where(Message.id < before)
    with Session(request.app.state.engine) as db:
        return [
            {
                k: getattr(m, k)
                for k in (
                    "id",
                    "sender",
                    "subject",
                    "excerpt",
                    "received",
                    "category",
                    "confirmed",
                    "application_id",
                    "facts",
                )
            } | {"suggested_broadcast_category": legacy_broadcast(m)}
            for m in db.scalars(stmt)
        ]


class Review(BaseModel):
    category: str
    application_id: int | None = None


@router.post("/messages/{key}/apply-broadcast-category")
def apply_broadcast_category(key: int, request: Request):
    with write(request.app.state.engine) as db:
        message = owned(db, Message, key, account(request))
        if not (category := legacy_broadcast(message)):
            raise HTTPException(409, "No current broadcast classification to apply.")
        message.category, message.confirmed, message.application_id = category, True, None
        message.facts = {key: value for key, value in message.facts.items()
                         if key not in {"company", "position", "schedule"}}
    return {"category": category}


@router.post("/messages/{key}/review")
def review(key: int, body: Review, request: Request):
    if body.category not in CATEGORIES:
        raise HTTPException(422, "Unknown classification.")
    with write(request.app.state.engine) as db:
        m = owned(db, Message, key, account(request))
        if body.category == "unrelated":
            # Keep only a replay tombstone so synchronization cannot restore discarded mail.
            m.category, m.confirmed, m.application_id = "unrelated", True, None
            m.sender, m.subject, m.excerpt, m.facts = "", "", "", {}
            return {"reviewed": True}
        if body.application_id and not db.get(Application, body.application_id):
            raise HTTPException(404, "Application unavailable.")
        m.category, m.application_id, m.confirmed = (
            body.category,
            body.application_id,
            True,
        )
        app = db.get(Application, m.application_id) if m.application_id else None
        job = db.get(Job, app.job_id) if app else None
        m.facts = m.facts | {
            "company": job.company if job else "",
            "position": job.title if job else "",
        }
    return {"reviewed": True}


@router.post("/messages/{key}/suggest")
async def suggest(key: int, request: Request):
    with Session(request.app.state.engine) as db:
        m = owned(db, Message, key, account(request))
        evidence = [m.subject[:160], m.excerpt[:600]]
        category = m.category
        if category in (BROADCAST | {"unrelated"}):
            raise HTTPException(422, "Choose a recruitment conversation.")
    candidates = (
        [item for item in CATEGORIES if item not in (BROADCAST | {"uncertain", "unrelated"})]
        if category == "uncertain"
        else [
            "Thank you for your message. I will review the details and follow up.",
            "Thank you for the update. Could you share the next steps?",
        ]
    )
    lock = request.app.state.suggestion_lock
    if lock.locked():
        raise HTTPException(409, "Local inference is busy.")
    async with lock:
        try:
            result = await request.app.state.provider.select(candidates, evidence)
            suggestion = next(x for x in result if x in candidates)
            source = "Ollama"
        except Exception:
            suggestion = "uncertain" if category == "uncertain" else candidates[0]
            source = "Rules"
    return {
        "suggestion": suggestion,
        "source": source,
        "kind": "category" if category == "uncertain" else "reply",
    }


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipients: list[str] = Field(default_factory=list, max_length=8)
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=16000)
    attachments: list[int] = Field(default_factory=list, max_length=2)
    application_id: int | None = None
    message_id: int | None = None

    @field_validator("recipients")
    @classmethod
    def addresses(cls, values):
        if any(
            not re.fullmatch(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}", s)
            or len(s) > 254
            for s in values
        ) or len({value.casefold() for value in values}) != len(values):
            raise ValueError("Enter distinct email addresses.")
        return values

    @field_validator("subject")
    @classmethod
    def single_line(cls, value):
        if any(ord(c) < 32 for c in value):
            raise ValueError("Enter one subject line.")
        return value


def material(db, owner, content, request):
    if not (content.application_id or content.message_id):
        raise HTTPException(422, "Choose an application or recruiter message.")
    app = (
        db.get(Application, content.application_id) if content.application_id else None
    )
    if content.application_id and not app:
        raise HTTPException(404, "Application unavailable.")
    thread = reference = None
    if content.message_id:
        original = owned(db, Message, content.message_id, owner)
        if content.subject == reply_subject(original.subject):
            reference = original.facts.get("reference")
        if reference:
            thread = original.thread
        if original.category in (BROADCAST | {"unrelated"}) or original.application_id != content.application_id:
            raise HTTPException(409, "Review the message association before replying.")
    manifest = []
    kinds = set()
    job = db.get(Job, app.job_id) if app else None
    candidate = app.contents["name"] if app else ""
    if content.attachments and not candidate:
        candidate = next((row.value for row in verified_entries(db, {"name"})), "")
    for key in content.attachments:
        d = db.get(Document, key)
        if (
            not app
            or not d
            or d.deleted
            or d.job_id != app.job_id
            or d.kind not in ("cv", "letter")
        ):
            raise HTTPException(
                422, "Choose a tailored CV or motivation letter for this application."
            )
        if d.kind in kinds:
            raise HTTPException(422, "Choose at most one CV and one motivation letter.")
        kinds.add(d.kind)
        pdf = d.kind == "cv" or bool(d.pdf_sha256)
        data = read_document(d, request, pdf=bool(d.pdf_sha256))
        name = (
            recruiter_filename(candidate, d.kind, job.company)
            if d.input_revision and pdf else filename(d)
        )
        manifest.append({
            "id": key, "version": d.version, "filename": name,
            "sha256": hashlib.sha256(data).hexdigest(),
        })
    review = {
        "account": owner,
        "content": content.model_dump(),
        "files": manifest,
        "thread": thread,
        "reference": reference,
    }
    digest = hashlib.sha256(json.dumps(review, sort_keys=True).encode()).hexdigest()
    return review, digest


def reply_subject(subject: str) -> str:
    return (subject if subject.lower().startswith("re:") else "Re: " + subject)[:300]


@router.get("/compose")
def compose(
    request: Request, application_id: int | None = None, message_id: int | None = None,
    mode: Literal["application", "spontaneous", "follow_up"] = "application",
):
    owner = account(request)
    with Session(request.app.state.engine) as db:
        m = owned(db, Message, message_id, owner) if message_id else None
        if m:
            if m.category in (BROADCAST | {"unrelated"}):
                raise HTTPException(422, "Choose a recruitment conversation.")
            application_id = m.application_id
        app = db.get(Application, application_id) if application_id else None
        job = db.get(Job, app.job_id) if app else None
        docs = (
            list(
                db.scalars(
                    select(Document)
                    .where(
                        Document.job_id == app.job_id,
                        Document.deleted.is_(False),
                        Document.kind.in_(["cv", "letter"]),
                    )
                    .order_by(Document.id.desc())
                    .limit(60)
                )
            )
            if app
            else []
        )
        if app and not m:
            present = {doc.id for doc in docs}
            for key in (app.cv_id, app.letter_id):
                if key and key not in present:
                    doc = db.get(Document, key)
                    if doc and not doc.deleted and doc.job_id == app.job_id:
                        docs.append(doc)
        default = reply_draft(m.category, m.subject + " " + m.excerpt,
                              app.contents.get("language") if app else None) if m else ""
        subject, message = email_parts(
            app.contents["message"] if app else "",
            ("Candidature — " if app and app.contents["language"] == "fr" else "Application — ") + job.title if job else "",
        )
        if mode != "application":
            if not app or not job or m:
                raise HTTPException(422, "Choose an application for this draft.")
            french = app.contents["language"] == "fr"
            closing = ("Cordialement," if french else "Kind regards,") + "\n" + app.contents["name"]
            greeting = "Madame, Monsieur," if french else "Dear hiring team,"
            if mode == "follow_up":
                if not app.submitted:
                    raise HTTPException(422, "Record the manual submission before drafting a follow-up.")
                subject = ("Suivi de candidature — " if french else "Application follow-up — ") + job.title
                paragraph = (f"Je me permets de revenir vers vous au sujet de ma candidature pour « {job.title} ». "
                             "Je reste à votre disposition pour tout complément d’information."
                             if french else f"I am following up on my application for {job.title}. "
                             "I would be happy to provide any additional information.")
            else:
                subject = "Candidature spontanée — Stage" if french else "Internship inquiry"
                employer = job.company.strip()
                paragraph = (f"Je souhaite savoir si {employer} accueille actuellement des stagiaires. "
                             "Je serais heureux d’échanger sur vos besoins et sur mon parcours."
                             if french else f"I am writing to ask about internship opportunities at {employer}. "
                             "I would welcome the opportunity to discuss how my background could support your team.")
                if not employer:
                    raise HTTPException(422, "Add the employer before drafting an internship inquiry.")
            message = "\n\n".join((greeting, paragraph, closing))
        return dict(
            application_id=application_id,
            message_id=message_id,
            recipients=[parseaddr(m.sender)[1]] if m else [],
            subject=reply_subject(m.subject) if m else subject[:300],
            body=default if m else message,
            attachments=[
                d.id
                for d in docs
                if app and not m and mode == "application" and d.id in (app.cv_id, app.letter_id)
            ],
            documents=[metadata(d) for d in docs],
        )


@router.post("/drafts")
def save(body: Content, request: Request):
    owner = account(request)
    with write(request.app.state.engine) as db:
        preview, digest = material(db, owner, body, request)
        row = Outgoing(
            account=owner,
            application_id=body.application_id,
            message_id=body.message_id,
            revision=1,
            content=body.model_dump(),
            state="draft",
            digest=digest,
        )
        db.add(row)
        db.flush()
        return {"id": row.id, "revision": row.revision, "preview": preview, "digest": digest}


@router.post("/drafts/{key}/edit")
def edit(key: int, revision: int, body: Content, request: Request):
    owner = account(request)
    with write(request.app.state.engine) as db:
        row = owned(db, Outgoing, key, owner)
        if row.revision != revision or row.state not in ("draft", "approved"):
            raise HTTPException(409, "Draft changed. Reopen the latest version.")
        preview, digest = material(db, owner, body, request)
        row.revision += 1
        row.content, row.digest, row.state = body.model_dump(), digest, "draft"
        row.application_id, row.message_id = body.application_id, body.message_id
        return {"id": key, "revision": row.revision, "preview": preview, "digest": digest}


@router.get("/drafts")
def drafts(request: Request):
    with Session(request.app.state.engine) as db:
        return [
            dict(
                id=r.id, revision=r.revision, subject=r.content["subject"], state=r.state, content=r.content
            )
            for r in db.scalars(
                select(Outgoing)
                .where(Outgoing.account == account(request))
                .order_by(Outgoing.id.desc())
                .limit(30)
            )
        ]


@router.get("/stats")
def stats(request: Request):
    owner = request.app.state.gmail.status()["account"]
    with Session(request.app.state.engine) as db:
        return {
            "confirmed": db.scalar(
                select(func.count(Message.id)).where(
                    Message.account == owner,
                    Message.confirmed.is_(True),
                    Message.category.not_in(BROADCAST | {"confirmation", "uncertain", "unrelated"}),
                )
            )
            if owner
            else None
        }
