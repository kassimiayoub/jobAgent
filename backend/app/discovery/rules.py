import hashlib
import os
import re
import unicodedata
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from app.profile.store import verified_entries

KEYWORDS = [
    "Stage PFE",
    "Stage informatique",
    "Stage développement logiciel",
    "Stage développeur backend",
    "Stage développeur full stack",
    "Software Engineer Intern",
    "Backend Developer Intern",
    "Full Stack Developer Intern",
    "DevOps Intern",
    "Software Development Internship",
]
SOURCES = {
    "devoteam": "Devoteam · SmartRecruiters",
    "screeningpass": "Screeningpass · France",
    "arbeitnow": "Arbeitnow · Europe",
    "hellowork": "HelloWork · licensed JobSpy access",
}


def allowed():
    return [
        s
        for s in SOURCES
        if s != "hellowork" or os.getenv("JOBAGENT_HELLOWORK_LICENSED") == "1"
    ]


Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)]


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keyword: Short = "Stage PFE"
    location: Short = "France"
    kind: Literal["internship", "pfe", "apprenticeship"] = "internship"
    days: int = Field(30, ge=0, le=365)
    months: int = Field(0, ge=0, le=36)
    skill: Short = ""
    limit: int = Field(5, ge=1, le=10)
    sources: list[Literal["devoteam", "screeningpass", "arbeitnow", "hellowork"]] = (
        Field(default_factory=lambda: ["devoteam"], min_length=1, max_length=4)
    )

    @field_validator("sources")
    @classmethod
    def permitted(cls, v):
        if len(set(v)) != len(v) or not set(v) <= set(allowed()):
            raise ValueError("Select distinct permitted sources")
        return v


def fold(value):
    return " ".join(
        "".join(
            c
            for c in unicodedata.normalize("NFKD", str(value or "").casefold())
            if not unicodedata.combining(c)
        ).split()
    )


def preferences(db):
    records = verified_entries(db)

    def values(keys):
        return list(
            dict.fromkeys(
                r.value for r in records if r.section in keys and len(r.value) <= 150
            )
        )

    skills = values({"skill", "programming", "framework"})
    locations = values({"destination"})
    prefs = fold(" ".join(values({"preference"})))
    keyword = next((k for k in KEYWORDS if fold(k) in prefs), None)
    if not keyword:
        keyword = next(
            (
                k
                for tag, k in [
                    ("pfe", KEYWORDS[0]),
                    ("backend", KEYWORDS[3]),
                    ("full stack", KEYWORDS[4]),
                    ("devops", KEYWORDS[8]),
                ]
                if tag in prefs
            ),
            KEYWORDS[0],
        )
    durations = " ".join(values({"duration"}))
    match = re.fullmatch(r"\s*(\d{1,2})\s*(?:mois|months?)\s*", durations, re.I)
    config = Config(
        keyword=keyword,
        location=(locations or ["France"])[0],
        months=min(36, int(match[1])) if match else 0,
    )
    return (
        config,
        skills,
        list(dict.fromkeys(locations + ["Morocco", "France", "Remote"])),
    )


def safe_url(value):
    try:
        u = urlsplit(str(value or ""))
        if (
            u.scheme not in {"https", "http"}
            or not u.hostname
            or u.username
            or u.password
            or any(c.isspace() or c == "\\" for c in value)
        ):
            return None
        _ = u.port
        return value
    except (TypeError, ValueError):
        return None


def word(term, text):
    return re.search(r"(?<!\w)" + re.escape(fold(term)) + r"(?!\w)", text) is not None


def normalize(row, config, skills):
    title, company, location = [
        " ".join(str(row.get(k) or "").split())
        for k in ("title", "company", "location")
    ]
    url = safe_url(row.get("job_url_direct")) or safe_url(row.get("job_url"))
    if not title or not company or not url:
        return None
    desc = row.get("plain") or ""
    corpus = fold(title + " " + desc)
    role = fold(title + " " + str(row.get("job_type") or ""))
    internship = bool(
        re.search(r"\b(stage|stagiaire|intern|internship|praktikum|pfe)\b", role)
    )
    pfe = bool(re.search(r"\bpfe\b|fin d.etudes|final.year", corpus))
    apprentice = bool(re.search(r"apprenti|apprentice|alternance", role))
    if not {"internship": internship or pfe, "pfe": pfe, "apprenticeship": apprentice}[
        config.kind
    ]:
        return None
    place = fold(config.location)
    if place in {"remote", "teletravail"}:
        if not row.get("is_remote"):
            return None
    elif (
        place
        and place not in fold(location)
        and not (
            place in {"maroc", "morocco"} and re.search("maroc|morocco", fold(location))
        )
    ):
        return None
    try:
        posted = date.fromisoformat(str(row.get("date_posted"))[:10])
    except ValueError:
        posted = None
    if config.days and (
        not posted or posted < datetime.now(UTC).date() - timedelta(days=config.days)
    ):
        return None
    if config.months and not (
        row.get("min_months", 0) <= config.months <= row.get("max_months", -1)
        or re.search(rf"\b{config.months}\s*(mois|months?)\b", corpus)
    ):
        return None
    tokens = [
        t
        for t in re.findall(r"[\w+#]+", fold(config.keyword))
        if t not in {"stage", "intern", "internship", "de", "en"}
    ]
    if tokens and not any(t in corpus for t in tokens):
        return None
    if config.skill and not word(config.skill, corpus):
        return None
    matches = [s for s in skills if word(s, corpus)]
    software = bool(
        re.search(
            r"software|develop|developp|backend|full.stack|devops|informatique|logiciel|programming",
            corpus,
        )
    )
    split = urlsplit(url)
    canon = urlunsplit(
        (
            split.scheme,
            split.netloc.lower(),
            split.path.rstrip("/"),
            urlencode(
                sorted(
                    (k, v)
                    for k, v in parse_qsl(split.query, keep_blank_values=True)
                    if not k.startswith("utm_")
                )
            ),
            "",
        )
    )
    identity = hashlib.sha256(
        "\x1f".join(map(fold, (title, company, location))).encode()
    ).hexdigest()
    return dict(
        title=title,
        company=company,
        location=location,
        published=posted,
        url=url,
        canonical_url=canon,
        external_id=row.get("id"),
        listing_url=safe_url(row.get("job_url")) or url,
        identity=identity,
        description=desc,
        original_description=row.get("description") or "",
        priority=2 * software + 2 * pfe + min(len(matches), 5),
        skills=matches,
    )
