import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CalendarSettings(Base):
    __tablename__ = "calendar_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str | None]
    calendar_id: Mapped[str | None]
    timezone: Mapped[str]


class Interview(Base):
    __tablename__ = "interview"
    __table_args__ = (
        sa.UniqueConstraint("owner", "calendar_id", "remote"),
        sa.Index("ix_interview_start", "starts"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    uid: Mapped[str] = mapped_column(unique=True)
    revision: Mapped[int]
    application_id: Mapped[int | None] = mapped_column(sa.ForeignKey("internship_application.id"))
    message_id: Mapped[int | None] = mapped_column(sa.ForeignKey("recruiter_message.id"), unique=True)
    details: Mapped[dict] = mapped_column(sa.JSON)
    starts: Mapped[int | None]
    ends: Mapped[int | None]
    owner: Mapped[str | None]
    calendar_id: Mapped[str | None]
    remote: Mapped[str | None]
    etag: Mapped[str | None]
    state: Mapped[str]
