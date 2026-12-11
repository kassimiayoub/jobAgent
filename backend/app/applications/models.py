from datetime import datetime
from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Application(Base):
    __tablename__ = "internship_application"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("discovered_job.id"), unique=True)
    url: Mapped[str]
    status: Mapped[str] = mapped_column(index=True)
    revision: Mapped[int]
    contents: Mapped[dict] = mapped_column(JSON)
    notes: Mapped[str]
    cv_id: Mapped[int | None] = mapped_column(ForeignKey("generated_document.id"))
    letter_id: Mapped[int | None] = mapped_column(ForeignKey("generated_document.id"))
    email_id: Mapped[int | None] = mapped_column(ForeignKey("generated_document.id"))
    review_digest: Mapped[str | None]
    approval: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created: Mapped[datetime]
    updated: Mapped[datetime]
    submitted: Mapped[datetime | None]
    responded: Mapped[datetime | None]


class ApplicationEvent(Base):
    __tablename__ = "application_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("internship_application.id"), index=True
    )
    created: Mapped[datetime]
    action: Mapped[str]
    status: Mapped[str]
    detail: Mapped[str]
    approval: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True), deferred=True
    )
