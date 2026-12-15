"""Owner-reviewed employer evidence. Public URLs are stored as links only."""

import ipaddress
import re
from datetime import UTC, date, datetime
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from app.discovery.availability import explicit_closure, record_evidence
from app.discovery.duplicates import canonical_employer
from app.discovery.rules import relevance_priority, safe_url

PRIVATE_SUFFIXES = {"localhost", "local", "internal", "home", "lan", "test", "invalid", "example", "onion"}
REQUISITION = re.compile(r"[A-Z0-9][A-Z0-9_-]{1,39}", re.I)
WORKDAY_ID = re.compile(r"(?<![A-Za-z0-9])(R\d{4,})(?![A-Za-z0-9])", re.I)


def employer_link(value):
    if not safe_url(value) or len(value) > 2048:
        raise ValueError("Enter a public HTTPS employer link")
    parsed = HttpUrl(value)
    host = (parsed.host or "").rstrip(".").lower()
    if (parsed.scheme != "https" or parsed.port not in {None, 443}
            or "." not in host or host.split(".")[-1] in PRIVATE_SUFFIXES
            or not re.fullmatch(r"[a-z0-9.-]+", host) or not host.split(".")[-1].isalpha()):
        raise ValueError("Enter a public HTTPS employer link")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return str(parsed)
    raise ValueError("Use the public employer domain")


def workday_reference(url):
    if not url:
        return None
    parts = urlsplit(url)
    if (parts.hostname or "").endswith(".myworkdayjobs.com"):
        if key := WORKDAY_ID.search(unquote(parts.path)):
            return key[1].upper()
    return None


class Enrichment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    employer_url: str | None = Field(default=None, max_length=2048)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    company: str | None = Field(default=None, min_length=1, max_length=200)
    location: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=30000)
    requisition: str | None = Field(default=None, max_length=40)
    published: date | None = None
    duration_months: int | None = Field(default=None, ge=1, le=36)

    @field_validator("employer_url")
    @classmethod
    def validate_url(cls, value):
        return employer_link(value) if value else None

    @field_validator("requisition")
    @classmethod
    def validate_reference(cls, value):
        if value and not REQUISITION.fullmatch(value):
            raise ValueError("Enter the employer requisition ID as shown on the posting")
        return value.upper() if value else None

    @field_validator("published")
    @classmethod
    def validate_date(cls, value):
        if value and value > datetime.now(UTC).date():
            raise ValueError("The publication date cannot be in the future")
        return value


def apply_owner_enrichment(job, data):
    changes = data.model_dump(exclude_unset=True)
    description = changes.pop("description", None)
    for name, value in changes.items():
        if name not in {"title", "company", "location"} or value is not None:
            setattr(job, name, value)
    if changes.get("company"):
        job.company_source = "owner"
    if "employer_url" in changes:
        job.employer_canonical = canonical_employer(job.employer_url)
    if not job.requisition:
        job.requisition = workday_reference(job.employer_url)
    if description is not None:
        job.description = description.replace("\r\n", "\n")
        job.description_is_snippet = False
        job.description_source = "owner"
        if explicit_closure(description):
            record_evidence(job, closed=True, source="owner")
    job.priority = relevance_priority(job.title, job.description)
    job.enriched_at = datetime.now(UTC).replace(tzinfo=None)
