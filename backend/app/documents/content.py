"""Deterministic document selection and bilingual presentation of verified evidence."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.discovery.rules import fold, word
from app.documents.knowledge import retrieve, rules
from app.documents.quality import distinct_lines, public_text, sentences
from app.matching.rules import evaluate, excerpts, skill_key, technologies
from app.profile.languages import AMBIGUOUS, needs_language_review, programming_name
from app.profile.schema import Record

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
UNSUPPORTED_SCOPE = re.compile(
    r"\b(?:did not|never|no experience|not expected|not responsible|"
    r"n['’]ai pas|pas d['’]experience|aucune experience|ne serez pas)\b", re.I,
)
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
    attachments: frozenset[Literal["cv", "letter"]] = Field(default_factory=frozenset)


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
        if technical(record) and public_text(record.value) and key not in seen:
            seen.add(key)
            yield record


def recommended(records, job, analysis):
    return list(selection(records, job, analysis))


def selection(records, job, analysis):
    reasons = {}
    match = analysis or (evaluate(job, records) if job else {})
    ranked = {"project": match.get("projects", []), "experience": match.get("experience", [])}
    matched = {skill_key(name) for name in match.get("matching", [])}
    guide = retrieve(job, "en")
    role_skills = {skill_key(name) for name in guide["skills"]}
    duties = job_duties(job, guide, False)
    catalog = rules()["duties"]
    skill_rows = sorted(unique_skills(records), key=lambda row: (skill_key(row.value) not in matched, skill_key(row.value) not in role_skills))
    for row in records:
        if row.section in CONTACT or row.section == "summary":
            reasons[row.id] = "Essential contact or profile information"
    for row in skill_rows[:38]:
        reasons[row.id] = ("Matches a candidate requirement" if skill_key(row.value) in matched
                           else "Verified technical skill")
    for key, limit in (("education", 2), ("experience", 2 if job else 3),
                       ("project", 2 if job else 3), ("language", 4), ("certification", 2)):
        rows = [row for row in records if row.section == key and not technical(row)]
        if key == "language":
            rows = [row for row in rows if not needs_language_review(row.value)]
        names = ranked.get(key, [])
        if key in ranked and job:
            by_rank = {name: index for index, name in enumerate(names)}
            def relevance(row):
                corpus = " ".join(row.fields.get(field, "") for field in (*DESCRIPTIONS, "technologies"))
                overlap = technologies(corpus, tuple(role_skills)).keys() & role_skills
                prose = fold(" ".join(row.fields.get(field, "") for field in (*DESCRIPTIONS, "wording_en", "wording_fr")))
                direct = sum(duty.key != "development" and bool(re.search(catalog[duty.key][0], prose)) for duty in duties)
                return (-direct, by_rank.get(row.value, len(by_rank)), -len(overlap))
            rows.sort(key=relevance)
            if key == "project":
                rows = [row for row in rows if relevance(row) < (0, len(by_rank), 0)]
        if key == "education" and job:
            related = ("comput", "informat", "logiciel", "software", "engineer", "ingenier")
            rows.sort(key=lambda row: not any(part in fold(row.value + " " + row.fields.get("details", "")) for part in related))
        for row in rows[:limit]:
            reasons[row.id] = ("Ranked by verified contributions and job evidence" if names
                               else "Verified background")
    return dict(list(reasons.items())[:80])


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
        "backend intern": ("Backend Intern", "Stagiaire en développement backend"),
        "computer science": ("Computer Science", "Informatique"),
        "informatique": ("Computer Science", "Informatique"),
        "software development intern": ("Software Development Intern", "Stagiaire en développement logiciel"),
        "stagiaire en développement logiciel": ("Software Development Intern", "Stagiaire en développement logiciel"),
    }
    return equivalents.get(fold(label), (label, label))[language == "fr"]


def labels(records, section):
    return next((clean(row.value) for row in records if row.section == section and public_text(row.value)), "")


def join_list(values, french):
    return (", ".join(values[:-1]) + (" et " if french else " and ") + values[-1]
            if len(values) > 1 else next(iter(values), ""))



def education_title(record, language):
    label = clean(record.value.split("|", 1)[0])
    if fold(label) in {"software development studies", "software development", "developpement logiciel"}:
        return "Développement logiciel" if language == "fr" else "Software development"
    return public_title(label, language)


def education_phrase(record, language):
    if not record:
        return ""
    field = fold(record.value.split("|", 1)[0])
    areas = {
        "computer science": ("computer science", "informatique"),
        "informatique": ("computer science", "informatique"),
        "software development studies": ("software development", "développement logiciel"),
        "software development": ("software development", "développement logiciel"),
        "developpement logiciel": ("software development", "développement logiciel"),
    }
    if field not in areas:
        return ""
    french = language == "fr"
    institution = clean(record.fields.get("institution", ""))
    if french and re.match(r"^(?:Institut|École|Université)\b", institution, re.I):
        preposition = " à l’"
    else:
        preposition = " à " if french else " at "
    suffix = preposition + institution if institution and public_text(institution) else ""
    return ("Ma formation en " if french else "My training in ") + areas[field][french] + suffix


def role_summary(options, plan):
    french = options.language == "fr"
    if plan.summary and (reviewed := wording(plan.summary, options.language)):
        # Compact only exact sentence repetitions. Long distinct facts remain visible for review.
        return " ".join(distinct_lines(sentences(reviewed)))
    education = education_phrase(plan.education, options.language)
    if plan.evidence:
        example = plan.evidence[0]
        title = public_title(example.row.value, options.language)
        duty = next((item for item in example.duties if item.key in {"api", "testing", "interfaces", "containers", "automation"}), None)
        if education and duty and re.match(r"^(?:J['’]|Je |I |Nous |We )", example.prose):
            domains = {
                "api": ("REST APIs", "les API"),
                "testing": ("software testing", "les tests logiciels"),
                "interfaces": ("user interfaces", "les interfaces utilisateur"),
                "containers": ("containerized services", "les services conteneurisés"),
                "automation": ("automation", "l’automatisation"),
            }
            en, fr = domains[duty.key]
            if duty.key == "api" and not re.search(r"\bREST\b", example.prose, re.I):
                en = "APIs"
            context = "en projet" if example.row.section == "project" else "en entreprise"
            return (f"{education} s’accompagne de travaux {context} portant sur {fr}."
                    if french else f"I combine training {education.removeprefix('My training ')} with practical work on {en}.")
        if education and example.row.section == "project":
            return (f"{education} s’accompagne d’un travail sur le projet {title}." if french
                    else f"{education} is complemented by work on the {title} project.")
        if education and example.row.section == "experience" and example.row.fields.get("employer"):
            employer = clean(example.row.fields["employer"])
            if public_text(employer):
                return (f"{education} s’appuie aussi sur une expérience chez {employer}." if french
                        else f"{education} is complemented by work experience at {employer}.")
        return example.prose
    if education and plan.skills:
        skills = join_list([skill.name for skill in plan.skills[:3]], french)
        return (f"{education} s’accompagne de compétences en {skills}." if french
                else f"{education} is complemented by technical skills in {skills}.")
    if plan.skills:
        skills = join_list([skill.name for skill in plan.skills[:3]], french)
        return f"Mes compétences techniques couvrent {skills}." if french else f"My technical skills include {skills}."
    return ""


def skill_sections(skills, french):
    groups = {}
    for skill in skills:
        value, record = skill.name, skill.row
        name = programming_name(value)
        key = skill_key(value)
        if record.section in {"project", "experience"}:
            group = ("Technologies used in projects or work", "Technologies utilisées en projet ou en entreprise")
        elif name or record.section == "programming" or key in AMBIGUOUS:
            group = ("Programming languages", "Langages de programmation")
        elif record.section == "framework" or key in {"react", "vue", "angular", "django", "flask", "fastapi", "spring", "laravel", "html", "css", "node.js"}:
            group = ("Web and frameworks", "Web et frameworks")
        elif key in {"postgresql", "mysql", "sqlite", "mongodb", "redis"}:
            group = ("Databases", "Bases de données")
        elif key in {"docker", "git", "gitlab", "linux", "kubernetes", "aws", "azure", "jenkins", "terraform", "nginx", "ci/cd", "github actions", "podman", "ansible"}:
            group = ("Tools and platforms", "Outils et plateformes")
        else:
            group = ("Other technical skills", "Autres compétences techniques")
        groups.setdefault(group[french], []).append(name or value)
    return [{"title": group, "inline": ", ".join(values)} for group, values in groups.items()]


def cv_data(options, records, job=None, *, plan=None):
    plan = plan or build_plan(options, records, job)
    french = options.language == "fr"
    contacts = [clean(row.value) for section in ("location", "email", "phone", "website")
                for row in records if row.section == section and public_text(row.value)]
    sections = {}
    summary = role_summary(options, plan)
    if summary:
        sections[LABELS["summary"][french]] = [summary]
    for group in ("experience", "project", "technical", "education", "language", "certification"):
        rows = [row for row in records if row.section == group and not technical(row)]
        if group == "technical":
            items = skill_sections(plan.skills, french)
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
            items = []
            for row in rows:
                title = education_title(row, options.language) if group == "education" else public_title(row.value, options.language)
                if not title:
                    continue
                lines = list(distinct_lines(cv_action(line, french) for line in bullets(row, options.language)))
                items.append({
                    "title": title,
                    "subtitle": " · ".join(clean(row.fields[key]) for key in ("institution", "employer", "issuer", "dates", "date") if row.fields.get(key) and public_text(row.fields[key])),
                    "bullets": lines,
                })
        if items:
            sections[LABELS[group][french]] = items
    compact = options.template.endswith("-compact")
    return {
        "locale": {"language": "french" if french else "english"},
        "cv": {"name": labels(records, "name"), "headline": " · ".join(dict.fromkeys(contacts)) or None, "sections": sections},
        "positioning": plan.positioning,
        "design": {
            "theme": "engineeringresumes",
            "typography": {"font_size": {"body": "10pt", "name": "26pt", "section_titles": "12pt"}},
            "header": {"space_below_name": "4pt", "space_below_headline": "7pt"},
            "sections": {"space_between_text_based_entries": "4pt"},
            "section_titles": {"space_above": "8pt" if compact else "11pt", "space_below": "4pt"},
            "colors": {"section_titles": "rgb(7, 85, 164)"},
            "page": {"size": "a4", "top_margin": "0.50in" if compact else "0.67in",
                     "bottom_margin": "0.50in" if compact else "0.67in",
                     "show_footer": False, "show_top_note": False},
        },
    }


@dataclass(frozen=True)
class Duty:
    key: str
    phrase: str
    excerpt: str


@dataclass(frozen=True)
class Skill:
    name: str
    row: Record


@dataclass(frozen=True)
class Example:
    row: Record
    prose: str
    duties: tuple[Duty, ...]
    technologies: tuple[str, ...]


@dataclass(frozen=True)
class Plan:
    positioning: str
    target: str
    employer: str
    duties: tuple[Duty, ...]
    evidence: tuple[Example, ...]
    skills: tuple[Skill, ...]
    education: Record | None
    summary: Record | None
    attachments: frozenset[str]
    source_ids: tuple[int, ...]

    def references(self, kind):
        return {
            "profile_ids": self.source_ids if kind == "cv" else
                sorted({example.row.id for example in self.evidence} | {skill.row.id for skill in self.skills[:2]}
                       | ({self.education.id} if self.education else set())),
            "duties": [{"topic": duty.key, "excerpt": duty.excerpt} for duty in self.duties],
            "connections": [{"profile_id": example.row.id, "topics": [duty.key for duty in example.duties]}
                            for example in self.evidence],
        }


def cv_action(line, french):
    # French compound tenses need their auxiliary. Drop only the optional English subject.
    return line if french else re.sub(r"^I (.)", lambda match: match[1].upper(), line)


def evidence_prose(row, language):
    # Approved wording may be a CV bullet or a first-person sentence. Only join forms
    # whose grammar and attribution can be preserved mechanically.
    french = language == "fr"
    for line in bullets(row, language):
        if not 12 <= len(line) <= 265:
            continue
        if french and re.match(r"^(?:J['’]|Je |Nous |Mon |Dans |Au |Lors |En |Sur |Chez |Ce projet )", line):
            return line
        if not french:
            if re.match(r"^(?:I |My |We |Our |During |On |In |At |This project )", line):
                return line
            if re.match(r"^(?:Developed|Built|Implemented|Wrote|Added|Maintained|Configured|Tested|Automated|Contributed|Designed|Documented|Deployed|Integrated|Improved|Created|Supported|Worked|Reviewed) ", line):
                return "I " + line[0].lower() + line[1:]
    return ""


def job_duties(job, guide, french):
    if not job:
        return ()
    catalog = rules()["duties"]
    order = [*guide["duties"], *(key for key in catalog if key not in guide["duties"])]
    found = {}
    for section, raw, normalized in excerpts(job.description):
        if re.match(r"votre profil|profil du candidat|about you", normalized):
            break
        if section != "duties" or UNSUPPORTED_SCOPE.search(normalized):
            continue
        for key in order:
            pattern, en, fr = catalog[key]
            if key not in found and re.search(pattern, normalized):
                found[key] = Duty(key, fr if french else en, raw[:500])
    return tuple(found[key] for key in order if key in found)


def verified_skills(records, job, guide):
    values = {skill_key(row.value): Skill(clean(row.value), row) for row in unique_skills(records)}
    # This field asserts technologies used on the project, not personal proficiency.
    for row in records:
        stack = row.fields.get("technologies", "")
        if row.section not in {"project", "experience"} or not public_text(stack):
            continue
        for name in re.split(r"[,;\n•·]+|\s+/\s+", stack):
            name = clean(name.strip(" -"))
            if re.fullmatch(r"[\w][\w .+#/()-]{0,34}", name):
                values.setdefault(skill_key(name), Skill(name, row))
    matches = technologies(job.description, [skill.name for skill in values.values()]) if job else {}
    priority = {skill_key(name): index for index, name in enumerate(guide["skills"])}
    weight = {"Required": 0, "Preferred": 1, "Optional": 2}
    return tuple(skill for _, skill in sorted(values.items(), key=lambda entry: (
        weight[matches[entry[0]][1]] if entry[0] in matches else 3,
        priority.get(entry[0], len(priority)),
    )))


def build_plan(options, records, job, *, style="standard"):
    french = options.language == "fr"
    guide = retrieve(job, options.language, options.kind)
    skills = verified_skills(records, job, guide)
    domain = guide["positioning"]
    positioning = ("Stage · " if french else "Internship · ") + domain if domain else (
        "Stage · Développement logiciel" if french else "Internship · Software Development"
    ) if job and skills else ("Profil professionnel" if french else "Professional Profile")
    target = public_title(job.title, options.language) if job else ""
    generic_titles = {
        "backend internship": ("Backend Development Internship", "Stage en développement backend"),
        "frontend internship": ("Frontend Development Internship", "Stage en développement frontend"),
        "full-stack internship": ("Full-Stack Development Internship", "Stage en développement full-stack"),
        "devops internship": ("DevOps Internship", "Stage DevOps"),
        "systems programming internship": ("Systems Programming Internship", "Stage en programmation système"),
        "stage developpeur web": ("Web Development Internship", "Stage en développement web"),
    }
    target = generic_titles.get(fold(target), (target, target))[french]
    employer = clean(job.company or "") if job and public_text(job.company or "") else ""
    duties = job_duties(job, guide, french)
    job_technologies = technologies(job.description, [skill.name for skill in skills]) if job else {}
    examples = []
    for row in records:
        if row.section not in {"project", "experience"} or not public_title(row.value, options.language):
            continue
        if not (prose := evidence_prose(row, options.language)):
            continue
        normalized = fold(prose)
        if UNSUPPORTED_SCOPE.search(normalized):
            continue
        connections = tuple(duty for duty in duties if re.search(rules()["duties"][duty.key][0], normalized))
        mentioned = technologies(prose, [skill.name for skill in skills])
        shared = tuple(skill.name for skill in skills if skill_key(skill.name) in mentioned
                       and skill_key(skill.name) in job_technologies)
        examples.append(Example(row, prose, connections, shared))
    examples.sort(key=lambda example: (
        not bool(example.duties), not bool(example.technologies),
        not any(duty.key != "development" for duty in example.duties),
        -len(example.duties), -len(example.technologies),
    ))
    limit = 1 if style == "concise" else rules()["documents"][options.kind].get("examples", 1)
    evidence = tuple(examples[:limit])
    return Plan(positioning, target, employer, duties, evidence, skills,
                next((row for row in records if row.section == "education"), None),
                next((row for row in records if row.section == "summary"), None),
                options.attachments, tuple(row.id for row in records))


def sentence(text):
    return text if text.endswith((".", "!", "?")) else text + "."


def draft(options, records, job, *, style="standard", plan=None):
    plan = plan or build_plan(options, records, job, style=style)
    french = options.language == "fr"
    target = plan.target or ("Stage" if french else "Internship")
    employer = ((" chez " if french else " at ") + plan.employer) if plan.employer else ""
    subject = ("Objet : Candidature — " if french else "Subject: Application — ") + target
    greeting = "Madame, Monsieur," if french else "Dear hiring team,"
    if plan.target:
        french_target = target[0].lower() + target[1:] if target.startswith("Stage ") else f"« {target} »"
        intro = (f"Je vous adresse ma candidature pour le {french_target}{employer}." if french
                 else f"I am applying for the {target}{employer}.")
    else:
        intro = "Je vous adresse ma candidature pour un stage." if french else "I am writing to apply for an internship."
    letter = options.kind == "letter"
    main = plan.evidence[0] if plan.evidence else None
    duties = tuple(dict.fromkeys([*(main.duties if main else ()), *plan.duties]))
    focus_duty = duties[0] if duties else None
    focus = focus_duty.phrase if focus_duty else ""
    if focus and (letter or not (main and main.duties)):
        intro += (f" Votre offre prévoit des missions portant sur {focus}." if french
                  else f" The internship includes {focus}.")
    education = education_phrase(plan.education, options.language)
    paragraphs = []
    used_prose = set()
    connected = set()
    for example in plan.evidence:
        prose = sentence(example.prose)
        if fold(prose) in used_prose:
            continue
        used_prose.add(fold(prose))
        # Provide a concrete context without assigning team outcomes to the candidate.
        if example.row.section == "project":
            title = public_title(example.row.value, options.language)
            context = (f"Dans le cadre du projet {title}, " if french else f"On the {title} project, ")
        else:
            organization = clean(example.row.fields.get("employer", ""))
            organization = organization if public_text(organization) else ""
            context = ((f"Chez {organization}, " if french else f"At {organization}, ") if organization else "")
        if context and re.match(r"^(?:J['’]|Je |Nous |I |We )", prose):
            prose = context + (prose if prose.startswith("I ") else prose[0].lower() + prose[1:])
        # Link an observed overlap to this evidence without implying an unverified skill.
        if duty := next((duty for duty in example.duties if duty.key not in connected), None):
            connected.add(duty.key)
            if not letter or duty != focus_duty:
                prose += (f" Ce travail rejoint les missions de votre offre qui concernent {duty.phrase}." if french
                          else f" This work is relevant to the role’s focus on {duty.phrase}.")
            elif len(connected) == 1 and len(example.duties) > 1:
                additional = next(topic for topic in example.duties if topic != duty)
                prose += (f" Cette expérience est également liée à un autre volet du stage : {additional.phrase}." if french
                          else f" That experience also relates to another part of the role: {additional.phrase}.")
                connected.add(additional.key)
        paragraphs.append(prose)
    if not paragraphs:
        skills = join_list([skill.name for skill in plan.skills if skill.row.section not in {"project", "experience"}][:2], french)
        if education and skills:
            paragraphs.append(f"{education} s’accompagne de compétences en {skills}." if french else f"{education} is complemented by technical skills in {skills}.")
        elif education:
            paragraphs.append(f"{education} constitue la base de ma candidature." if french else f"{education} provides a foundation for this application.")
        elif skills:
            paragraphs.append(f"Mes compétences techniques couvrent {skills}." if french else f"My technical skills include {skills}.")
    if not letter:
        if plan.attachments == {"cv", "letter"}:
            paragraphs.append("Vous trouverez mon CV et ma lettre de motivation en pièces jointes." if french else "My CV and cover letter are attached.")
        elif "cv" in plan.attachments:
            paragraphs.append("Vous trouverez mon CV en pièce jointe." if french else "My CV is attached.")
        elif "letter" in plan.attachments:
            paragraphs.append("Vous trouverez ma lettre de motivation en pièce jointe." if french else "My cover letter is attached.")
    close = ("Je vous remercie pour l’attention portée à ma candidature et reste à votre disposition pour un entretien."
             if french and letter else "Je reste à votre disposition pour un entretien." if french else
             "Thank you for considering my application. I would welcome the opportunity to discuss the role."
             if letter else "I would be glad to discuss my application with you.")
    signature = ("Cordialement," if french else "Kind regards,") + "\n" + labels(records, "name")
    return "\n\n".join([subject, greeting, intro, *paragraphs, close, signature]).rstrip()


def email_parts(value, fallback):
    first, _, body = value.partition("\n")
    if match := re.match(r"(?:Subject|Objet)\s*:\s*(.+)", first, re.I):
        return match[1], body.lstrip()
    return fallback, value
