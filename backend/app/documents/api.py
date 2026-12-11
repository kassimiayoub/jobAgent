from datetime import UTC, datetime
import hashlib
import json
import os
import stat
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
    cv_data,
    draft,
    selection,
    localization_review,
)
from app.documents.models import Document
from app.documents.render import render_pdf
from app.profile.store import verified_entries
from app.profile.languages import needs_language_review

router = APIRouter(prefix="/api/profile/documents", tags=["Documents"])


def inputs(db, options):
    job = db.get(Job, options.job_id) if options.job_id else None
    if options.job_id and not job:
        raise HTTPException(404, "Internship not found")
    records = verified_entries(
        db, SECTIONS | {"destination", "duration", "availability"}
    )
    context = [job.title, job.company, job.description, job.analysis] if job else None
    checksum = hashlib.sha256(
        json.dumps(
            ["document-v2", context, [r.model_dump() for r in records]], sort_keys=True
        ).encode()
    ).hexdigest()
    return job, [r for r in records if r.section in SECTIONS], checksum


def metadata(row):
    return {
        k: getattr(row, k)
        for k in ("id", "version", "kind", "language", "template", "job_id", "created")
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


@router.post("/draft")
def prepare(options: Options, request: Request):
    with Session(request.app.state.engine) as db:
        job, records, revision = inputs(db, options)
        reasons = selection(records, job, job.analysis if job else None)
        selected = list(reasons)
        indexed = {r.id: r for r in records}
        return dict(
            revision=revision,
            entries=records,
            selected=selected,
            reasons=reasons,
            localization_review=localization_review(records, options.language),
            language_review=[r.id for r in records if r.section == "language" and needs_language_review(r.value)],
            draft=draft(options, [indexed[i] for i in selected], job)
            if options.kind != "cv"
            else None,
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
            indexed = {r.id: r for r in records}
            if (
                len(options.entries) != len(set(options.entries))
                or not set(options.entries) <= indexed.keys()
            ):
                raise HTTPException(422, "Select distinct verified profile entries")
            chosen = [indexed[i] for i in options.entries]
            if options.kind == "cv":
                if not any(r.section == "name" for r in chosen):
                    raise HTTPException(422, "Select a verified name for the CV")
                payload = cv_data(options, chosen, job)
                if not payload["cv"]["sections"]:
                    raise HTTPException(422, "Select at least one CV section")
            else:
                data = (options.draft or draft(options, chosen, job)).encode()
        directory = root(request)
        if options.kind == "cv":
            try:
                data = await render_pdf(payload, directory)
            except (ValueError, TimeoutError, OSError):
                raise HTTPException(
                    422,
                    "RenderCV could not render these entries. Review contact fields and try again.",
                ) from None
        token = uuid4().hex
        path = directory / token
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
                )
                with os.fdopen(
                    os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
                ) as file:
                    file.write(data)
                db.add(row)
                db.flush()
                result = metadata(row)
        except Exception:
            path.unlink(missing_ok=True)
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


def read_document(row, request):
    try:
        path = root(request) / UUID(row.token).hex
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
    return data


@router.get("/{key}/file")
async def file(key: int, request: Request, download: bool = False, format: Literal["pdf", "text"] | None = None):
    state = request.app.state
    with Session(state.engine) as db:
        row = get_document(db, key)
        data, name, kind = read_document(row, request), filename(row), row.kind
    if format == "pdf" and kind == "letter":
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
        (root(request) / UUID(row.token).hex).unlink(missing_ok=True)
        row.deleted = True
