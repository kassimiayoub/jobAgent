import asyncio
import secrets
import re
from threading import Lock
from app.gmail.google import Google
from app.gmail.models import Outgoing
from app.calendar.google import CalendarGoogle
from app.calendar.api import router as calendar_router
from app.telegram.api import router as telegram_router
from app.telegram.worker import TelegramWorker
from app.agent.scheduler import Scheduler
from app.agent.api import router as agent_router
from app.gmail.api import router as gmail_router
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles
from app.workspace import data_path, workspace_lock, private

from app.profile.access import access_key
from app.profile.api import router
from app.profile.imports import PDF_LIMIT
from app.profile.markdown import MARKDOWN_LIMIT
from app.discovery.api import router as discovery_router
from app.discovery.service import Discovery
from app.matching.api import router as matching_router
from app.matching.provider import Ollama
from app.documents.api import router as document_router
from app.applications.api import router as applications_router
from app.database import Activity, make_engine

HOSTS = ["localhost", "127.0.0.1"]
ORIGINS = [f"http://{host}:{port}" for host in HOSTS for port in (5173, 8000)]


class Health(BaseModel):
    status: str
    database: str
    revision: str


class Entry(BaseModel):
    id: int
    message: str
    created_at: datetime


def create_app(directory: Path | None = None, *, frontend: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        workspace = (directory or data_path()).resolve()
        with workspace_lock(workspace):
            for filename in ("workspace.sqlite3", "documents"):
                path = workspace / filename
                if path.exists() or path.is_symlink():
                    private(path, directory=filename == "documents")
            app.state.engine = make_engine(workspace)
            app.state.profile_key = access_key(Path(app.state.engine.url.database).parent)
            app.state.gmail = Google(Path(app.state.engine.url.database).parent)
            app.state.gmail_ops = Lock()
            app.state.calendar = CalendarGoogle(Path(app.state.engine.url.database).parent)
            app.state.calendar_ops = Lock()
            app.state.document_lock = asyncio.Lock()
            app.state.import_lock = asyncio.Lock()
            app.state.provider = Ollama()
            app.state.match_job = app.state.match_error = None
            app.state.suggestion_lock = asyncio.Lock()
            app.state.browser_session = secrets.token_urlsafe(32)
            app.state.agent = Scheduler(app)
            app.state.discovery = Discovery(app.state.engine)
            app.state.telegram = TelegramWorker(app.state)
            app.state.agent.start()
            app.state.telegram.start()
            try:
                with Session(app.state.engine) as session, session.begin():
                    session.execute(update(Outgoing).where(Outgoing.state == "sending").values(state="uncertain"))
                    session.add(Activity(message="Workspace service started", created_at=datetime.now(UTC)))
                yield
            finally:
                await app.state.agent.stop()
                await app.state.telegram.stop()
                await app.state.discovery.stop()
                app.state.engine.dispose()

    origins = ORIGINS if frontend is None else [origin for origin in ORIGINS if origin.endswith(":8000")]
    app = FastAPI(title="JobAgent", version="0.1.0", docs_url=None, redoc_url=None, lifespan=lifespan)
    @app.get("/docs", include_in_schema=False)
    @app.get("/redoc", include_in_schema=False)
    def documentation():
        return get_swagger_ui_html(
            openapi_url="/openapi.json", title="JobAgent API",
            swagger_js_url="/docs-assets/swagger-ui-bundle.js",
            swagger_css_url="/docs-assets/swagger-ui.css", swagger_favicon_url="data:,",
            swagger_ui_parameters={"validatorUrl": None, "queryConfigEnabled": False},
        )

    @app.get("/docs-assets/{name}", include_in_schema=False)
    def documentation_asset(name: str):
        if name not in {"swagger-ui-bundle.js", "swagger-ui.css"}:
            raise HTTPException(404)
        path = Path(__file__).resolve().parents[2] / "frontend/node_modules/swagger-ui-dist" / name
        if not path.is_file():
            raise HTTPException(503, "Install the locked frontend dependencies.")
        return FileResponse(path)

    @app.middleware("http")
    async def browser_policy(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        policy = "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        if request.url.path in {"/docs", "/redoc"}:
            policy += "; default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'"
        response.headers["Content-Security-Policy"] = policy
        return response

    app.include_router(router)
    app.include_router(agent_router)
    app.include_router(gmail_router)
    app.include_router(calendar_router)
    app.include_router(telegram_router)
    app.include_router(discovery_router)
    app.include_router(matching_router)
    app.include_router(document_router)
    app.include_router(applications_router)
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        if request.headers.get("origin") and request.headers["origin"] not in origins:
            return JSONResponse({"detail": "Unexpected browser origin"}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
        if request.url.path.startswith("/api/profile"):
            supplied = request.headers.get("x-jobagent-key", "").encode()
            has_key = secrets.compare_digest(supplied, request.app.state.profile_key.encode())
            cookie = request.cookies.get("jobagent_profile", "").encode()
            has_session = secrets.compare_digest(cookie, request.app.state.browser_session.encode())
            if request.url.path.endswith("/unlock"):
                has_session = False
            if not (has_key or (has_session and request.headers.get("x-jobagent-client") == "dashboard")):
                return JSONResponse({"detail":"Unlock the profile with your local access key"}, status_code=401)
            if request.method == "POST":
                size = request.headers.get("content-length", "")
                limit = PDF_LIMIT if request.url.path.endswith("/imports/pdf") else 65536
                if request.url.path.endswith("/imports/markdown"):
                    limit = MARKDOWN_LIMIT
                if not size.isascii() or not size.isdigit() or len(size) > 10 or int(size) > limit:
                    return JSONResponse({"detail":"Missing or excessive request length"}, status_code=413)
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
        return await call_next(request)

    @app.get("/api/health")
    def health() -> Health:
        try:
            with app.state.engine.connect() as connection:
                revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
                connection.execute(select(Activity.id).limit(1))
                if revision == "0019_opportunity_enrichment":
                    return Health(status="ready", database="connected", revision=revision)
        except SQLAlchemyError:
            pass
        raise HTTPException(503, "Database requires attention")

    @app.get("/api/activity")
    def activity(before: int | None = Query(None, gt=0), limit: int = Query(20, ge=1, le=100)) -> list[Entry]:
        query = select(Activity).order_by(Activity.id.desc()).limit(limit)
        if before is not None:
            query = query.where(Activity.id < before)
        with Session(app.state.engine) as session:
            return [Entry(id=row.id, message=row.message, created_at=row.created_at.replace(tzinfo=UTC))
                    for row in session.scalars(query)]

    @app.websocket("/api/events")
    async def events(socket: WebSocket):
        if (socket.headers.get("origin") not in origins
                or socket.headers.get("sec-fetch-site") == "cross-site"):
            await socket.close(code=1008)
            return
        await socket.accept()
        previous = None
        try:
            while True:
                with Session(app.state.engine) as session:
                    latest = session.scalar(select(Activity.id).order_by(Activity.id.desc()).limit(1))
                if latest != previous:
                    await socket.send_json({"type": "activity", "latest": latest})
                    previous = latest
                try:
                    await asyncio.wait_for(socket.receive_text(), timeout=10)
                except TimeoutError:
                    continue
        except WebSocketDisconnect:
            pass

    if frontend is not None:
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        @app.head("/{path:path}", include_in_schema=False)
        def dashboard(path: str):
            if not re.fullmatch(
                r"(?:|profile|discovery|applications|cv-studio|inbox|interviews|agent|activity|settings"
                r"|(?:jobs|applications)/[0-9]+)/?", path
            ):
                raise HTTPException(404)
            return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
