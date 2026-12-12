from datetime import datetime
from sqlalchemy import JSON, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Document(Base):
    __tablename__ = "generated_document"
    __table_args__ = (UniqueConstraint("series", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    token: Mapped[str] = mapped_column(unique=True)
    series: Mapped[str]
    version: Mapped[int]
    kind: Mapped[str]
    language: Mapped[str]
    template: Mapped[str]
    job_id: Mapped[int | None] = mapped_column(ForeignKey("discovered_job.id"))
    created: Mapped[datetime]
    deleted: Mapped[bool] = mapped_column(default=False)
    input_revision: Mapped[str | None]
    pdf_sha256: Mapped[str | None]
    quality_issues: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
