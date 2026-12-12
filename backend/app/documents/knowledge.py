"""Local editorial guidance and explicit owner writing preferences."""

from functools import lru_cache
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.discovery.rules import fold, word


class WritingPreference(Base):
    __tablename__ = "writing_preference"

    id: Mapped[int] = mapped_column(primary_key=True)
    revision: Mapped[int]
    style: Mapped[str]


class PreferenceEdit(BaseModel):
    revision: int = Field(ge=0)
    style: Literal["standard", "concise"]


def preference(db):
    row = db.get(WritingPreference, 1)
    return PreferenceEdit(revision=row.revision, style=row.style) if row else PreferenceEdit(revision=0, style="standard")


@lru_cache(maxsize=1)
def rules():
    path = Path(__file__).resolve().parents[3] / "knowledge" / "recruitment_rules.json"
    return json.loads(path.read_text(encoding="utf-8"))


def retrieve(job, language, kind="cv"):
    data = rules()
    title = fold(job.title).replace("-", " ") if job else ""
    # Explicit domains outrank broad terms such as "API" or "interface".
    role = next((key for key in data["role_terms_priority"]
                 if any(word(term, title) for term in data["roles"][key]["terms"])), None)
    guide = data["roles"].get(role, {})
    document = data["documents"][kind]
    return {
        "version": data["version"],
        "role": role,
        "role_guidance": guide.get(language),
        "positioning": guide.get("title", {}).get(language),
        "duties": guide.get("duties", []),
        "skills": guide.get("skills", []),
        "guidelines": [*data["common"], *data["languages"][language]],
        "example": data["examples"][language],
        "document_example": document["example"][language],
    }
