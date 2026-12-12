"""Deterministic document selection and bilingual presentation of verified evidence."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.discovery.rules import fold, word
from app.documents.knowledge import retrieve
from app.documents.quality import distinct_lines, public_text
from app.matching.rules import evaluate, excerpts, skill_key
from app.profile.languages import AMBIGUOUS, needs_language_review, programming_name

LABELS = {
    "summary": ("Profile", "Profil"),
    "education": ("Education", "Formation"),
    "experience": ("Experience", "Expérience"),
    "project": ("Projects", "Projets"),
    "technical": ("Technical Skills", "Compétences techniques"),
    "language": ("Spoken Languages", "Langues parlées"),
    "certification": ("Certifications", "Certifications"),
}
GROUP = {"framework": "technical", "skill": "technical", "programming": "technical"}
CONTACT = {"name", "email", "phone", "location", "website"}
SECTIONS = CONTACT | LABELS.keys() | GROUP.keys()
DESCRIPTIONS = ("details", "responsibilities", "features")
SPOKEN = {
    "english": ("English", "Anglais"), "french": ("French", "Français"),
    "arabic": ("Arabic", "Arabe"), "spanish": ("Spanish", "Espagnol"),
    "german": ("German", "Allemand"), "italian": ("Italian", "Italien"),
    "portuguese": ("Portuguese", "Portugais"), "tamazight": ("Tamazight", "Tamazight"),
}
LEVELS = {
    "native": ("Native", "Langue maternelle"),
    "fluent": ("Fluent", "Courant"),
    "intermediate": ("Intermediate", "Intermédiaire"),
    "beginner": ("Beginner", "Débutant"),
    "professional": ("Professional", "Professionnel"),
}


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: int | None = Field(None, gt=0)
    language: Literal["en", "fr"] = "en"
    template: Literal["engineeringresumes", "engineeringresumes-compact"] = "engineeringresumes"
    kind: Literal["cv", "letter", "email"] = "cv"


class Generation(Options):
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    entries: list[int] = Field(default_factory=list, max_length=80)
    draft: str | None = Field(None, min_length=1, max_length=10000)


def clean(value):
    return " ".join(value.split())


def translated(value, catalog, french):
    pair = next((labels for labels in catalog.values() if fold(value) in map(fold, labels)), None)
    return pair[french] if pair else value


def technical(record):
    return record.section in GROUP or (
        record.section == "language" and programming_name(record.value) and not record.fields
    )


def unique_skills(records):
    seen = set()
    for record in records:
        key = skill_key(record.value)
        if technical(record) and key not in seen:
            seen.add(key)
            yield record


def recommended(records, job, analysis):
    return list(selection(records, job, analysis))


def selection(records, job, analysis):
    reasons = {}
    match = analysis or (evaluate(job, records) if job else {})
    ranked = {"project": match.get("projects", []), "experience": match.get("experience", [])}
    matched = {skill_key(name) for name in match.get("matching", [])}
    role_skills = {skill_key(name) for name in retrieve(job, "en")["skills"]}
    skill_rows = sorted(unique_skills(records), key=lambda row: (skill_key(row.value) not in matched, skill_key(row.value) not in role_skills))
    for row in records:
        if row.section in CONTACT or row.section == "summary":
            reasons[row.id] = "Essential contact or profile information"
    for row in skill_rows[:12]:
        reasons[row.id] = ("Matches a candidate requirement" if skill_key(row.value) in matched
                           else "Verified technical skill")
    for key, limit in (("education", 2), ("experience", 2 if job else 3),
                       ("project", 2 if job else 3), ("language", 4), ("certification", 2)):
        rows = [row for row in records if row.section == key and not technical(row)]
        if key == "language":
            rows = [row for row in rows if not needs_language_review(row.value)]
        names = ranked.get(key, [])
        if names:
            by_rank = {name: index for index, name in enumerate(names)}
            rows = sorted((row for row in rows if row.value in by_rank), key=lambda row: by_rank[row.value])
        elif key == "project" and job:
            rows = []
        if key == "education" and job:
            related = ("comput", "informat", "logiciel", "software", "engineer", "ingenier")
            rows.sort(key=lambda row: not any(part in fold(row.value + " " + row.fields.get("details", "")) for part in related))
        for row in rows[:limit]:
            reasons[row.id] = ("Ranked by verified contributions and job evidence" if names
                               else "Verified background")
    return reasons


def wording(record, language):
    return record.fields.get("wording_" + language)


def localization_review(records, language):
    return [
        row.id for row in records
        if row.section in {"summary", "education", "experience", "project"}
        and not wording(row, language)
        and (row.section == "summary" or any(row.fields.get(key) for key in DESCRIPTIONS))
    ]


def bullets(record, language):
    reviewed = wording(record, language)
    # Raw narrative has no reviewed locale. The preparation screen exposes its review status.
    return list(distinct_lines([reviewed])) if reviewed else []


def public_title(value, language):
    label = clean(value.split("|", 1)[0])
    if not public_text(label):
        return ""
    equivalents = {
        "computer science": ("Computer Science", "Informatique"),
        "informatique": ("Computer Science", "Informatique"),
        "software development intern": ("Software Development Intern", "Stagiaire en développement logiciel"),
        "stagiaire en développement logiciel": ("Software Development Intern", "Stagiaire en développement logiciel"),
    }
    return equivalents.get(fold(label), (label, label))[language == "fr"]


def labels(records, section):
    return next((clean(row.value) for row in records if row.section == section), "")


def join_list(values, french):
    return (", ".join(values[:-1]) + (" et " if french else " and ") + values[-1]
            if len(values) > 1 else next(iter(values), ""))



def education_title(record, language):
    label = clean(record.value.split("|", 1)[0])
    if fold(label) in {"software development studies", "software development", "developpement logiciel"}:
        return "Développement logiciel" if language == "fr" else "Software development"
    return public_title(label, language)


def education_sentence(records, language):
    row = next((row for row in records if row.section == "education"), None)
    if not row:
        return ""
    title = education_title(row, language)
    institution = clean(row.fields.get("institution", ""))
    if not title or len(title) > 110:
        return ""
    if language == "fr":
        return f"Formation en {title[:1].lower() + title[1:]}" + (f" à {institution}" if institution else "") + "."
    return f"Academic training in {title[:1].lower() + title[1:]}" + (f" at {institution}" if institution else "") + "."

def role_summary(options, records, job):
    if not job:
        row = next((row for row in records if row.section == "summary"), None)
        if not row:
            return ""
        return "\n".join(distinct_lines([wording(row, options.language) or ""]))
    french = options.language == "fr"
    skills = join_list([clean(row.value) for row in unique_skills(records)][:3], french)
    project = public_title(labels(records, "project"), options.language)
    role = public_title(job.title, options.language)
    education = education_sentence(records, options.language)
    pieces = [f"Candidature pour « {role} »." if french else f"Applying for the {role} internship."
              if not re.search(r"\bintern(?:ship)?\b", role, re.I) else f"Applying for {role}."]
    if education:
        pieces.append(education)
    if skills:
        pieces.append(f"Compétences techniques en {skills}." if french else f"Technical skills include {skills}.")
    if project:
        pieces.append(f"Projet pertinent : {project}." if french else f"Relevant project work includes {project}.")
    return " ".join(pieces)


def skill_sections(records, french):
    groups = {}
    for record in unique_skills(records):
        value = clean(record.value)
        name = programming_name(value)
        key = skill_key(value)
        if name or record.section == "programming" or key in AMBIGUOUS:
            group = ("Programming languages", "Langages de programmation")
        elif record.section == "framework" or key in {"react", "vue", "angular", "django", "flask", "fastapi", "spring", "laravel", "html", "css", "node.js"}:
            group = ("Web and frameworks", "Web et frameworks")
        elif key in {"postgresql", "mysql", "sqlite", "mongodb", "redis"}:
            group = ("Databases", "Bases de données")
        elif key in {"docker", "git", "gitlab", "linux", "kubernetes", "aws", "azure", "jenkins", "terraform"}:
            group = ("Tools and platforms", "Outils et plateformes")
        else:
            group = ("Other technical skills", "Autres compétences techniques")
        groups.setdefault(group[french], []).append(name or value)
    return [{"title": group, "inline": ", ".join(values)} for group, values in groups.items()]


def cv_data(options, records, job=None):
    french = options.language == "fr"
    contacts = [clean(row.value) for section in ("location", "email", "phone", "website")
                for row in records if row.section == section and public_text(row.value)]
    sections = {}
    summary = role_summary(options, records, job)
    if summary:
        sections[LABELS["summary"][french]] = [summary]
    for group in ("education", "experience", "project", "technical", "language", "certification"):
        rows = [row for row in records if row.section == group and not technical(row)]
        if group == "technical":
            items = skill_sections(records, french)
        elif group == "language":
            spoken = {}
            for row in rows:
                if needs_language_review(row.value):
                    continue
                name = translated(clean(row.value), SPOKEN, french)
                level = translated(clean(row.fields.get("level", "")), LEVELS, french)
                spoken.setdefault(fold(name), (name, []))
                levels = spoken[fold(name)][1]
                if level and level not in levels:
                    levels.append(level)
            items = [" · ".join((name, levels[0])) if len(levels) == 1 else name
                     for name, levels in spoken.values()]
        else:
            items = [
                {"title": education_title(row, options.language) if group == "education" else public_title(row.value, options.language),
                 "subtitle": " · ".join(clean(row.fields[key]) for key in ("institution", "employer", "issuer", "dates", "date") if row.fields.get(key)),
                 "bullets": bullets(row, options.language),
                 "stack": clean(row.fields.get("technologies", ""))}
                for row in rows if public_title(row.value, options.language)
            ]
        if items:
            sections[LABELS[group][french]] = items
    compact = options.template.endswith("-compact")
    return {
        "locale": {"language": "french" if french else "english"},
        "cv": {"name": labels(records, "name"), "headline": " · ".join(dict.fromkeys(contacts)) or None, "sections": sections},
        "design": {
            "theme": "engineeringresumes",
            "colors": {"section_titles": "rgb(7, 85, 164)"},
            "page": {"size": "a4", "top_margin": "0.55in" if compact else "0.65in",
                     "bottom_margin": "0.55in" if compact else "0.65in",
                     "show_footer": False, "show_top_note": False},
        },
    }


DUTY_TOPICS = (
    (r"developp\w*|develop\w*|implement\w*|programm\w*", "developing new functionality", "le développement de nouvelles fonctionnalités"),
    (r"\btest(?:s|er|ing)?\b|recette", "testing and validating changes", "les tests et la validation des changements"),
    (r"deploy\w*|mise en production", "putting changes into production", "la mise en production"),
    (r"automatis\w*|automati\w*", "automating workflows", "l’automatisation des processus"),
    (r"configur\w*|parametr\w*", "configuring the platform", "la configuration de la plateforme"),
    (r"\bdesign\w*|concev\w*|conception", "designing solutions", "la conception de solutions"),
)


def role_duties(job, french):
    if not job:
        return ""
    duties = []
    for section, _, line in excerpts(job.description):
        if section != "duties":
            continue
        if re.match(r"votre profil|profil du candidat|about you", line):
            break
        duties.append(line)
    text = " ".join(duties)
    return join_list([fr if french else en for pattern, en, fr in DUTY_TOPICS if re.search(pattern, text)][:3], french)


def draft(options, records, job, attachments=False, *, style="standard"):
    french = options.language == "fr"
    name = labels(records, "name")
    target = (public_title(job.title, options.language) if job else "") or ("Stage" if french else "Internship")
    employer = (" chez " if french else " at ") + clean(job.company) if job and job.company else ""
    skills = join_list([clean(row.value) for row in unique_skills(records)][:3], french)
    education = education_sentence(records, options.language)
    project = next((row for row in records if row.section == "project"), None)
    experience = next((row for row in records if row.section == "experience"), None)
    subject = ("Objet : Candidature — " if french else "Subject: Application — ") + target
    greeting = "Madame, Monsieur," if french else "Dear hiring team,"
    intro = (f"Je vous adresse ma candidature pour « {target} »{employer}." if french
             else f"I am applying for {target}{employer}.")
    qualification = []
    if education:
        qualification.append(education)
    if skills:
        qualification.append(f"Mes compétences techniques incluent {skills}." if french
                             else f"My technical skills include {skills}.")
    if options.kind == "email":
        attached = ("Vous trouverez les documents de candidature en pièces jointes." if french
                    else "I have attached my application documents.") if attachments else ""
        thanks = "Je vous remercie pour votre attention." if french else "Thank you for considering my application."
        return "\n\n".join(filter(None, [subject, greeting, intro, " ".join(qualification),
                                         attached, thanks, ("Cordialement," if french else "Kind regards,") + "\n" + name]))

    duty = role_duties(job, french)
    relevance = (f"Les missions du stage couvrent notamment {duty}." if french
                 else f"The role includes {duty}.") if duty else ""
    examples = []
    evidence = [record for record in (experience, project) if record]
    for record in evidence[:1] if style == "concise" else evidence:
        short = next((line for line in bullets(record, options.language) if len(line) <= 250), "")
        if record.section == "project":
            title = public_title(record.value, options.language)
            if not title:
                continue
            examples.append(f"Le projet « {title} » fait partie de mon parcours." if french
                            else f"My project experience includes {title}.")
        else:
            company = clean(record.fields.get("employer", ""))
            affiliation = ((" chez " if french else " at ") + company) if company else ""
            examples.append(f"Mon expérience en tant que {clean(record.value)}{affiliation} complète ce parcours." if french
                            else f"I also have experience as {clean(record.value)}{affiliation}.")
        if short:
            examples.append(short if short.endswith((".", "!", "?")) else short + ".")
        elif stack := record.fields.get("technologies"):
            if len(clean(stack)) <= 110:
                examples.append(f"Les technologies utilisées comprenaient {clean(stack)}." if french
                                else f"The technologies involved included {clean(stack)}.")
    bridge = ""
    if duty and (project or experience):
        bridge = ("Je souhaite mettre cette expérience au service de ces missions" if french
                  else "I would welcome the opportunity to contribute to this work")
        bridge += employer + "."
        bridge += (" Ce stage serait l’occasion d’approfondir ces pratiques au sein de votre équipe." if french
                   else " I would also value the chance to learn how your team approaches these responsibilities in practice.")
    close = ("Je vous remercie pour l’attention portée à ma candidature et reste à votre disposition pour un entretien.\n\nCordialement,"
             if french else "Thank you for considering my application. I would welcome the opportunity to discuss the role.\n\nKind regards,")
    return "\n\n".join(filter(None, [subject, greeting, intro, " ".join(filter(None, [relevance, *qualification])),
                                     " ".join(examples), bridge, close + "\n" + name]))


def email_parts(value, fallback):
    first, _, body = value.partition("\n")
    if match := re.match(r"(?:Subject|Objet)\s*:\s*(.+)", first, re.I):
        return match[1], body.lstrip()
    return fallback, value
