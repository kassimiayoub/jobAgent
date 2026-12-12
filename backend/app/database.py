import os
from datetime import datetime
from pathlib import Path

from sqlalchemy import DateTime, String, URL, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DEFAULT_DATA = Path(__file__).resolve().parents[2] / "data"


class Base(DeclarativeBase):
    pass


class Activity(Base):
    __tablename__ = "activity"

    id: Mapped[int] = mapped_column(primary_key=True)
    message: Mapped[str] = mapped_column(String(240))
    # SQLite stores UTC without an offset. Serialize explicitly at the API boundary.
    created_at: Mapped[datetime] = mapped_column(DateTime)


def make_engine(directory: Path | None = None):
    directory = directory or Path(os.getenv("JOBAGENT_DATA_DIR", DEFAULT_DATA))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    database = directory / "workspace.sqlite3"
    if not database.exists():
        try:
            fd = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
    engine = create_engine(URL.create("sqlite", database=str(database)),
                           connect_args={"timeout": 5}, pool_size=2, max_overflow=0)

    @event.listens_for(engine, "connect")
    def configure(connection, _record):
        from app.discovery.rules import location_matches

        connection.execute("PRAGMA foreign_keys=ON")
        connection.create_function("matches_location", 2, location_matches, deterministic=True)

    return engine
