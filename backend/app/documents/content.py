"""Deterministic document selection and bilingual presentation of verified evidence."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.discovery.rules import fold, word
from app.documents.knowledge import retrieve, rules
from app.documents.quality import distinct_lines, public_text, sentences
from app.matching.competencies import domains, work_scope
from app.matching.rules import evaluate, excerpts, skill_key, technologies
from app.profile.languages import needs_language_review, programming_name
from app.profile.localization import FIELDS as DESCRIPTIONS, needs_wording
from app.profile.schema import Record
from app.profile.presentation import FAMILIES, education_display, skill_display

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


FOUNDATIONS = {
    "ai": ("API integration", "TypeScript", "JavaScript", "Git", "REST API development", "Linux"),
    "systems": ("C", "C++", "Linux", "Git", "Makefiles", "Debugging", "Shell programming", "TCP/IP"),
    "devops": ("Linux", "Git", "Docker", "Docker Compose", "Container networking", "Shell programming"),
    "backend": ("REST API development", "API integration", "SQL", "Git", "Object-oriented programming", "JavaScript"),
    "frontend": ("JavaScript", "TypeScript", "React", "HTML", "CSS", "API integration", "Git"),
    "full_stack": ("JavaScript", "TypeScript", "REST API development", "React", "SQL", "Git"),
}
GENERAL_FOUNDATIONS = ("JavaScript", "TypeScript", "C", "C++", "Java", "SQL", "Git", "API integration")


def selection(records, job, analysis, *, language="en", kind="cv"):
    reasons = {}
    match = analysis or (evaluate(job, records) if job else {})
    ranked = {entry["fact_id"]: index for index, entry in enumerate(match.get("candidate_examples", []))}
    matched = {skill_key(name) for name in match.get("matching", [])}
    guide = retrieve(job, language, kind)
    duties = job_duties(job, guide, language == "fr")
    catalog = rules()["duties"]
    specialized = (domains(job.title) | domains(" ".join(duty.excerpt for duty in duties))) & {
        "Systems programming", "Hardware verification", "Agentic systems", "AI application development",
    } if job else set()
    work_matches = technologies(job.description, [row.value for row in unique_skills(records)]) if job else {}
    role_skills = {skill_key(name) for name in guide["skills"]}
    for row in records:
        if row.section in CONTACT or row.section == "summary" and (not job or wording(row, language)):
            reasons[row.id] = "Verified contact or profile information"
    selected_work = []
    for key, limit in (("education", 2), ("experience", 2 if job else 3), ("project", 2 if job else 3),
                       ("language", 4), ("certification", 2)):
        rows = [row for row in records if row.section == key and not technical(row)]
        if key == "language":
            rows = [row for row in rows if not needs_language_review(row.value)]
        if key in {"project", "experience"} and job:
            def relevance(row):
                personal = fold(row.fields.get("responsibilities", ""))
                prose = fold(wording(row, language) or "")
                scope = work_scope(row)
                direct = sum(duty.key != "development" and bool(re.search(catalog[duty.key][0], personal))
                             for duty in duties) if scope != "team_context" else 0
                localized = sum(duty.key != "development" and bool(re.search(catalog[duty.key][0], prose))
                                for duty in duties)
                context = fold(" ".join(row.fields.get(field, "") for field in DESCRIPTIONS))
                background = sum(duty.key != "development" and bool(re.search(catalog[duty.key][0], context))
                                 for duty in duties)
                specific = len(domains(personal) & specialized) if scope != "team_context" else 0
                systems_context = 0
                if guide["role"] == "systems" and scope != "ai_assisted":
                    related = domains(context + " " + row.fields.get("technologies", "")) & {
                        "Systems programming", "Linux environments", "Hardware verification",
                    }
                    systems_context = len(related)
                return (-specific, -systems_context, -direct, -localized, -background,
                        ranked.get(row.id, len(ranked)), not bool(prose))
            rows.sort(key=relevance)
            if key == "project":
                rows = [row for row in rows if relevance(row)[:6] < (0, 0, 0, 0, 0, len(ranked))]
        if key == "education" and job:
            related = ("comput", "informat", "logiciel", "software", "engineer", "ingenier")
            rows.sort(key=lambda row: not any(part in fold(row.value + " " + row.fields.get("details", "")) for part in related))
        for row in rows[:limit]:
            if key in {"project", "experience"}:
                selected_work.append(row)
            reasons[row.id] = ("Ranked by verified contributions and job duties" if row.id in ranked or key == "project" and job
                               else "Verified background")
    work_text = "\n".join(row.fields.get("responsibilities", "") for row in selected_work
                          if work_scope(row) not in {"team_context", "ai_assisted"})
    skill_rows = list(unique_skills(records))
    demonstrated = technologies(work_text, [row.value for row in skill_rows])
    def direct_rank(row):
        key = skill_key(row.value)
        return (0 if key in matched else 1 if key in work_matches else
                2 if key in demonstrated and key in role_skills else
                3 if key in role_skills and not duties else 4)
    skills = sorted(skill_rows, key=direct_rank)
    if job:
        skills = [row for row in skills if direct_rank(row) < 4][:10]
    for row in skills[:(10 if job else 30)]:
        reasons[row.id] = ("Matches posted criteria" if skill_key(row.value) in matched else "Verified technical skill")
    if job and len(skills) < 4 and (
            getattr(job, "priority", 0) > 0 and (duties or guide["role"] or match.get("role_evidence"))
            or getattr(job, "priority", 0) == 0 and guide["role"] and duties):
        foundations = FOUNDATIONS.get(guide["role"], GENERAL_FOUNDATIONS)
        order = {skill_key(name): index for index, name in enumerate(foundations)}
        additional = sorted((row for row in skill_rows if row.id not in reasons and skill_key(row.value) in order),
                            key=lambda row: (skill_key(row.value) not in demonstrated, order[skill_key(row.value)]))
        for row in additional[:4 - len(skills)]:
            reasons[row.id] = "Verified foundation relevant to the role"
    return dict(list(reasons.items())[:80])


def wording(record, language):
    return record.fields.get("wording_" + language)


def localization_review(records, language):
    return [row.id for row in records if needs_wording(row, language)]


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
    return public_title(education_display(record, language)["title"], language)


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
        if field == "bachelor's degree in database administration":
            areas[field] = ("database administration", "administration des bases de données")
        elif field == "specialized technician diploma in it development":
            areas[field] = ("software development", "développement informatique")
        else:
            return ""
    french = language == "fr"
    institution = clean(education_display(record, language).get("institution", ""))
    if french and re.match(r"^(?:Institut|École|Université)\b", institution, re.I):
        preposition = " à l’"
    else:
        preposition = " à " if french else " at "
    suffix = preposition + institution if institution and public_text(institution) else ""
    return ("Ma formation en " if french else "My training in ") + areas[field][french] + suffix



def education_statement(phrase, french):
    if not phrase:
        return ""
    return sentence(phrase.replace("Ma formation en ", "Mon parcours comprend une formation en ", 1)
                    if french else phrase.replace("My training in ", "My background includes training in ", 1))

def role_summary(options, plan):
    french = options.language == "fr"
    if plan.summary and (not options.job_id or not plan.evidence) and (reviewed := wording(plan.summary, options.language)):
        # Compact only exact sentence repetitions. Long distinct facts remain visible for review.
        return " ".join(distinct_lines(sentences(reviewed)))
    education = education_phrase(plan.education, options.language)
    if plan.evidence:
        example = plan.evidence[0]
        title = public_title(example.row.value, options.language)
        duty = next((item for item in example.duties if item.key in {"api", "testing", "interfaces", "containers", "automation", "ai_applications", "systems"}), None)
        if education and duty and example.scope != "team_context" and re.match(r"^(?:J['’]|Je |I |Nous |We )", example.prose):
            domains = {
                "api": ("REST APIs", "les API"),
                "testing": ("software testing", "les tests logiciels"),
                "interfaces": ("user interfaces", "les interfaces utilisateur"),
                "containers": ("containerized services", "les services conteneurisés"),
                "automation": ("automation", "l’automatisation"),
                "ai_applications": ("AI application integration", "l’intégration d’applications d’IA"),
                "systems": ("systems software", "les logiciels système"),
            }
            en, fr = domains[duty.key]
            if duty.key == "api" and not re.search(r"\bREST\b", example.prose, re.I):
                en = "APIs"
            context = "en projet" if example.row.section == "project" else "en entreprise"
            return (f"{education} est complétée par des travaux {context} sur {fr}."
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
    if education and options.job_id:
        return education_statement(education, french)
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
        if skill.row.section in {"project", "experience"}:
            group = ("Technologies used in projects or work", "Technologies utilisées en projet ou en entreprise")[french]
            name = skill.name
        else:
            _, family, name = skill_display(skill.name, skill.row.section, "fr" if french else "en")
            group = FAMILIES[family][french]
        groups.setdefault(group, []).append(name)
    return [{"title": group, "inline": ", ".join(values)} for group, values in groups.items()]


def cv_data(options, records, job=None, *, plan=None):
    plan = plan or build_plan(options, records, job)
    french = options.language == "fr"
    contacts = [clean(row.value) for section in ("location", "email", "phone", "website")
                for row in records if row.section == section and public_text(row.value)]
    sections = {}
    summary = role_summary(options, plan)
    if job and plan.summary and (reviewed := wording(plan.summary, options.language)):
        intro = list(distinct_lines(sentences(reviewed)))[:2]
        if intro and len(" ".join(intro).split()) <= rules()["documents"]["cv"]["summary_words"]:
            summary = " ".join(intro)
    if summary:
        sections[LABELS["summary"][french]] = [summary]
    work_order = ("project", "experience") if plan.evidence and plan.evidence[0].row.section == "project" and (
        plan.evidence[0].scope != "team_context" and any(duty.key in {"systems", "ai_applications", "automation"}
                                                       for duty in plan.evidence[0].duties)
    ) else ("experience", "project")
    for group in (*work_order, "technical", "education", "language", "certification"):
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
                fields = education_display(row, options.language) if group == "education" else row.fields
                context = [clean(fields[key]) for key in ("institution", "employer", "issuer", "location", "dates", "date")
                           if fields.get(key) and public_text(fields[key])]
                if group == "project":
                    scope = work_scope(row)
                    context_text = fold(" ".join(row.fields.get(field, "") for field in ("kind", "details", "responsibilities")))
                    coursework = re.search(r"\b(?:coursework|(?:42|1337) (?:school|systems|team)|course exercise)\b", context_text)
                    learning = re.search(r"\b(?:learning project|practiced)\b", context_text)
                    team = re.search(r"\b(?:team|collaborative|teammate)\b", context_text)
                    if scope == "ai_assisted":
                        context.append("Projet assisté par l’IA" if french else "AI-assisted project")
                    elif coursework:
                        context.append("Projet de formation" if french else "Coursework project")
                    elif learning or scope == "learning":
                        context.append("Projet d’apprentissage" if french else "Learning project")
                    elif scope == "team_context" and team:
                        context.append("Contexte du projet d’équipe" if french else "Team project context")
                items.append({
                    "title": title,
                    "subtitle": " · ".join(context),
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
            "typography": {"font_size": {"body": "10pt" if compact else "11pt", "name": "26pt", "section_titles": "12pt"}},
            "header": {"space_below_name": "4pt", "space_below_headline": "7pt"},
            "sections": {"space_between_text_based_entries": "4pt" if compact else "6pt"},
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
    scope: str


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
            "connections": [{"profile_id": example.row.id, "topics": [duty.key for duty in example.duties], "scope": example.scope}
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
        if not 12 <= len(line) <= 330:
            continue
        if french and re.match(r"^(?:J['’]|Je |Nous |Mon |Dans |Au |Lors |En |Sur |Chez |Ce projet |L[’']équipe )", line):
            yield line
        elif not french:
            if re.match(r"^(?:I |My |We |Our |During |On |In |At |This project |The team )", line):
                yield line
            elif re.match(r"^(?:Developed|Built|Implemented|Wrote|Added|Maintained|Configured|Tested|Automated|Contributed|Designed|Documented|Deployed|Integrated|Improved|Created|Supported|Worked|Reviewed) ", line):
                yield "I " + line[0].lower() + line[1:]


def job_duties(job, guide, french):
    if not job:
        return ()
    catalog = rules()["duties"]
    order = [*guide["duties"], *(key for key in catalog if key not in guide["duties"])]
    found = {}
    for section, raw, normalized in excerpts(job.description):
        if re.match(r"votre profil|profil du candidat|about you", normalized):
            break
        if section not in {"duties", "purpose"} or UNSUPPORTED_SCOPE.search(normalized):
            continue
        for key in order:
            pattern, en, fr = catalog[key]
            if key not in found and re.search(pattern, normalized):
                found[key] = Duty(key, fr if french else en, raw[:500])
    return tuple(found[key] for key in order if key in found)


def verified_skills(records, job, guide):
    values = {skill_key(row.value): Skill(clean(row.value), row) for row in unique_skills(records)}
    contextual = {}
    # A stack field provides project context. It does not establish personal proficiency.
    for row in records:
        stack = row.fields.get("technologies", "")
        if row.section not in {"project", "experience"} or not public_text(stack):
            continue
        for name in re.split(r"[,;\n•·]+|\s+/\s+", stack):
            name = clean(name.strip(" -"))
            if re.fullmatch(r"[\w][\w .+#/()-]{0,34}", name):
                contextual.setdefault(skill_key(name), Skill(name, row))
    candidates = values | {key: skill for key, skill in contextual.items() if key not in values}
    matches = technologies(job.description, [skill.name for skill in candidates.values()]) if job else {}
    values = {key: skill for key, skill in candidates.items() if key in values or not job or key in matches}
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
        "stage ai engineer": ("AI Engineer Internship", "Stage en ingénierie IA"),
        "ai engineer internship": ("AI Engineer Internship", "Stage en ingénierie IA"),
        "stage developpeur web": ("Web Development Internship", "Stage en développement web"),
    }
    target = re.sub(r"\s*\(\s*(?:possibilite d.embauche|possibilité d.embauche|potential for hire)[^)]*\)", "", target, flags=re.I).strip()
    if re.fullmatch(r"stage (?:pfe\s*[–—-]?\s*)?ai engineer", fold(target)):
        target = "Stage PFE en ingénierie IA" if french else "AI Engineer Internship"
    target = generic_titles.get(fold(target), (target, target))[french]
    employer = clean(job.company or "") if job and public_text(job.company or "") else ""
    duties = job_duties(job, guide, french)
    job_technologies = technologies(job.description, [skill.name for skill in skills]) if job else {}
    examples = []
    for row in records:
        if row.section not in {"project", "experience"} or not public_title(row.value, options.language):
            continue
        scope = work_scope(row)
        if row.section == "experience" and scope == "team_context" and row.fields.get("details"):
            scope = "professional"
        coursework = re.search(r"\b(?:42 school|coursework|course exercise|projet de formation)\b",
                               fold(row.fields.get("details", "") + " " + row.fields.get("kind", "")))
        for prose in evidence_prose(row, options.language):
            normalized = fold(prose)
            evidence_scope = scope
            if scope == "team_context" and coursework and row.fields.get("responsibilities") and re.match(
                    r"^(?:i (?:practiced|studied)|j['’]ai (?:pratique|etudie))\b", normalized):
                evidence_scope = "learning"
            if UNSUPPORTED_SCOPE.search(normalized):
                continue
            personal_claim = re.match(r"^(?:i |my |j['’]|je |mon |ma |mes )", normalized)
            if evidence_scope == "team_context" and personal_claim:
                continue
            connections = tuple(duty for duty in duties if re.search(rules()["duties"][duty.key][0], normalized))
            mentioned = technologies(prose, [skill.name for skill in skills])
            shared = tuple(skill.name for skill in skills if skill_key(skill.name) in mentioned
                           and skill_key(skill.name) in job_technologies)
            if not job or connections or shared:
                examples.append(Example(row, prose, connections, shared, evidence_scope))
    examples.sort(key=lambda example: (
        not any(duty.key != "development" for duty in example.duties),
        example.scope == "team_context",
        guide["role"] == "systems" and not any(duty.key == "systems" for duty in example.duties),
        not any(duty.key in {"ai_applications", "document_processing"} for duty in example.duties), not bool(example.duties), not bool(example.technologies),
        -len(example.duties), -len(example.technologies),
    ))
    limit = 1 if style == "concise" else rules()["documents"][options.kind].get("examples", 2)
    best_by_record = {}
    for example in examples:
        best_by_record.setdefault(example.row.id, example)
    evidence = tuple(best_by_record.values())[:limit]
    return Plan(positioning, target, employer, duties, evidence, skills,
                next((row for row in records if row.section == "education"), None),
                next((row for row in records if row.section == "summary"), None),
                options.attachments, tuple(row.id for row in records))


def sentence(text):
    return text if text.endswith((".", "!", "?")) else text + "."


def contextual_example(example, french):
    prose = sentence(example.prose)
    row = example.row
    name = public_title(row.value, "fr" if french else "en") if row.section == "project" else row.fields.get("employer", "")
    if name and public_text(name) and re.match(r"^(?:J['’]|Je |Nous |I |We )", prose):
        if row.section == "project":
            prefix = f"Sur le projet {name}, " if french else f"On the {name} project, "
        else:
            prefix = f"Chez {name}, " if french else f"At {name}, "
        prose = prefix + (prose if prose.startswith("I ") else prose[0].lower() + prose[1:])
    elif row.section == "project" and name and fold(name) not in fold(prose):
        prose = f"{name} — {prose}"
    return prose


LEARNING = {
    "ai_applications": (
        "I would like to learn how to evaluate an AI-assisted workflow against real operational needs.",
        "J’aimerais apprendre à évaluer un processus assisté par l’IA à partir de besoins opérationnels concrets.",
    ),
    "automation": (
        "I would like to learn how your team selects workflows to automate and checks their results.",
        "J’aimerais apprendre à choisir les tâches qui se prêtent à l’automatisation et à vérifier les résultats obtenus.",
    ),
    "testing": (
        "I would like to learn how your team turns requirements into test cases and investigates failures.",
        "J’aimerais apprendre à traduire les exigences en cas de test et à analyser les défaillances observées.",
    ),
    "api": (
        "I would like to deepen my understanding of how your team designs, tests and maintains its API contracts.",
        "J’aimerais approfondir ma pratique de la conception et du test des contrats d’API au sein de votre équipe.",
    ),
    "hardware_verification": (
        "I would like to learn how verification teams turn hardware and software interface specifications into reproducible tests.",
        "J’aimerais apprendre à transformer les spécifications d’interface entre matériel et logiciel en tests reproductibles.",
    ),
    "systems": (
        "I would like to learn how your team isolates faults and verifies fixes on the target platform.",
        "J’aimerais apprendre comment votre équipe isole les anomalies et vérifie les corrections sur la plateforme cible.",
    ),
    "deployment": (
        "I would like to learn how your team verifies and documents changes before deploying them.",
        "J’aimerais apprendre comment votre équipe vérifie et documente les changements avant leur mise en service.",
    ),
}


def draft(options, records, job, *, style="standard", plan=None):
    plan = plan or build_plan(options, records, job, style=style)
    french = options.language == "fr"
    target = plan.target or ("Stage" if french else "Internship")
    employer = ((" chez " if french else " at ") + plan.employer) if plan.employer else ""
    subject = ("Objet : Candidature — " if french else "Subject: Application — ") + target
    if options.kind == "email":
        subject += employer
    greeting = "Madame, Monsieur," if french else "Dear hiring team,"
    french_target = target[0].lower() + target[1:] if target.startswith("Stage ") else f"stage « {target} »"
    if plan.target:
        intro = f"Je vous propose ma candidature pour le {french_target}{employer}." if french else f"I am applying for the {target}{employer}."
    else:
        intro = "Je vous propose ma candidature pour un stage." if french else "I am writing to apply for an internship."
    education = education_phrase(plan.education, options.language)
    study_intro = education_statement(education, french)
    name = labels(records, "name")
    signature = ("Cordialement," if french else "Kind regards,") + "\n" + name
    examples = [contextual_example(example, french) for example in plan.evidence]
    listed_skills = join_list([skill.name for skill in plan.skills if technical(skill.row)][:2], french)
    letter = options.kind == "letter"
    if not letter:
        focus = next((duty for duty in plan.duties if duty.key != "development"), None)
        introduction = study_intro or (
            f"Je m’appelle {name}." if french else f"My name is {name}."
        ) if name else ""
        opening = " ".join(filter(None, (intro, introduction)))
        example = examples[0] if examples else (f"Mes compétences techniques comprennent {listed_skills}." if french
                                                 else f"My technical skills include {listed_skills}.") if listed_skills else ""
        attachment = {
            frozenset({"cv", "letter"}): ("My CV and cover letter are attached.", "Vous trouverez mon CV et ma lettre de motivation en pièces jointes."),
            frozenset({"cv"}): ("My CV is attached.", "Vous trouverez mon CV en pièce jointe."),
            frozenset({"letter"}): ("My cover letter is attached.", "Vous trouverez ma lettre de motivation en pièce jointe."),
        }.get(plan.attachments)
        interest = ""
        if focus and examples:
            interest = (f"La perspective de contribuer à {focus.phrase} m’intéresse particulièrement." if french
                        else f"I would welcome the chance to contribute to the team’s work on {focus.phrase}.")
            interest = interest.replace("à le ", "au ").replace("à les ", "aux ")
        example = " ".join(filter(None, (example, interest)))
        closing = "Je reste à votre disposition pour un entretien." if french else "I would be glad to discuss my application with you."
        final_paragraph = " ".join(filter(None, (attachment[french] if attachment else "", closing)))
        return "\n\n".join(filter(None, (subject, greeting, opening, example, final_paragraph, signature))).rstrip()

    focus = next((duty for duty in plan.duties if duty.key != "development"), next(iter(plan.duties), None))
    if focus:
        place = f" proposé par {plan.employer}" if plan.employer else ""
        intro = (f"Le {french_target}{place} m’intéresse pour ses missions liées à {focus.phrase}." if french
                 else f"I am applying for the {target}{employer} because it would let me work on {focus.phrase}.")
        intro = intro.replace("à le ", "au ").replace("à les ", "aux ")
    body = []
    used_topics = set()
    for example, prose in zip(plan.evidence, examples):
        unused = [item for item in example.duties if item.key not in used_topics]
        duty = next((item for item in unused if item.key != "development"), next(iter(unused), None))
        if duty:
            used_topics.add(duty.key)
            if example.scope == "team_context":
                link = (f"Ce projet m’a donné un point de comparaison pour aborder {duty.phrase}." if french
                        else f"That project provides context for how I would approach {duty.phrase}.")
            else:
                link = {
                    "automation": ("That experience would help me turn workflow requirements into steps the team can test.",
                                   "Je pourrais mettre cette expérience à profit pour décomposer les processus à automatiser en étapes vérifiables."),
                    "testing": ("I would apply the same care to testing changes and checking how the workflow behaves.",
                                "Je pourrais appliquer cette démarche pour tester les changements et vérifier le comportement du processus."),
                }.get(duty.key, (f"I would bring that experience to the team’s work on {duty.phrase}.",
                                 f"Je pourrais m’appuyer sur cette pratique pour contribuer à {duty.phrase}."))[french]
            if focus and focus.key == "hardware_verification" and duty.key == "systems":
                link = ("I would build on this systems programming foundation when reasoning about software behavior at hardware interfaces."
                        if not french else "Je pourrais m’appuyer sur ces bases en programmation système pour aborder le comportement logiciel aux interfaces matérielles.")
            prose += " " + link.replace("à le ", "au ").replace("à les ", "aux ")
        body.append(prose)
    if education:
        if body:
            body[0] = study_intro + " " + body[0]
        else:
            body.append(f"{education} constitue la base de ma candidature." if french
                        else f"{education} provides a foundation for this application.")
    if not body and not job and listed_skills:
        body.append(f"Mes compétences techniques comprennent {listed_skills}." if french
                    else f"My technical skills include {listed_skills}.")
    if focus:
        learning = LEARNING.get(focus.key, (
            f"I would like to develop my practice of {focus.phrase} on a project with your team.",
            f"J’aimerais approfondir ma pratique dans ce domaine en travaillant sur un projet avec votre équipe.",
        ))
        body.append(learning[french])
    close = ("Je vous remercie pour l’attention portée à ma candidature et reste à votre disposition pour un entretien."
             if french else "Thank you for considering my application. I would welcome the opportunity to discuss the role.")
    signature = ("Veuillez agréer, Madame, Monsieur, mes salutations distinguées." if french else "Kind regards,") + "\n" + name
    return "\n\n".join([subject, greeting, intro, *body, close, signature]).rstrip()

def email_parts(value, fallback):
    first, _, body = value.partition("\n")
    if match := re.match(r"(?:Subject|Objet)\s*:\s*(.+)", first, re.I):
        return match[1], body.lstrip()
    return fallback, value
