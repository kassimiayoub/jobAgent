from datetime import UTC
import hashlib
from io import BytesIO
import json
from typing import Literal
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
from app.documents.knowledge import preference
from app.documents.content import Generation, Options, draft, selection
from app.documents.quality import attachment_claims, quality_review
from app.profile.store import verified_entries
from app.documents.models import Document
from app.matching.api import inputs as match_inputs, matching_records, match_signature
from app.matching.rules import evaluate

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
        | {
            "title": job.title, "company": job.company, "location": job.location,
            "match_score": job.match_score,
            "documents_ready": {"cv": bool(app.cv_id), "letter": bool(app.letter_id)},
        }
    )


def answer_memory(db):
    return [
        Answer(question=r.value[:1000], answer=r.fields["answer"][:2000])
        for r in verified_entries(db, {"answer"})
        if r.fields.get("answer")
    ]


def suggestions(db, job_id, language, revision):
    result = {}
    for field, kind in ATTACHMENTS.items():
        query = select(Document).where(
            Document.job_id == job_id, Document.deleted.is_(False), Document.kind == kind,
            Document.language == language,
        )
        if kind == "letter":
            query = query.order_by(Document.pdf_sha256.is_not(None).desc())
        result[field] = db.scalar(query.order_by((Document.input_revision == revision).desc(), Document.id.desc()).limit(1))
    return result


def seed(db, app, job, request, *, selected=None, language=None):
    options = Options(job_id=job.id)
    _, rows, document_revision = document_api.inputs(db, options)
    indexed = {r.id: r for r in rows}
    analysis = evaluate(job, rows)
    documents_by_kind = {}
    available = documents(db, job.id)
    for doc in available:
        documents_by_kind.setdefault(doc.kind, doc)
    base = (
        documents_by_kind.get("cv")
        or documents_by_kind.get("letter")
        or documents_by_kind.get("email")
    )
    language = language or (base.language if base else "en")
    texts = {}
    suggested = selected if selected is not None else suggestions(db, job.id, language, document_revision)
    attachment_kinds = frozenset(
        kind for kind, doc in (("cv", suggested["cv_id"]), ("letter", suggested["letter_id"]))
        if doc and (kind == "cv" or doc.pdf_sha256)
    )
    for field, kind in ATTACHMENTS.items():
        doc = suggested[field]
        setattr(app, field, doc.id if doc else None)
        if kind != "cv":
            relevant = [indexed[key] for key in selection(rows, job, analysis, language=language, kind=kind)]
            texts[kind] = (
                document_api.read_document(doc, request).decode()
                if doc
                else draft(
                    Options(job_id=job.id, language=language, kind=kind, attachments=attachment_kinds), relevant, job, style=preference(db).style,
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
    manifest = []
    for doc in attached(db, app):
        data = document_api.read_document(doc, request)
        listing = {
            "id": doc.id, "kind": doc.kind, "version": doc.version,
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        pdf = document_api.read_document(doc, request, pdf=True) if doc.pdf_sha256 else None
        if pdf is not None:
            listing["pdf_sha256"] = hashlib.sha256(pdf).hexdigest()
        manifest.append(listing)
        files.append((doc, data, pdf))
    envelope = {
        "id": app.id,
        "job_id": app.job_id,
        "action": "manual_application",
        "url": app.url,
        "contents": app.contents,
        "documents": manifest,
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
        if job.unavailable:
            raise HTTPException(409, "Verify availability before starting a new application.")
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
        records = matching_records(db)
        items = []
        for app, job in rows[:30]:
            item = brief(app, job)
            if job.match_score is not None and job.match_key != match_signature(job, records):
                item["match_score"] = None
            items.append(item)
        return {"items": items, "more": len(rows) > 30}



def quality_blockers(db, app):
    issues = {issue for doc in attached(db, app) for issue in quality_review(doc)["blocking"]}
    actual = {kind for kind, key in (("cv", app.cv_id), ("letter", app.letter_id))
              if key and (kind == "cv" or db.get_one(Document, key).pdf_sha256)}
    if attachment_claims(app.contents["message"]) - actual:
        issues.add("The application email mentions an attachment without a selected PDF version.")
    return sorted(issues)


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
        job, match_records, match_key = match_inputs(db, app.job_id)
        if db.get_one(Job, app.job_id).unavailable:
            raise HTTPException(409, "Verify availability before preparing this application.")
        options = Options(job_id=app.job_id, language=app.contents["language"])
        _, _, revision = document_api.inputs(db, options)
        recommended_docs = suggestions(db, app.job_id, options.language, revision)
        selected_docs = attached(db, app)
        available = {
            doc.id: doc for doc in [
                *documents(db, app.job_id), *selected_docs, *filter(None, recommended_docs.values()),
            ]
        }
        analysis_state = "current" if job.match_key == match_key else "outdated" if job.analysis else "missing"
        analysis = job.analysis if analysis_state == "current" else evaluate(job, match_records)
        gaps = missing(app)
        requirement_warnings = list(dict.fromkeys(analysis["concerns"] + analysis.get("unresolved_requirements", [])))
        quality_warnings = quality_blockers(db, app)
        warnings = quality_warnings + sorted({issue for doc in selected_docs for issue in quality_review(doc)["suggestions"]})
        if not app.letter_id:
            warnings.append("Generate or select a motivation letter PDF if the employer requests one.")
        for doc in selected_docs:
            if doc.kind == "letter":
                if not doc.pdf_sha256:
                    warnings.append("The selected letter is a legacy text version. Generate and select a PDF version for recruiter export.")
                if document_api.read_document(doc, request).decode() != app.contents["letter"]:
                    warnings.append("The editable motivation letter differs from the selected version. The export uses the selected version.")
        return brief(app, job) | {
            "match_score": job.match_score if analysis_state == "current" else None,
            "revision": app.revision,
            "notes": app.notes,
            "contents": app.contents,
            "approval": app.approval["digest"] if app.approval else None,
            "documents": [
                document_api.metadata(doc) | {
                    "freshness": "current" if doc.input_revision == revision else "outdated" if doc.input_revision else "untracked",
                    "suggested": any(candidate and candidate.id == doc.id for candidate in recommended_docs.values()),
                }
                for doc in available.values()
            ],
            "ready_for_review": app.status == "preparing" and not gaps and not quality_warnings and not requirement_warnings,
            "analysis_state": analysis_state,
            "requirements_to_review": requirement_warnings,
            "warnings": warnings,
            "quality_blockers": quality_warnings,
            "verified_answers": answer_memory(db),
            "missing": gaps,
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
        app.approval = app.review_digest = None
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


class ExternalSubmission(Revision):
    confirmed: Literal[True]


@router.post("/{key}/external-submission")
def external_submission(key: int, body: ExternalSubmission, request: Request):
    with write(request.app.state.engine) as db:
        app = get(db, key, body.revision)
        if app.status not in {"shortlisted", "preparing"} or app.submitted or app.approval:
            raise HTTPException(409, "This application already has a submission or is in a package approval flow.")
        app.status, app.submitted = "applied", now()
        app.review_digest = None
        record(db, app, "Owner recorded an external submission")
        event(db, "Application status updated")
        return {"revision": app.revision, "status": app.status}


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
            job = db.get_one(Job, app.job_id)
            if job.unavailable:
                raise HTTPException(409, "Verify availability before preparing this application.")
            seed(db, app, job, request)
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
                warnings = quality_blockers(db, app)
                if warnings and not body.acknowledge_quality:
                    raise HTTPException(422, "Acknowledge the current document quality warnings before approval.")
                approval = app.approval = {"digest": digest, "package": envelope}
                if warnings:
                    approval["quality_acknowledged"] = warnings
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
        if db.get_one(Job, app.job_id).unavailable:
            raise HTTPException(409, "Verify availability before preparing this application.")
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


@router.post("/{key}/generate-letter")
async def generate_letter(key: int, body: Revision, request: Request):
    with Session(request.app.state.engine) as db:
        app = get(db, key, body.revision)
        if app.status != "preparing" or not app.contents["letter"].strip():
            raise HTTPException(409, "Save a motivation letter draft while preparing the application.")
        if db.get_one(Job, app.job_id).unavailable:
            raise HTTPException(409, "Verify availability before preparing this application.")
        options = Options(job_id=app.job_id, language=app.contents["language"], kind="letter")
        content = app.contents["letter"]
    prepared = document_api.prepare(options, request)
    created = await document_api.generate(
        Generation(**options.model_dump(), revision=prepared["revision"],
                   entries=prepared["selected"], draft=content),
        request,
    )
    with write(request.app.state.engine) as db:
        app = get(db, key, body.revision)
        app.letter_id = created["id"]
        app.approval = app.review_digest = None
        record(db, app, "Motivation letter PDF generated")
        return {"revision": app.revision}


@router.get("/{key}/package")
def download(key: int, request: Request, scope: Literal["private", "recruiter"] = "private"):
    with Session(request.app.state.engine) as db:
        app = get(db, key)
        job = db.get_one(Job, app.job_id)
        envelope, digest, files = snapshot(db, app, request)
        envelope["approval"] = digest if app.approval and app.approval["digest"] == digest else None
        envelope["notes"] = app.notes
        envelope["status"] = app.status
        envelope["submitted"] = timestamp(app.submitted)
        if scope == "private":
            envelope["history"] = [
                {"created": timestamp(item.created), "status": item.status,
                 "action": item.action, "detail": item.detail, "approval": item.approval}
                for item in db.scalars(
                    select(ApplicationEvent).where(ApplicationEvent.application_id == app.id)
                    .order_by(ApplicationEvent.id.desc()).limit(100)
                )
            ]
        company = job.company
    archive = BytesIO()
    with ZipFile(archive, "w") as bundle:
        recruiter_count = 0
        for doc, raw, pdf in files:
            if doc.kind == "cv" or pdf is not None:
                name = document_api.recruiter_filename(app.contents["name"], doc.kind, company)
                prefix = "recruiter/" if scope == "private" else ""
                bundle.writestr(prefix + name, pdf if pdf is not None else raw)
                recruiter_count += 1
            elif scope == "private" and doc.kind == "letter":
                bundle.writestr("private/" + document_api.filename(doc), raw)
        if scope == "recruiter" and not recruiter_count:
            raise HTTPException(422, "Select a CV or motivation letter PDF before exporting.")
        if scope == "private":
            selected_letter = next((raw for doc, raw, pdf in files if doc.kind == "letter" and pdf is not None), None)
            if selected_letter and selected_letter.strip() != app.contents["letter"].strip().encode():
                envelope["selected_letter_text"] = selected_letter.decode()
            message = app.contents["message"].strip()
            if message:
                bundle.writestr("private/application-email.txt", app.contents["message"])
            saved_email = next((data for doc, data, _ in files if doc.kind == "email"), None)
            if saved_email and saved_email.strip() != message.encode():
                bundle.writestr("private/selected-email-version.txt", saved_email)
            answers = [a for a in app.contents["answers"] if a["answer"].strip()]
            if answers:
                bundle.writestr("private/screening-answers.txt", "\n\n".join(
                    a["question"] + "\n" + a["answer"] for a in answers
                ))
            bundle.writestr("private/application.json", json.dumps(envelope, ensure_ascii=False, indent=2, default=str))
    return Response(
        archive.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="application-{key}-{scope}.zip"',
            "X-Content-Type-Options": "nosniff",
        },
    )
