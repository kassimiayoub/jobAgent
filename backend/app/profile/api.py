import asyncio
from pathlib import Path
from urllib.parse import unquote

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response, Security
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session

from app.profile import store
from app.profile.imports import PDF_LIMIT, github_candidates, pdf_candidates
from app.profile.models import CV
from app.profile.schema import CATALOG, GithubInput, Save, Snapshot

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
def lock(response: Response):
    response.delete_cookie("jobagent_profile", path="/api/profile")


@router.get("")
def profile(request: Request) -> Snapshot:
    return store.snapshot(request.app.state.engine)


@router.get("/sections")
def sections():
    return list(CATALOG.values())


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
            store.stage(db, rows, (name, content))
    return {"proposals":len(rows)}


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
