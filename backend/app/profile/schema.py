"""The master profile vocabulary is shared with the dashboard through the API."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
import re

LOCALIZATION = {"wording_en": "Reviewed English wording", "wording_fr": "Reviewed French wording"}

# Key, display label, group, repeatable, additional editable fields.
SECTIONS = [
    ("name", "Full name", "Identity", False, {}),
    ("email", "Email address", "Identity", False, {}),
    ("phone", "Phone number", "Identity", False, {}),
    ("location", "Current location", "Identity", False, {}),
    ("website", "Professional link", "Identity", True, {}),
    ("summary", "Professional summary", "Identity", False, LOCALIZATION),
    ("education", "Education", "Background", True, {"institution":"Institution","location":"Location","dates":"Dates","details":"Details", **LOCALIZATION}),
    ("experience", "Professional experience", "Background", True, {"employer":"Employer","location":"Location","dates":"Dates","details":"Responsibilities and achievements","responsibilities":"Responsibilities","technologies":"Technologies", **LOCALIZATION}),
    ("certification", "Certification", "Background", True, {"issuer":"Issuer","date":"Date","details":"Details"}),
    ("skill", "Technical skill", "Skills & languages", True, {"details":"Context"}),
    ("framework", "Framework", "Skills & languages", True, {"details":"Context"}),
    ("programming", "Programming language", "Skills & languages", True, {"details":"Context"}),
    ("language", "Spoken language", "Skills & languages", True, {"level":"Proficiency"}),
    ("project", "Project", "Projects", True, {"kind":"Academic or personal","url":"Project URL","details":"Description and personal contribution","responsibilities":"Responsibilities","features":"Implemented features","technologies":"Technologies", **LOCALIZATION}),
    ("repository", "GitHub repository", "Projects", True, {"url":"Repository URL","description":"Description","languages":"Repository languages","technologies":"Repository technologies","readme":"README excerpt"}),
    ("preference", "Internship preference", "Internship", True, {}),
    ("destination", "Preferred location", "Internship", True, {}),
    ("availability", "Availability", "Internship", False, {}),
    ("duration", "Internship duration", "Internship", False, {}),
    ("answer", "Screening question", "Screening answers", True, {"answer":"Verified answer"}),
]
CATALOG = {key: {"key":key,"label":label,"group":group,"multiple":multiple,"fields":fields}
           for key, label, group, multiple, fields in SECTIONS}
CORE = ["name", "email", "summary", "education", "preference", "destination", "availability", "duration"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Fact(Input):
    section: str
    value: Text
    fields: dict[str, Text] = Field(default_factory=dict, max_length=8)

    @model_validator(mode="after")
    def check_section(self):
        spec = CATALOG.get(self.section)
        if spec is None or self.fields.keys() - spec["fields"].keys():
            raise ValueError("Select a valid profile section and fields")
        if self.section == "answer" and not self.fields.get("answer"):
            raise ValueError("Enter the answer to the screening question")
        if self.section == "email" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", self.value):
            raise ValueError("Enter a valid email address")
        return self


class Save(Input):
    revision: int = Field(ge=0)
    fact: Fact
    entry_id: int | None = Field(default=None, gt=0)
    proposal_id: int | None = Field(default=None, gt=0)


class GithubInput(Input):
    target: str = Field(min_length=1, max_length=180)


class Record(Fact):
    id: int
    source: str


class Proposal(Input):
    id: int
    section: str
    value: str
    fields: dict[str, str]
    source: str


    status: Literal["ready", "equivalent", "partial", "duplicate", "conflict", "invalid", "needs_review"] = "needs_review"
    matches: list[int] = Field(default_factory=list)


class Approve(Input):
    revision: int = Field(ge=0)
    ids: list[Annotated[int, Field(gt=0)]] = Field(min_length=1, max_length=500)


class Reject(Approve):
    preview_token: str = Field(pattern=r"^[a-f0-9]{64}$")


class RejectionPreview(Input):
    items: list[Proposal]
    preview_token: str


class Attachment(Input):
    id: int
    label: str


class SkillPresentation(Input):
    name: str
    ids: list[int]


class SkillGroup(Input):
    label: str
    skills: list[SkillPresentation]


class Snapshot(Input):
    revision: int
    entries: list[Record]
    proposals: list[Proposal]
    pdfs: list[Attachment]
    completeness: int
    missing: list[str]
    language_review: list[int] = Field(default_factory=list)
    skill_groups: list[SkillGroup] = Field(default_factory=list)
    education_display: dict[int, dict[str, str]] = Field(default_factory=dict)
