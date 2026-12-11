from datetime import UTC
import hashlib
from io import BytesIO
import json
import re
from zipfile import ZipFile

from fastapi import APIRouter, HTTPException, Request, Response, Query
from pydantic import Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.applications.models import Application, ApplicationEvent
from app.applications.workflow import (
    ATTACHMENTS,
    TRANSITIONS,
    Answer,
    Change,
    Edit,
    Input,
    Package,
    Revision,
    Status,
    attached,
    documents,
    get,
    missing,
    now,
    record,
    write,
)
from app.discovery.models import Job
from app.discovery.rules import fold, safe_url
from app.discovery.service import event
from app.documents import api as document_api
from app.documents.content import Generation, Options, draft, recommended
from app.profile.store import verified_entries

router = APIRouter(prefix="/api/profile/applications", tags=["Applications"])
RESPONSE_STATES = {
    "response_received",
    "technical_test",
    "interview_scheduled",
    "rejected",
    "accepted",
}


def timestamp(value):
    return value.replace(tzinfo=UTC) if value else None


def brief(app, job):
    return (
        {k: getattr(app, k) for k in ("id", "job_id", "url", "status")}
        | {
            k: timestamp(getattr(app, k))
            for k in ("created", "updated", "submitted", "responded")
        }
        | {"title": job.title, "company": job.company, "match_score": job.match_score}
    )


def answer_memory(db):
    return [
        Answer(question=r.value[:1000], answer=r.fields["answer"][:2000])
        for r in verified_entries(db, {"answer"})
        if r.fields.get("answer")
    ]


def seed(db, app, job, request):
    options = Options(job_id=job.id)
    _, rows, _ = document_api.inputs(db, options)
    indexed = {r.id: r for r in rows}
    relevant = [indexed[key] for key in recommended(rows, job, job.analysis)]
    documents_by_kind = {}
    available = documents(db, job.id)
    for doc in available:
        documents_by_kind.setdefault(doc.kind, doc)
    base = (
        documents_by_kind.get("cv")
        or documents_by_kind.get("letter")
        or documents_by_kind.get("email")
    )
    language = base.language if base else "en"
    texts = {}
    for field, kind in ATTACHMENTS.items():
        doc = next(
            (d for d in available if d.kind == kind and d.language == language),
            None,
        )
        setattr(app, field, doc.id if doc else None)
        if kind != "cv":
            texts[kind] = (
                document_api.read_document(doc, request).decode()
                if doc
                else draft(
                    Options(job_id=job.id, language=language, kind=kind), relevant, job,
                    attachments=kind == "email" and bool(app.cv_id or app.letter_id),
                )
            )
    verified = {fold(a.question).rstrip("?"): a.answer for a in answer_memory(db)}
    # Only explicit questions on their own line qualify for automatic prompting.
    questions = [
        line.strip(" -•\t")
        for line in job.description.splitlines()
        if line.strip().endswith("?") and 5 < len(line.strip()) <= 300
    ]
    contacts = {
        r.section: " ".join(r.value.split())[:300]
        for r in rows
        if r.section in {"name", "email", "phone"}
    }
    app.contents = Package(
        language=language,
        letter=texts["letter"],
        message=texts["email"],
        answers=[
            Answer(question=q, answer=verified.get(fold(q).rstrip("?"), ""))
            for q in dict.fromkeys(questions[:20])
        ],
        **contacts,
    ).model_dump()


def snapshot(db, app, request):
    files = []
    for doc in attached(db, app):
        data = document_api.read_document(doc, request)
        files.append((doc, data))
    envelope = {
        "id": app.id,
        "job_id": app.job_id,
        "action": "manual_application",
        "url": app.url,
        "contents": app.contents,
        "documents": [
            {
                "id": d.id,
                "kind": d.kind,
                "version": d.version,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
            for d, data in files
        ],
    }
    digest = hashlib.sha256(json.dumps(envelope, sort_keys=True).encode()).hexdigest()
    return envelope, digest, files


class Start(Input):
    job_id: int = Field(gt=0)


@router.post("")
def start(body: Start, request: Request):
    with write(request.app.state.engine) as db:
        job = db.get(Job, body.job_id)
        if job is None or not safe_url(job.url):
            raise HTTPException(404, "Internship with an application link not found.")
        existing = db.scalar(select(Application).where(Application.job_id == job.id))
        if existing:
            return {"id": existing.id}
        app = Application(
            job_id=job.id,
            url=job.url,
            status="shortlisted",
            revision=0,
            contents=Package().model_dump(),
            notes="",
            created=now(),
            updated=now(),
        )
        db.add(app)
        db.flush()
        record(db, app, "Application shortlisted")
        event(db, "Application shortlisted")
        return {"id": app.id}


@router.get("/stats")
def stats(request: Request):
    with Session(request.app.state.engine) as db:

        def count(condition):
            return db.scalar(select(func.count(Application.id)).where(condition))

        applied = count(Application.submitted.is_not(None))
        responded = count(Application.responded.is_not(None))
        return dict(
            applied=applied,
            responded=responded,
            response_rate=round(100 * responded / applied) if applied else None,
            awaiting=count(Application.status == "awaiting_approval"),
            interviews=count(Application.status == "interview_scheduled"),
        )


@router.get("")
def search(
    request: Request,
    q: str = Query("", max_length=120),
    status: Status | None = None,
    before: int | None = Query(None, gt=0),
):
    stmt = (
        select(Application, Job)
        .join(Job, Job.id == Application.job_id)
        .order_by(Application.id.desc())
        .limit(31)
    )
    if before:
        stmt = stmt.where(Application.id < before)
    if status:
        stmt = stmt.where(Application.status == status)
    if q:
        stmt = stmt.where(
            or_(
                Job.title.icontains(q, autoescape=True),
                Job.company.icontains(q, autoescape=True),
            )
        )
    with Session(request.app.state.engine) as db:
        rows = list(db.execute(stmt))
        return {
            "items": [brief(app, job) for app, job in rows[:30]],
            "more": len(rows) > 30,
        }


@router.get("/{key}")
def detail(key: int, request: Request):
    with Session(request.app.state.engine) as db:
        app = get(db, key)
        history = list(
            db.scalars(
                select(ApplicationEvent)
                .where(ApplicationEvent.application_id == key)
                .order_by(ApplicationEvent.id.desc())
                .limit(100)
            )
        )
        available = {
            doc.id: doc for doc in [*documents(db, app.job_id), *attached(db, app)]
        }
        return brief(app, db.get_one(Job, app.job_id)) | {
            "revision": app.revision,
            "notes": app.notes,
            "contents": app.contents,
            "approval": app.approval["digest"] if app.approval else None,
            "documents": [document_api.metadata(doc) for doc in available.values()],
            "verified_answers": answer_memory(db),
            "missing": missing(app),
            "transitions": TRANSITIONS[app.status],
            **{field: getattr(app, field) for field in ATTACHMENTS},
            "history": [
                dict(
                    id=h.id,
                    created=timestamp(h.created),
                    status=h.status,
                    action=h.action,
                    detail=h.detail,
                )
                for h in history
            ],
        }


@router.post("/{key}/edit")
def edit(key: int, body: Edit, request: Request):
    with write(request.app.state.engine) as db:
        app = get(db, key, body.revision)
        if app.status != "preparing":
            raise HTTPException(
                409, "Return the application to preparation before editing."
            )
        app.contents = body.contents.model_dump()
        for field in ATTACHMENTS:
            setattr(app, field, getattr(body, field))
        attached(db, app)
        record(db, app, "Package edited")
        return {"revision": app.revision}


class Note(Revision):
    notes: str = Field(max_length=5000)


@router.post("/{key}/notes")
def notes(key: int, body: Note, request: Request):
    with write(request.app.state.engine) as db:
        app = get(db, key, body.revision)
        app.notes = body.notes
        record(db, app, "Notes updated")
        return {"revision": app.revision}


@router.post("/{key}/status")
def change(key: int, body: Change, request: Request):
    with write(request.app.state.engine) as db:
        app = get(db, key, body.revision)
        if body.status not in TRANSITIONS[app.status]:
            raise HTTPException(
                409, "That application status transition is unavailable."
            )
        approval = None
        if app.status == "shortlisted" and body.status == "preparing":
            seed(db, app, db.get_one(Job, app.job_id), request)
        if body.status in {"awaiting_approval", "approved"}:
            if gaps := missing(app):
                raise HTTPException(422, " ".join(gaps))
            envelope, digest, _ = snapshot(db, app, request)
            if body.status == "awaiting_approval":
                app.review_digest = digest
            if body.status == "approved":
                if app.review_digest != digest:
                    raise HTTPException(
                        409,
                        "Package changed. Return to preparation and review it again.",
                    )
                if not body.confirmed:
                    raise HTTPException(
                        422, "Confirm approval of the reviewed package."
                    )
                approval = app.approval = {"digest": digest, "package": envelope}
        if body.status == "applied":
            if not body.confirmed:
                raise HTTPException(422, "Confirm that you submitted this application.")
            if (
                not app.approval
                or snapshot(db, app, request)[1] != app.approval["digest"]
            ):
                raise HTTPException(
                    409, "The submitted package must match its approval."
                )
            app.submitted = now()
        if body.status == "preparing" or (
            body.status == "archived" and not app.submitted
        ):
            app.approval = None
            app.review_digest = None
        if body.status in RESPONSE_STATES and not app.responded:
            app.responded = now()
        app.status = body.status
        record(db, app, "Status updated", body.note.strip(), approval)
        event(db, "Application status updated")
        return {"revision": app.revision, "status": app.status}


@router.post("/{key}/generate-cv")
async def generate_cv(key: int, body: Revision, request: Request):
    with Session(request.app.state.engine) as db:
        app = get(db, key, body.revision)
        if app.status != "preparing" or app.cv_id:
            raise HTTPException(
                409,
                "Generate a CV while preparing an application without an attached CV.",
            )
        options = Options(job_id=app.job_id, language=app.contents["language"])
    prepared = document_api.prepare(options, request)
    created = await document_api.generate(
        Generation(
            **options.model_dump(),
            revision=prepared["revision"],
            entries=prepared["selected"],
        ),
        request,
    )
    with write(request.app.state.engine) as db:
        app = get(db, key, body.revision)
        app.cv_id = created["id"]
        record(db, app, "Tailored CV generated")
        return {"revision": app.revision}


@router.get("/{key}/package")
def download(key: int, request: Request):
    with Session(request.app.state.engine) as db:
        app = get(db, key)
        envelope, digest, files = snapshot(db, app, request)
        envelope["approval"] = (
            digest if app.approval and app.approval["digest"] == digest else None
        )
        archive = BytesIO()
        with ZipFile(archive, "w") as bundle:
            for doc, data in files:
                bundle.writestr(document_api.filename(doc), data)
            bundle.writestr("motivation-letter.txt", app.contents["letter"])
            bundle.writestr("application-email.txt", app.contents["message"])
            bundle.writestr(
                "screening-answers.txt",
                "\n\n".join(
                    a["question"] + "\n" + a["answer"] for a in app.contents["answers"]
                ),
            )
            bundle.writestr(
                "application.json", json.dumps(envelope, ensure_ascii=False, indent=2)
            )
        return Response(
            archive.getvalue(),
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="application-{key}.zip"',
                "X-Content-Type-Options": "nosniff",
            },
        )
