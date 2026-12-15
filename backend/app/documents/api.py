from datetime import UTC, datetime
import hashlib
import json
import os
import stat
import re
import unicodedata
from pathlib import Path
from uuid import UUID, uuid4
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, or_, select, text
from app.applications.models import Application
from sqlalchemy.orm import Session

from app.discovery.models import Job
from app.documents.content import (
    Generation,
    Options,
    SECTIONS,
    build_plan,
    cv_data,
    draft,
    selection,
    localization_review,
)
from app.documents.models import Document
from app.documents.knowledge import PreferenceEdit, WritingPreference, preference, retrieve, rules
from app.documents.render import render_pdf
from app.documents.quality import document_quality, layout_warnings, pdf_pages, public_text, quality_review
from app.profile.store import verified_entries
from app.matching.rules import VERSION as MATCH_VERSION, evaluate
from app.profile.languages import needs_language_review

router = APIRouter(prefix="/api/profile/documents", tags=["Documents"])


def inputs(db, options):
    job = db.get(Job, options.job_id) if options.job_id else None
    if options.job_id and not job:
        raise HTTPException(404, "Internship not found")
    records = verified_entries(
        db, SECTIONS | {"destination", "duration", "availability"}
    )
    context = [job.title, job.company, job.location, job.description] if job else None
    checksum = hashlib.sha256(
        json.dumps(
            ["document-v7", MATCH_VERSION, retrieve(job, options.language)["version"], preference(db).style, context, [r.model_dump() for r in records]], sort_keys=True
        ).encode()
    ).hexdigest()
    return job, records, checksum


def metadata(row):
    return {
        k: getattr(row, k)
        for k in ("id", "version", "kind", "language", "template", "job_id", "created")
    } | {
        "pdf_available": row.kind == "cv" or bool(row.pdf_sha256),
        "quality_issues": quality_review(row)["blocking"],
        "quality_suggestions": quality_review(row)["suggestions"],
        "evidence_references": quality_review(row)["references"],
    }


def root(request):
    directory = Path(request.app.state.engine.url.database).parent / "documents"
    directory.mkdir(mode=0o700, exist_ok=True)
    if (
        directory.is_symlink()
        or not directory.is_dir()
        or directory.stat().st_mode & 0o077
    ):
        raise HTTPException(503, "Document storage requires a private directory")
    return directory


def filename(row):
    return f"{row.kind}-{row.language}-v{row.version}." + (
        "pdf" if row.kind == "cv" else "txt"
    )


def recruiter_filename(name: str, kind: str, company: str, extension: str = "pdf"):
    def safe_part(value, fallback):
        ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
        return re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-")[:45].rstrip("-") or fallback

    label = {"cv": "CV", "letter": "Motivation-Letter"}[kind]
    return f"{safe_part(name, 'Candidate')}_{label}_{safe_part(company, 'Employer')}.{extension}"


def write_file(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(data)


@router.get("/writing-preference")
def get_writing_preference(request: Request):
    with Session(request.app.state.engine) as db:
        return preference(db)


@router.post("/writing-preference")
def save_writing_preference(body: PreferenceEdit, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        previous = preference(db)
        if previous.revision != body.revision:
            raise HTTPException(409, "Writing preference changed. Reload first.")
        db.merge(WritingPreference(id=1, revision=body.revision + 1, style=body.style))
        return PreferenceEdit(revision=body.revision + 1, style=body.style)


def wording_warnings(options, chosen, plan):
    if options.kind != "cv" and plan.evidence:
        return []
    missing = set(localization_review(chosen, options.language))
    candidates = [r.value.split("|", 1)[0].strip() for r in chosen if r.id in missing]
    if not candidates:
        return []
    language = "French" if options.language == "fr" else "English"
    return [f"Add reviewed {language} wording for " + ", ".join(candidates)
            + ". For projects and experience, describe the candidate’s own contribution and any team or AI-assisted scope."]


@router.post("/draft")
def prepare(options: Options, request: Request):
    with Session(request.app.state.engine) as db:
        job, records, revision = inputs(db, options)
        analysis = evaluate(job, records) if job else None
        records = [r for r in records if r.section in SECTIONS]
        reasons = selection(records, job, analysis, language=options.language, kind=options.kind)
        selected = list(reasons)
        indexed = {r.id: r for r in records}
        chosen = [indexed[i] for i in selected]
        style = preference(db).style
        plan = build_plan(options, chosen, job, style=style)
        value = draft(options, chosen, job, style=style, plan=plan) if options.kind != "cv" else None
        blockers, _ = document_quality(options, chosen, job, plan, text=value or "",
                                         limits=rules()["documents"][options.kind]) if value else ([], [])
        if options.kind != "cv":
            blockers.extend(wording_warnings(options, chosen, plan))
        return dict(
            revision=revision,
            entries=records,
            selected=selected,
            reasons=reasons,
            knowledge=retrieve(job, options.language, options.kind),
            evidence_references=plan.references(options.kind),
            localization_review=localization_review(records, options.language),
            language_review=[r.id for r in records if r.section == "language" and needs_language_review(r.value)],
            draft=value,
            draft_warnings=blockers,
        )


@router.post("", status_code=201)
async def generate(options: Generation, request: Request):
    state = request.app.state
    if state.document_lock.locked():
        raise HTTPException(409, "Document generation is busy")
    async with state.document_lock:
        with Session(state.engine) as db:
            job, records, revision = inputs(db, options)
            if revision != options.revision:
                raise HTTPException(
                    409, "Profile or job changed. Prepare a fresh draft."
                )
            indexed = {r.id: r for r in records if r.section in SECTIONS}
            if (
                len(options.entries) != len(set(options.entries))
                or not set(options.entries) <= indexed.keys()
            ):
                raise HTTPException(422, "Select distinct verified profile entries")
            chosen = [indexed[i] for i in options.entries]
            plan = build_plan(options, chosen, job, style=preference(db).style)
            payload = None
            edited = False
            value = ""
            if options.kind == "cv":
                if not any(r.section == "name" for r in chosen):
                    raise HTTPException(422, "Select a verified name for the CV")
                payload = cv_data(options, chosen, job, plan=plan)
                if not payload["cv"]["sections"]:
                    raise HTTPException(422, "Select at least one CV section")
            else:
                generated = draft(options, chosen, job, plan=plan)
                value = options.draft or generated
                edited = bool(options.draft and options.draft.strip() != generated)
                if not public_text(value):
                    raise HTTPException(422, "Remove private notes, unresolved placeholders and raw field separators.")
                data = value.encode()
            issues, suggestions = document_quality(
                options, chosen, job, plan, payload=payload, text=value, edited=edited,
                limits=rules()["documents"][options.kind],
            )
            issues.extend(wording_warnings(options, chosen, plan))
            references = {} if edited else plan.references(options.kind)
        directory = root(request)
        pdf = None
        if options.kind in {"cv", "letter"}:
            try:
                if options.kind == "cv":
                    data = await render_pdf(payload, directory)
                    pages = await pdf_pages(data)
                    if len(pages) > 1 and not options.template.endswith("-compact"):
                        compact = options.model_copy(update={"template": "engineeringresumes-compact"})
                        shorter = await render_pdf(cv_data(compact, chosen, job, plan=plan), directory)
                        shorter_pages = await pdf_pages(shorter)
                        if len(shorter_pages) < len(pages):
                            data, pages = shorter, shorter_pages
                    issues.extend(layout_warnings(pages, options.kind))
                else:
                    header = [record.value for section in ("name", "email", "phone")
                              for record in chosen if record.section == section and public_text(record.value)]
                    pdf = await render_pdf({
                        "letter": value, "header": header, "employer": plan.employer, "language": options.language,
                        "date": datetime.now(UTC).date().isoformat(),
                    }, directory)
                    issues.extend(layout_warnings(await pdf_pages(pdf), options.kind))
            except (ValueError, TimeoutError, OSError):
                raise HTTPException(
                    422,
                    "RenderCV could not render these entries. Review contact fields and try again.",
                ) from None
        token = uuid4().hex
        path = directory / token
        companion = path.with_suffix(".pdf")
        series = f"{options.job_id or 0}:{options.kind}:{options.language}"
        try:
            with Session(state.engine) as db, db.begin():
                db.execute(text("BEGIN IMMEDIATE"))
                if inputs(db, options)[2] != revision:
                    raise HTTPException(
                        409,
                        "Profile or job changed during generation. Prepare a fresh draft.",
                    )
                version = (
                    db.scalar(
                        select(func.max(Document.version)).where(
                            Document.series == series
                        )
                    )
                    or 0
                )
                row = Document(
                    token=token,
                    series=series,
                    version=version + 1,
                    kind=options.kind,
                    language=options.language,
                    template=options.template,
                    job_id=options.job_id,
                    created=datetime.now(UTC),
                    input_revision=revision,
                    quality_issues={"blocking": issues, "suggestions": suggestions, "references": references},
                    pdf_sha256=hashlib.sha256(pdf).hexdigest() if pdf else None,
                )
                write_file(path, data)
                if pdf is not None:
                    write_file(companion, pdf)
                db.add(row)
                db.flush()
                result = metadata(row)
        except Exception:
            path.unlink(missing_ok=True)
            companion.unlink(missing_ok=True)
            raise
        return result


@router.get("")
def history(request: Request, before: int | None = None):
    stmt = (
        select(Document)
        .where(Document.deleted.is_(False))
        .order_by(Document.id.desc())
        .limit(20)
    )
    if before is not None:
        stmt = stmt.where(Document.id < before)
    with Session(request.app.state.engine) as db:
        return [metadata(row) for row in db.scalars(stmt)]


def get_document(db, key):
    row = db.get(Document, key)
    if row is None or row.deleted:
        raise HTTPException(404, "Document not found")
    return row


def read_document(row, request, *, pdf=False):
    try:
        path = root(request) / UUID(row.token).hex
        if pdf:
            path = path.with_suffix(".pdf")
        with os.fdopen(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
        ) as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise OSError
            data = handle.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            raise OSError
    except (OSError, ValueError):
        raise HTTPException(404, "Document file unavailable") from None
    if pdf and hashlib.sha256(data).hexdigest() != row.pdf_sha256:
        raise HTTPException(409, "The saved letter PDF has changed. Generate a new version.")
    return data


@router.get("/{key}/file")
async def file(key: int, request: Request, download: bool = False, format: Literal["pdf", "text"] | None = None):
    state = request.app.state
    with Session(state.engine) as db:
        row = get_document(db, key)
        stored_pdf = format == "pdf" and row.kind == "letter" and bool(row.pdf_sha256)
        data, name, kind = read_document(row, request, pdf=stored_pdf), filename(row), row.kind
    if stored_pdf:
        name = name.removesuffix(".txt") + ".pdf"
    elif format == "pdf" and kind == "letter":
        if state.document_lock.locked():
            raise HTTPException(409, "Document generation is busy")
        async with state.document_lock:
            try:
                data = await render_pdf({"letter": data.decode()}, root(request))
            except (ValueError, TimeoutError, OSError):
                raise HTTPException(422, "Could not render the letter PDF") from None
        name = name.removesuffix(".txt") + ".pdf"
    return Response(
        data,
        media_type="application/pdf" if name.endswith(".pdf") else "text/plain",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{"attachment" if download else "inline"}; filename="{name}"',
        },
    )


@router.post("/{key}/delete", status_code=204)
def delete(key: int, request: Request):
    with Session(request.app.state.engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        row = get_document(db, key)
        if db.scalar(
            select(Application.id)
            .where(
                or_(
                    Application.cv_id == key,
                    Application.letter_id == key,
                    Application.email_id == key,
                )
            )
            .limit(1)
        ):
            raise HTTPException(409, "This version is attached to an application.")
        if db.scalar(text(
            "SELECT 1 FROM application_event, json_each(approval, '$.package.documents') AS item "
            "WHERE json_extract(item.value, '$.id') = :key LIMIT 1"
        ), {"key": key}):
            raise HTTPException(409, "This version belongs to a historical application approval.")
        path = root(request) / UUID(row.token).hex
        path.unlink(missing_ok=True)
        if row.pdf_sha256:
            path.with_suffix(".pdf").unlink(missing_ok=True)
        row.deleted = True
