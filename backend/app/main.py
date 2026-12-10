import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse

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


def create_app(directory: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = make_engine(directory)
        try:
            with Session(app.state.engine) as session, session.begin():
                session.add(Activity(message="Workspace service started", created_at=datetime.now(UTC)))
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="JobAgent", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOSTS)

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        if request.headers.get("origin") and request.headers["origin"] not in ORIGINS:
            return JSONResponse({"detail": "Unexpected browser origin"}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
        return await call_next(request)

    @app.get("/api/health")
    def health() -> Health:
        try:
            with app.state.engine.connect() as connection:
                revision = connection.scalar(text("SELECT version_num FROM alembic_version"))
                connection.execute(select(Activity.id).limit(1))
                if revision == "0001_workspace":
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
        if socket.headers.get("origin") not in ORIGINS:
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

    return app


app = create_app()
