import asyncio
from hmac import compare_digest, digest
import secrets
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response, Security
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from app.profile import store
from app.profile.reference import Comparison, compare
from app.profile.imports import PDF_LIMIT, github_candidates, pdf_candidates
from app.profile.markdown import MARKDOWN_LIMIT, markdown_document, parse_markdown
from app.profile.suggestion import Suggestion, suggest_section
from app.profile.models import CV, Master
from app.profile.localization import SECTIONS, needs_wording, review_items
from app.profile.schema import Approve, CATALOG, Fact, GithubInput, Input, Reject, RejectionPreview, Save, Snapshot
from pydantic import Field, ValidationError, model_validator

router = APIRouter(
    prefix="/api/profile", tags=["Profile"],
    dependencies=[Security(APIKeyHeader(name="X-JobAgent-Key", auto_error=False,
                                        description="Owner-only key in the local data directory"))],
)


@router.post("/unlock", status_code=204)
def unlock(request: Request, response: Response):
    response.set_cookie("jobagent_profile", request.app.state.browser_session,
                        httponly=True, samesite="strict", path="/api/profile")


@router.post("/lock", status_code=204)
def lock(request: Request, response: Response):
    request.app.state.browser_session = secrets.token_urlsafe(32)
    response.delete_cookie("jobagent_profile", path="/api/profile")


@router.get("")
def profile(request: Request) -> Snapshot:
    return store.snapshot(request.app.state.engine)


@router.get("/sections")
def sections():
    return list(CATALOG.values())


@router.get("/localization/{language}")
def localization(language: Literal["fr", "en"], request: Request):
    with Session(request.app.state.engine) as db:
        db.connection().exec_driver_sql("BEGIN")
        revision = db.get_one(Master, 1).revision
        return {"revision": revision, "items": list(review_items(store.verified_entries(db, SECTIONS), language))}


class LocalizedWording(Input):
    id: int = Field(gt=0)
    wording: str = Field(min_length=1, max_length=4000)


class LocalizationReview(Input):
    revision: int = Field(ge=0)
    entries: list[LocalizedWording] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def distinct_ids(self):
        if len({entry.id for entry in self.entries}) != len(self.entries):
            raise ValueError("Review each entry once")
        return self


@router.post("/localization/{language}", status_code=204)
def approve_localization(language: Literal["fr", "en"], data: LocalizationReview, request: Request):
    with store.change(request.app.state.engine, "Localized profile wording reviewed", data.revision) as db:
        for entry in data.entries:
            row = store.item(db, entry.id, True)
            if not needs_wording(row, language) or not entry.wording.strip():
                raise HTTPException(409, "This entry is no longer awaiting wording review.")
            try:
                row.fields = Fact(section=row.section, value=row.value,
                                  fields=row.fields | {"wording_" + language: entry.wording}).fields
            except ValidationError:
                raise HTTPException(422, "The proposed wording does not fit this verified entry.") from None


@router.post("/entries", status_code=204)
def save(data: Save, request: Request):
    with store.change(request.app.state.engine, "Verified profile updated", data.revision) as db:
        store.save(db, data)


@router.delete("/entries/{key}", status_code=204)
def remove_entry(key: int, request: Request, revision: int = Query(ge=0)):
    with store.change(request.app.state.engine, "Verified profile entry removed", revision) as db:
        db.delete(store.item(db, key, True))


@router.delete("/proposals/{key}", status_code=204)
def reject(key: int, request: Request, revision: int = Query(ge=0)):
    with store.change(request.app.state.engine, "Import proposal rejected", revision) as db:
        db.delete(store.item(db, key, False))


@router.delete("", status_code=204)
def clear_profile(request: Request, revision: int = Query(ge=0)):
    with store.change(request.app.state.engine, "Profile cleared", revision) as db:
        store.clear(db)


@router.get("/pdfs/{key}")
def download(key: int, request: Request):
    with Session(request.app.state.engine) as db:
        doc = db.get(CV, key)
        if not doc:
            raise HTTPException(404, "PDF unavailable")
        return Response(doc.content, media_type="application/pdf", headers={
            "Content-Disposition": 'attachment; filename="source-cv.pdf"', "X-Content-Type-Options":"nosniff"})


@router.delete("/pdfs/{key}", status_code=204)
def remove_pdf(key: int, request: Request, revision: int = Query(ge=0)):
    with store.change(request.app.state.engine, "Source PDF removed", revision) as db:
        doc = db.get(CV, key)
        if not doc:
            raise HTTPException(404, "PDF unavailable")
        db.delete(doc)


@router.post("/reference-cvs/{language}/compare")
async def compare_reference(language: Literal["fr", "en"], request: Request) -> Comparison:
    state = request.app.state
    if state.import_lock.locked():
        raise HTTPException(409, "Another import is running")
    async with state.import_lock:
        with Session(state.engine) as db:
            verified = store.verified_entries(db)
        workspace = Path(state.engine.url.database).parent
        return await asyncio.to_thread(compare, workspace, language, verified)


@router.post("/imports/pdf", status_code=201)
async def import_pdf(request: Request):
    if request.headers.get("content-type", "").split(";")[0] != "application/pdf":
        raise HTTPException(415, "Upload a PDF using application/pdf")
    name = Path(unquote(request.headers.get("x-cv-name", "source.pdf")).replace("\\","/")).name
    if not name.lower().endswith(".pdf") or len(name) > 150 or not name.isprintable():
        raise HTTPException(422, "Invalid PDF filename")
    lock = request.app.state.import_lock
    if lock.locked():
        raise HTTPException(409, "Another import is running")
    async with lock:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > PDF_LIMIT:
                raise HTTPException(413, "Maximum PDF size is 5 MiB")
            data.extend(chunk)
        content = bytes(data)
        rows = await asyncio.to_thread(pdf_candidates, content, name)
        with store.change(request.app.state.engine, "CV import ready for review") as db:
            return store.stage_unique(db, rows, (name, content))


@router.post("/imports/github", status_code=201)
async def import_github(data: GithubInput, request: Request):
    lock = request.app.state.import_lock
    if lock.locked():
        raise HTTPException(409, "Another import is running")
    async with lock:
        async with httpx.AsyncClient(timeout=6, trust_env=False, follow_redirects=False) as client:
            rows = await github_candidates(data, client)
        with store.change(request.app.state.engine, "GitHub import ready for review") as db:
            store.stage(db, rows)
    return {"proposals":len(rows)}


@router.get("/markdown/template")
def template():
    return markdown_download(markdown_document([], template=True))


@router.get("/markdown/export")
def export_profile(request: Request):
    with Session(request.app.state.engine) as db:
        return markdown_download(markdown_document(store.verified_entries(db)))


def markdown_download(content: str):
    return Response(content, media_type="text/markdown; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="PROFILE.md"', "X-Content-Type-Options":"nosniff"})


@router.post("/imports/markdown", status_code=201)
async def import_markdown(request: Request):
    if request.headers.get("content-type", "").split(";")[0] not in {"text/markdown","text/plain"}:
        raise HTTPException(415, "Upload a Markdown or plain-text document")
    name = unquote(request.headers.get("x-profile-name", "PROFILE.md"))
    if (not name.isprintable() or len(name) > 150 or "/" in name or "\\" in name
            or Path(name).suffix.lower() not in {".md",".txt"}):
        raise HTTPException(422, "Choose a .md or .txt file")
    lock = request.app.state.import_lock
    if lock.locked():
        raise HTTPException(409, "Another import is running")
    async with lock:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MARKDOWN_LIMIT:
                raise HTTPException(413, "Maximum Markdown size is 2 MiB")
            data.extend(chunk)
        try:
            proposals = await asyncio.to_thread(parse_markdown, data, name)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        if not proposals:
            raise HTTPException(422, "Fill in at least one profile entry")
        with store.change(request.app.state.engine, "Markdown import reviewed for duplicates") as db:
            return store.stage_unique(db, proposals)


@router.post("/proposals/approve", status_code=204)
def approve_proposals(data: Approve, request: Request):
    with store.change(request.app.state.engine, "Profile proposals verified", data.revision) as db:
        store.approve(db, data)


@router.post("/proposals/{key}/suggest-section")
async def suggest(key: int, request: Request) -> Suggestion:
    with Session(request.app.state.engine) as db:
        proposal = store.item(db, key, False)
        if proposal.section != "unassigned":
            raise HTTPException(422, "Field suggestions are for unclassified text")
        value = proposal.value
    lock = request.app.state.suggestion_lock
    if lock.locked():
        raise HTTPException(409, "A local suggestion is already running")
    async with lock:
        return await suggest_section(value)


def rejection_token(data: Approve, request: Request) -> str:
    message = f"profile-rejection:{data.revision}:" + ",".join(map(str, data.ids))
    return digest(request.app.state.browser_session.encode(), message.encode(), "sha256").hex()


@router.post("/proposals/reject/preview")
def preview_rejection(data: Approve, request: Request) -> RejectionPreview:
    items = store.preview_rejection(request.app.state.engine, data)
    return RejectionPreview(items=items, preview_token=rejection_token(data, request))


@router.post("/proposals/reject", status_code=204)
def reject_proposals(data: Reject, request: Request):
    if not compare_digest(data.preview_token, rejection_token(data, request)):
        raise HTTPException(409, "Preview the exact selection again before rejecting proposals")
    with store.change(request.app.state.engine, "Selected profile proposals rejected", data.revision) as db:
        store.reject(db, data)


@router.post("/imports/local-jobagent", status_code=201)
def suggest_jobagent(request: Request):
    with store.change(request.app.state.engine, "Local project suggestion prepared") as db:
        return store.suggest_jobagent(db)
