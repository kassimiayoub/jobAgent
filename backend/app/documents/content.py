from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from app.discovery.rules import fold, word
from app.matching.rules import evaluate

LABELS = {
    "education": ("Education", "Formation"),
    "experience": ("Experience", "Expérience"),
    "project": ("Projects", "Projets"),
    "technical": ("Technical Skills", "Compétences techniques"),
    "language": ("Languages", "Langues"),
    "summary": ("Profile", "Profil"),
    "certification": ("Certifications", "Certifications"),
}
GROUP = {"framework": "technical", "skill": "technical", "programming": "technical"}
CONTACT = {"name", "email", "phone", "location", "website"}
SECTIONS = CONTACT | LABELS.keys() | GROUP.keys()


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: int | None = Field(None, gt=0)
    language: Literal["en", "fr"] = "en"
    template: Literal["engineeringresumes", "engineeringresumes-compact"] = (
        "engineeringresumes"
    )
    kind: Literal["cv", "letter", "email"] = "cv"


class Generation(Options):
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    entries: list[int] = Field(default_factory=list, max_length=80)
    draft: str | None = Field(None, min_length=1, max_length=10000)


def recommended(records, job, analysis):
    if job:
        analysis = analysis or evaluate(job, records)
        matching = set(
            analysis["matching"] + analysis["projects"] + analysis["experience"]
        )
        corpus = fold(job.title + " " + job.description)
        records = sorted(
            records, key=lambda r: (r.value not in matching, not word(r.value, corpus))
        )
        relevant_sections = {
            r.section
            for r in records
            if r.section in {"project", "experience"} and r.value in matching
        }
        records = [
            r
            for r in records
            if r.section not in relevant_sections or r.value in matching
        ]
    counts = {}
    result = []
    limits = {
        "education": 2,
        "experience": 2 if job else 3,
        "project": 2 if job else 3,
        "technical": 12,
        "language": 4,
        "certification": 2,
        "summary": 1,
    }
    for r in records:
        group = GROUP.get(r.section, r.section)
        counts[group] = counts.get(group, 0) + 1
        if counts[group] <= limits.get(group, 1):
            result.append(r.id)
    return result


def plain(value, limit=500):
    return " ".join(value.split())[:limit]


def entry_text(record):
    allowed = (
        "institution",
        "employer",
        "dates",
        "details",
        "responsibilities",
        "features",
        "technologies",
        "issuer",
        "date",
        "level",
    )
    return " · ".join(
        [
            plain(record.value, 180),
            *(plain(record.fields[k], 240) for k in allowed if k in record.fields),
        ]
    )


def cv_data(options, records):
    contacts = {
        r.section: plain(r.value, 200)
        for r in reversed(records)
        if r.section in CONTACT
    }
    sections = {}
    for group, labels in LABELS.items():
        rows = [r for r in records if GROUP.get(r.section, r.section) == group]
        if not rows:
            continue
        label = labels[options.language == "fr"]
        if group == "technical":
            sections[label] = [", ".join(plain(r.value, 100) for r in rows)]
        else:
            sections[label] = [entry_text(r) for r in rows]
    compact = options.template.endswith("-compact")
    return {
        "locale": {"language": "french" if options.language == "fr" else "english"},
        "cv": {
            "name": contacts.pop("name"),
            "headline": " · ".join(contacts.values()) or None,
            "sections": sections,
        },
        "design": {
            "theme": "engineeringresumes",
            "colors": {"section_titles": "rgb(7, 85, 164)"},
            "page": {
                "size": "a4",
                "top_margin": "0.55in" if compact else "0.7in",
                "bottom_margin": "0.55in" if compact else "0.7in",
                "show_footer": False,
                "show_top_note": False,
            },
        },
    }


def draft(options, records, job):
    facts = {
        kind: next((plain(r.value, 180) for r in records if r.section == kind), "")
        for kind in ("name", "project", "experience", "education")
    }
    skills = ", ".join(plain(r.value, 80) for r in records if r.section in GROUP)[:400]
    target = (
        plain(job.title, 160)
        if job
        else ("stage" if options.language == "fr" else "internship")
    )
    company = plain(job.company, 120) if job and job.company else ""
    if options.language == "fr":
        lines = [
            f"Objet : Candidature — {target}",
            "Madame, Monsieur,",
            f"Je vous adresse ma candidature pour le poste « {target} »"
            + (f" chez {company}." if company else "."),
        ]
        evidence = [
            ("Formation", facts["education"]),
            ("Compétences vérifiées", skills),
            ("Projet", facts["project"]),
            ("Expérience", facts["experience"]),
        ]
        end = "Je vous remercie pour votre attention et reste à votre disposition pour un entretien.\n\nCordialement,"
    else:
        lines = [
            f"Subject: Application — {target}",
            "Dear hiring team,",
            f"I am applying for the {target} position"
            + (f" at {company}." if company else "."),
        ]
        evidence = [
            ("Education", facts["education"]),
            ("Technical skills", skills),
            ("Project", facts["project"]),
            ("Experience", facts["experience"]),
        ]
        end = "Thank you for considering my application. I would welcome the opportunity to discuss it.\n\nKind regards,"
    if options.kind == "email":
        evidence = evidence[:2]
    details = "\n".join(f"{label} — {value}" for label, value in evidence if value)
    return "\n\n".join(
        filter(None, [*lines, details, end + "\n" + facts["name"]])
    ).strip()
