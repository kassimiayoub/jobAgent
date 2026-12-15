from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.applications.models import Application, ApplicationEvent
from app.documents.models import Document

Status = Literal[
    "shortlisted",
    "preparing",
    "awaiting_approval",
    "approved",
    "applied",
    "response_received",
    "technical_test",
    "interview_scheduled",
    "rejected",
    "accepted",
    "archived",
]
TRANSITIONS = {
    "shortlisted": ["preparing", "archived"],
    "preparing": ["awaiting_approval", "archived"],
    "awaiting_approval": ["approved", "preparing", "archived"],
    "approved": ["applied", "preparing", "archived"],
    "applied": [
        "response_received",
        "technical_test",
        "interview_scheduled",
        "rejected",
        "accepted",
        "archived",
    ],
    "response_received": [
        "technical_test",
        "interview_scheduled",
        "rejected",
        "accepted",
        "archived",
    ],
    "technical_test": [
        "interview_scheduled",
        "response_received",
        "rejected",
        "accepted",
        "archived",
    ],
    "interview_scheduled": [
        "technical_test",
        "response_received",
        "rejected",
        "accepted",
        "archived",
    ],
    "rejected": ["archived"],
    "accepted": ["archived"],
    "archived": [],
}
ATTACHMENTS = {"cv_id": "cv", "letter_id": "letter", "email_id": "email"}
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Answer(Input):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
    ]
    answer: str = Field(default="", max_length=2000)


class Package(Input):
    language: Literal["en", "fr"] = "en"
    name: Short = ""
    email: Short = ""
    phone: Short = ""
    letter: str = Field(default="", max_length=10000)
    message: str = Field(default="", max_length=10000)
    answers: list[Answer] = Field(default_factory=list, max_length=20)


class Revision(Input):
    revision: int = Field(ge=1)


class Edit(Revision):
    contents: Package
    cv_id: int | None = Field(None, gt=0)
    letter_id: int | None = Field(None, gt=0)
    email_id: int | None = Field(None, gt=0)


class Change(Revision):
    status: Status
    note: str = Field(default="", max_length=2000)
    confirmed: bool = False
    acknowledge_quality: bool = False


def now():
    return datetime.now(UTC)


@contextmanager
def write(engine):
    with Session(engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        yield db


def get(db, key, revision=None):
    app = db.get(Application, key)
    if app is None:
        raise HTTPException(404, "Application not found")
    if revision is not None and app.revision != revision:
        raise HTTPException(409, "Application changed. Reload it before continuing.")
    return app


def record(db, app, action, detail="", approval=None):
    app.updated = now()
    app.revision += 1
    db.add(
        ApplicationEvent(
            application_id=app.id,
            created=app.updated,
            action=action,
            status=app.status,
            detail=detail,
            approval=approval,
        )
    )


def documents(db, job_id):
    return list(
        db.scalars(
            select(Document)
            .where(Document.job_id == job_id, Document.deleted.is_(False))
            .order_by(Document.id.desc())
            .limit(60)
        )
    )


def attached(db, app):
    result = []
    for field, kind in ATTACHMENTS.items():
        if key := getattr(app, field):
            doc = db.get(Document, key)
            if (
                doc is None
                or doc.deleted
                or doc.job_id != app.job_id
                or doc.kind != kind
            ):
                raise HTTPException(
                    422, "Choose an available document version for this internship."
                )
            result.append(doc)
    return result


def missing(app):
    result = []
    if not app.contents["name"].strip():
        result.append("Add the applicant name.")
    if not app.cv_id:
        result.append("Generate or select a tailored CV.")
    result.extend(
        "Answer: " + a["question"]
        for a in app.contents["answers"]
        if not a["answer"].strip()
    )
    return result
