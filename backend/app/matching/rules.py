"""Evidence-based matching for English and French internship descriptions."""

import re

from app.discovery.rules import destination_list, fold, location_matches, word
from app.matching.competencies import PROGRAMMING, domains, role_evidence
from app.profile.normalization import TECH_NAMES, key_for

VERSION = "matching-v8"
TECH = ("Python Django FastAPI Flask Java JavaScript TypeScript React Vue Angular SQL PostgreSQL MySQL "
        "Docker Kubernetes Linux Git GitLab Jenkins Terraform AWS Azure Go Rust PHP Laravel Spring Kotlin "
        "C++ C# C R HTML CSS ServiceNow Node.js Ruby PowerShell Bash .NET Jira CMake GoogleTest GMock UART MCP LLM FPGA RTL VHDL Verilog QuestaSim Makefiles").split() + ["Power Automate", "Embedded Linux", "Gemini API"]
REQUIRED = re.compile(r"\b(required|must|essential|requirements|exige\w*|obligatoire\w*|requis\w*|indispensable\w*)\b")
PREFERRED = re.compile(r"\b(preferred|nice.to.have|a plus|souhait\w*|apprecie\w*|appreciated|idealement|atout\w*|bonus)\b|\(\s*plus\s*\)")
CANDIDATE = re.compile(r"\b(knowledge|experience|proficiency|familiar(?:ity)?|proficient|maitris\w*|connaissance\w*|competence\w*|bases)\b")
HEADINGS = (
    ("background", r"présentation de l[’']équipe|pourquoi nous rejoindre|à propos de nous|about (?:us|the company)|who we are|our (?:company|partners|benefits)|company (?:overview|background)|additional information|informations complémentaires|what you will gain|soft skills|technological partners|nos partenaires|comment se déroule le processus de recrutement"),
    ("duties", r"vos missions|missions|(?:key )?responsibilities|domaines d[’']intervention|what you(?:’|')ll do|what you will do"),
    ("profile", r"vos atouts pour nous rejoindre|profil (?:recherché|souhaité)|your profile|candidate profile|qualifications|what you bring"),
    ("environment", r"technical environment|environnement technique"),
    ("required", r"(?:required skills|requirements|required|compétences requises|prérequis)(?=[ \t]*(?:[:\r\n]|$))"),
    ("preferred", r"(?:preferred skills|preferred|nice.to.have|atouts)(?=[ \t]*(?:[:\r\n]|$))"),
)
SECTION = re.compile(
    "|".join(rf"(?P<{kind}>(?<!\w)(?:{pattern})(?!\w))" for kind, pattern in HEADINGS),
    re.I,
)
BACKGROUND = re.compile(
    r"\b(partenaire\w* technologique\w*|technology partners?|partner ecosystem|point de vue|our clients include)\b"
)
TOPICS = {
    "Web development": r"\b(web|full.stack|backend|frontend|html|css|javascript|react|angular|next\.js|api(?:s)?)\b",
    "AI": r"\b(ia|ai|genai|intelligence artificielle|artificial intelligence|machine learning|llm|ollama|gemini)\b",
    "Systems": r"\b(linux|systems? programming|programmation systeme|embedded|embarque|networking|reseaux?|fpga|vhdl|rtl|questasim|soc)\b",
    "DevOps": r"\b(devops|cloud|docker|kubernetes|terraform|deployment|deploiement)\b",
    "Databases": r"\b(database|bases? de donnees|sql|postgresql|mysql)\b",
    "Automation": r"\b(automation|automatisation|workflow\w*|automatis\w*|ci/cd|pipeline\w*)\b",
}
EDUCATION = {
    "engineering school": r"ecole[s]? d.ingenieur[s]?|engineering school|engineering degree|engineering student|engineering or master[’']s student|cycle ingenieur|diplome d.ingenieur",
    "business school": r"ecole[s]? de commerce|, de commerce|business school",
    "university": r"universit\w*|college|faculte|faculty",
    "career change": r"reconversion professionnell\w*|career chang\w*",
    "master": r"\bmaster(?:[’']s)?\b|bac\s*\+\s*5",
    "bachelor": r"\bbachelor\b|\blicence\b|bac\s*\+\s*3",
}
LANGUAGES = {"English": r"english|anglais", "French": r"french|francais", "Arabic": r"arabic|arabe"}
DURATION = re.compile(r"\b(\d{1,2})(?:\s*(?:-|–|to|a)\s*(\d{1,2}))?\s*(?:mois|months?)\b")
START = re.compile(r"\b(?:a partir (?:du|de|d.)|debut(?:ant)?|start(?:ing)?(?: (?:date|from|in|on))?|demarr(?:age|ant|e)(?: (?:en|le))?)\s*[: -]*")
MONTHS = ("janvier january", "fevrier february", "mars march", "avril april", "mai may", "juin june",
          "juillet july", "aout august", "septembre september", "octobre october", "novembre november", "decembre december")
EUROPEAN_DATE = re.compile(r"\b([0-3]?\d)[/.]([01]?\d)[/.](20\d{2})\b")
DATE = re.compile(r"\b(20\d{2})(?:-(0[1-9]|1[0-2])(?:-([0-3]\d))?)?\b")
NAMED_DATE = re.compile(
    rf"\b(?:(\d{{1,2}})\s+)?({'|'.join(' '.join(MONTHS).split())})(?:\s+(\d{{1,2}}),?)?\s+(20\d{{2}})\b"
)


def excerpts(description):
    """Recognize inline headings because some feeds flatten HTML into a single line."""
    section = ""
    index = 0
    for heading in [*SECTION.finditer(description), None]:
        block = description[index:heading.start() if heading else len(description)]
        for raw in re.split(r"\n+|(?<=[.!?;])\s+", block):
            line = raw.strip(" \t•:-")
            if line:
                yield section, line, fold(line)
        if heading:
            section, index = heading.lastgroup, heading.end()


def technology(term, raw, text):
    if term == "linux":
        return word("linux", re.sub(r"\b(?:embedded linux|linux embarque)\b", "", text))
    if term == "embedded linux":
        return bool(re.search(r"\b(?:embedded linux|linux embarque)\b", text))
    if term == "c++":
        return bool(re.search(r"(?<![\w+])c\+\+(?:\d{2})?(?![\w+])", text))
    if term == "makefiles":
        return bool(re.search(r"\bmakefiles?\b", text))
    if term == "llm":
        return bool(re.search(r"\b(?:llms?|large language models?)\b", text))
    if term in {"c", "r", "go"}:
        name = term.upper() if len(term) == 1 else "Go"
        if term == "go" and word("golang", text):
            return True
        # Case-sensitive letter tokens, excluding contractions, lane markers and C++/C#.
        return bool(re.search(rf"(?<![\w.'’]){name}(?![\w+#'’])", raw)) and (
            bool(re.search(r"\b(langage|language|programming|programmation|coding)\b", text))
            or bool(re.search(rf"(?:[:,/&]|\band\b|\bet\b)\s*{name}\b|\b{name}\s*[,/]", raw))
            or raw.strip(" .-•") == name
        )
    if term == "vue":
        return word("vue.js", text) or bool(re.search(r"\bVue(?!\s+(?:sur|de|d[’']))\b", raw))
    aliases = TECH_ALIASES.get(term, ())
    return word(term, text) or any(word(alias, text) for alias in aliases)


TECH_ALIASES = {}
for alias, name in TECH_NAMES.items():
    if alias != name.casefold() and len(alias) > 2:
        TECH_ALIASES.setdefault(name.casefold(), []).append(alias)


def skill_key(name):
    return key_for("skill", name)


def technologies(description, skills=()):
    catalog = {skill_key(name): name for name in TECH}
    for name in skills:
        catalog.setdefault(skill_key(name), name)
    found = {}
    for section, raw, text in excerpts(description):
        if section == "background" or BACKGROUND.search(text):
            continue
        category = (
            "Optional" if re.search(r"\b(?:beneficierez d.une formation|training provided|we will train|learn on the job)\b", text)
            else "Preferred" if PREFERRED.search(text) or section == "preferred"
            else "Required" if REQUIRED.search(text) or section == "required"
            else "Preferred" if section == "profile" and CANDIDATE.search(text)
            else "Optional"
        )
        for term, name in catalog.items():
            if technology(term, raw, text):
                strength = {"Required": 3, "Preferred": 2, "Optional": 1}
                previous = found.get(term)
                if not previous or strength[category] > strength[previous[1]]:
                    found[term] = (name, category, raw)
    return found


def timing(text):
    if named := NAMED_DATE.search(text):
        first, name, last, year = named.groups()
        return int(year), next(i for i, names in enumerate(MONTHS, 1) if name in names.split()), int(first or last or 0)
    if numeric := EUROPEAN_DATE.search(text):
        day, month, year = map(int, numeric.groups())
        if 1 <= day <= 31 and 1 <= month <= 12:
            return year, month, day
    if numeric := DATE.search(text):
        return tuple(int(v or 0) for v in numeric.groups())
    return None



MONTH_NAMES = {name: index for index, names in enumerate(MONTHS, 1) for name in names.split()}
MONTH_RANGE = re.compile(
    rf"\b({'|'.join(MONTH_NAMES)})(?:\s+(20\d{{2}}))?\s*(?:and|et|to|a|[-–—])\s*"
    rf"({'|'.join(MONTH_NAMES)})\s+(20\d{{2}})\b"
)


def start_window(value):
    if match := MONTH_RANGE.search(value):
        first, initial_year, last, final_year = match.groups()
        begin, end = MONTH_NAMES[first], MONTH_NAMES[last]
        year = int(final_year)
        start = (int(initial_year) if initial_year else year - (begin > end), begin, 0)
        finish = (year, end, 0)
        if start <= finish:
            return start, finish
        return None
    date = timing(value)
    return (date, date) if date else None


def date_label(value):
    return "-".join(f"{part:02d}" for part in value if part)

def months(text):
    match = DURATION.search(text)
    return (int(match[1]), int(match[2] or match[1])) if match else None


def fact_text(record):
    return fold(" ".join([record.value, *record.fields.values()]))


def experience_months(record):
    dates = fold(record.fields.get("dates"))
    parts = re.split(r"\s+[-–—]\s+|\s+(?:to|a)\s+", dates, maxsplit=1)
    periods = [timing(part) for part in parts]
    if len(periods) == 2 and all(periods):
        start, end = periods
        if start[1] and end[1]:
            return max(0, (end[0] - start[0]) * 12 + end[1] - start[1])
    period = months(dates)
    return period[0] if period else 0


def rank_evidence(records, terms, role_topics):
    ranked = {"project": [], "experience": []}
    for record in records:
        if record.section not in ranked:
            continue
        contribution = " ".join(record.fields.get(k, "") for k in ("details", "responsibilities", "features"))
        stack = record.fields.get("technologies", "")
        body = fold(contribution)
        score = sum(
            (5 if primary else 3) * bool(re.search(TOPICS[topic], body))
            + 2 * bool(re.search(TOPICS[topic], fold(record.fields.get("features", ""))))
            + bool(re.search(TOPICS[topic], fold(stack)))
            for topic, primary in role_topics.items()
        )
        for term in terms:
            if technology(term, contribution, body):
                score += 3
            elif technology(term, stack, fold(stack)):
                score += 1
        if score:
            ranked[record.section].append((score, record.value))
    return {
        section: [label for _, label in sorted(values, key=lambda item: -item[0])]
        for section, values in ranked.items()
    }


def evaluate(job, records):
    skills = {}
    for record in records:
        if record.section in {"programming", "framework", "skill"}:
            skills.setdefault(skill_key(record.value), TECH_NAMES.get(fold(record.value), record.value))
    terms = technologies(job.description, skills.values())
    matches, gaps, important, evidence, concerns, unknown = [], [], [], [], [], []
    supporting = {}
    technical_points = technical_possible = 0
    conditions = {}
    transferable = []
    targets = {}
    unresolved = []
    preferred_gaps, required_gaps, conflicts = [], [], []
    duties, opening = [], []

    def add(label, raw):
        if label not in supporting:
            important.append(label)
            supporting[label] = raw

    def assess(section, label, raw, satisfied):
        key = f"{section} · {label}"
        if key in supporting:
            return
        add(key, raw)
        conditions[key] = "unknown" if satisfied is None else "supported" if satisfied else "conflict"
        if satisfied is None:
            unresolved.append(key)
            unknown.append(f"Verify {section.lower()} · {label}")
        elif satisfied:
            evidence.append(f"{section} · {label}")
        else:
            concerns.append(f"{section} differs from verified profile · {label}")
            if section in {"Start", "Duration"}:
                conflicts.append(key)

    groups = {}
    technical_groups = []
    for term, (label, category, raw) in terms.items():
        add(f"{category} · {label}", raw)
        if category == "Optional":
            continue
        alternative = bool(re.search(r"\b(?:ou|or)\b", fold(raw)))
        if alternative:
            clauses = re.split(r"\b(?:plus|as well as|ainsi que|and|et)\b", fold(raw))
            clause = next((part for part in clauses if technology(term, part, part)), "")
        else:
            clause = ""
        group = (category, (raw, clause) if re.search(r"\b(?:ou|or)\b", clause) else term)
        groups.setdefault(group, []).append((term, label))
    for (category, _), members in groups.items():
        excerpt = terms[members[0][0]][2]
        weight = 4 if category == "Required" else 2
        hits = [label for term, label in members if term in skills]
        label = " / ".join(name for _, name in members)
        alternative_language = bool(re.search(
            r"\b(?:ou (?:dans )?un autre langage|or another (?:programming )?language)\b", fold(excerpt)))
        if not hits and alternative_language:
            if alternate := next((name for key, name in skills.items() if key in PROGRAMMING), None):
                hits = [alternate]
                label += " / another programming language"
        technical_possible += weight
        relationship = next(((term, skills["linux"]) for term, _ in members
                             if term == "embedded linux" and "linux" in skills), None)
        if hits:
            matches.extend(hits)
            technical_points += weight
            state = "verified"
        else:
            state = "transferable" if relationship else "unverified"
            if relationship:
                transferable.append(f"{relationship[1]} → Embedded Linux: related operating-system experience; embedded work is unverified.")
            if skills and not alternative_language:
                gaps.append(label)
            (required_gaps if category == "Required" else preferred_gaps).append(label)
            if category == "Required":
                unresolved.append(f"{category} · {label}")
                unknown.append(f"Verify technical evidence · {label}")
        technical_groups.append(dict(label=label, category=category, status=state, matches=hits,
                                     weight=weight, excerpt=excerpt[:420]))
    confirmed_duration = getattr(job, "duration_months", None)
    if confirmed_duration:
        candidate = next((value for r in records if r.section == "duration" and (value := months(fact_text(r)))), None)
        assess("Duration", f"{confirmed_duration} months", "Owner-confirmed listing duration",
               None if candidate is None else candidate[0] <= confirmed_duration <= candidate[1])
    if not any(category != "Optional" for _, category, _ in terms.values()):
        unknown.append("Technical requirements unspecified or unrecognized")

    for topic in domains(job.title):
        targets[topic] = job.title
    role_topics = {topic: True for topic, pattern in TOPICS.items() if re.search(pattern, fold(job.title))}
    segments = list(excerpts(job.description))
    structured_education = any(section in {"profile", "required"} and any(re.search(pattern, text) for pattern in EDUCATION.values())
                               for section, _, text in segments)
    for section, raw, text in segments:
        if section == "background" or BACKGROUND.search(text):
            continue
        if section == "duties" and len(duties) < 8:
            duties.append(raw[:420])
        if section in {"duties", "profile", "required"}:
            for topic in domains(raw):
                targets.setdefault(topic, raw[:420])
        if not section and len(opening) < 2:
            opening.append(raw[:280])
        if section in {"profile", "duties", "preferred"}:
            for topic, pattern in TOPICS.items():
                if re.search(pattern, text):
                    role_topics.setdefault(topic, False)
                    add("Role interest · " + topic, raw)
        education = [label for label, pattern in EDUCATION.items() if re.search(pattern, text)]
        if education and (section in {"profile", "required", "preferred"} or
                          (not structured_education and (REQUIRED.search(text) or re.search(r"etudiant|student|enrolled", text)))):
            facts = [fact_text(r) for r in records if r.section == "education"]
            accepted = any(re.search(EDUCATION[label], fact) for label in education for fact in facts)
            if section == "preferred" or PREFERRED.search(text):
                add("Preferred education · " + " / ".join(education), raw)
            else:
                final_year = bool(re.search(r"\b(?:final[- ]year|derniere annee)\b", text))
                if final_year and not any(re.search(r"\b(?:final[- ]year|derniere annee)\b", fact) for fact in facts):
                    accepted = False
                assess("Education", " / ".join(education), raw, True if accepted else None)
        for language, pattern in LANGUAGES.items():
            if re.search(rf"\b(?:{pattern})\b", text) and (section in {"profile", "required"} or REQUIRED.search(text) or re.fullmatch(rf"(?:{pattern})[.]?", text)):
                facts = [fact_text(r) for r in records if r.section == "language"]
                known = any(re.search(rf"\b(?:{pattern})\b", fact) for fact in facts)
                assess("Language", language, raw, True if known else None)
        if required_years := re.search(r"\b(\d+)\+?\s*(?:years?|ans?)\s+(?:of |d.)?experience", text):
            count = int(required_years[1])
            # One documented role of sufficient length is evidence. Shorter or undated
            # records may overlap or omit qualifying work, so they remain unconfirmed.
            qualifies = any(experience_months(record) >= 12 * count for record in records if record.section == "experience")
            assess("Experience", f"{count}+ years", raw, True if qualifies else None)
        if not confirmed_duration and (requested := months(text)):
            label = str(requested[0]) if requested[0] == requested[1] else f"{requested[0]}–{requested[1]}"
            candidate = next((value for r in records if r.section == "duration" and (value := months(fact_text(r)))), None)
            assess("Duration", label + " months", raw, None if not candidate else max(candidate[0], requested[0]) <= min(candidate[1], requested[1]))
        if start := START.search(text):
            window = start_window(text[start.end():start.end() + 80])
            if window is None:
                unknown.append("Start requirement stated but could not be parsed")
                unresolved.append("Start date")
            else:
                earliest, latest = window
                label = date_label(earliest)
                if earliest != latest:
                    label += " to " + date_label(latest)
                candidate = next((value for r in records if r.section == "availability" and not re.search(r"\b(?:if|si|confirm\w*)\b", fact_text(r)) and (value := timing(fact_text(r)))), None)
                precision = sum(bool(part) for part in latest)
                comparable = min(precision, sum(bool(part) for part in candidate)) if candidate else 0
                if comparable and candidate[:comparable] != latest[:comparable]:
                    satisfied = candidate[:comparable] < latest[:comparable]
                else:
                    satisfied = True if comparable == precision else None
                assess("Start", label, raw, satisfied)
        if re.search(r"\b(apply by|deadline|submit|send your|joindre|envoyer|date limite|postuler)\b", text):
            add("Application · " + raw, raw)

    for _, raw, text in segments:
        if re.search(r"niveau d.anglais|english (?:assessment|level|proficiency)", text):
            assess("Language", "English assessment", raw, None)
    for group in ("Education", "Experience", "Language", "Duration", "Start"):
        if not any(label.startswith(group + " ·") for label in important):
            unknown.append(group + " requirement not extracted")
    destinations = destination_list(r.value for r in records if r.section == "destination")
    remote = bool(re.search(r"\b(fully remote|full remote|100% remote|100% teletravail|entierement a distance|fully distributed)\b", fold(job.description + " " + job.title)))
    if destinations and (job.location or remote):
        assess("Location", job.location or "Remote", job.location or job.title,
               any(location_matches(place, job.location, remote) for place in destinations))
    else:
        unknown.append("Location comparison unavailable")
    ranked = rank_evidence(records, terms, role_topics)
    projects, experience = ranked["project"], ranked["experience"]
    if required_gaps:
        concerns.append("Review mandatory technical evidence for " + ", ".join(required_gaps))
    work_mode = ("Remote" if remote or fold(job.location) == "remote" else
                 "Hybrid mentioned" if re.search(r"\b(hybrid|hybride)\b", fold(job.description)) else
                 "On-site mentioned" if re.search(r"\b(on.site|presentiel)\b", fold(job.description)) else "Unspecified")
    talking_points = []
    if projects or experience:
        example = (projects or experience)[0]
        talking_points.append(f"Discuss the evidence from {example} and identify your specific contribution.")
    if matches:
        talking_points.append("Explain how you applied " + ", ".join(matches[:3]) + " to work relevant to this posting")
    if duties:
        talking_points.append("Identify which posted responsibility best fits your documented work")
    scope = role_evidence(dict(sorted(targets.items())), records, skill_key)
    relevance = getattr(job, "priority", None)
    if relevance is None:
        from app.discovery.rules import relevance_priority
        relevance = relevance_priority(job.title, job.description)
    role_points = sum(row["points"] for row in scope)
    role_possible = 3 * len(scope)
    role_score = round(100 * role_points / role_possible) if role_points and relevance > 0 else None
    technical_score = round(100 * technical_points / technical_possible) if technical_points else None
    for row in scope:
        if row.get("section") == "experience" and row["candidate"] not in experience:
            experience.append(row["candidate"])
        if row.get("section") == "project" and row["candidate"] not in projects:
            projects.append(row["candidate"])

    overall = None
    if relevance > 0 and (role_points or technical_points):
        components = [(role_score, 40)] if role_score is not None else []
        if technical_score is not None:
            components.append((technical_score, 60))
        overall = round(sum(score * weight for score, weight in components) / sum(weight for _, weight in components))
        substantive_conditions = any(key.startswith(("Education ·", "Start ·", "Duration ·"))
                                     and value == "supported" for key, value in conditions.items())
        if overall == 100 and (unresolved or technical_score is None or not substantive_conditions):
            overall = None
    known = sum(status != "unknown" for status in conditions.values()) + sum(group["status"] == "verified" for group in technical_groups)
    assessed = len(conditions) + len(technical_groups)
    if relevance <= 0:
        recommendation = "Review software relevance and responsibilities before using a match score."
    elif overall is None:
        recommendation = "Potential opportunity · insufficient comparable evidence."
    elif conflicts:
        recommendation = "Deprioritize until the confirmed schedule conflict is resolved."
    elif required_gaps or unresolved:
        recommendation = "Potential opportunity · confirm eligibility and check mandatory qualifications."
    else:
        recommendation = "Review the opportunity against the verified evidence and confirm remaining eligibility."
    for row in scope:
        if row["scope"] == "transferable":
            transferable.append(f"{row['candidate']} → {row['topic']}: {row['note']}")
    learning = [f"Review {group['label']} ({group['category'].lower()})" for group in technical_groups
                if group["status"] != "verified"]
    if not learning and relevance > 0:
        learning = [f"Practice discussing {row['topic'].lower()} in the context of the listed duties."
                    for row in scope if row["scope"] in {"unverified", "transferable", "team_context"}][:3]
    return dict(
        version=VERSION, score=overall,
        assessment_scope=("combined" if role_score is not None and technical_score is not None else
                          "role evidence only" if role_score is not None else
                          "technical evidence only" if technical_score is not None else "unscored"),
        role_score=role_score, role_evidence=scope, technical_groups=technical_groups,
        transferable=list(dict.fromkeys(transferable)), conditions=conditions, recommendation=recommendation,
        learning_points=learning[:8],
        summary=opening or duties[:2],
        responsibilities=duties,
        required_skills=[label for label, category, _ in terms.values() if category == "Required"],
        preferred_skills=[label for label, category, _ in terms.values() if category == "Preferred"],
        required_gaps=required_gaps,
        preferred_gaps=preferred_gaps,
        incompatibilities=conflicts,
        workplace=work_mode,
        talking_points=talking_points,
        technical_score=technical_score,
        unresolved_requirements=list(dict.fromkeys(unresolved)),
        evidence_coverage=round(100 * known / assessed) if assessed and (relevance > 0 or technical_groups) else None,
        basis=(f"Technical {technical_points}/{technical_possible} · role evidence {role_points}/{role_possible}"
               if technical_possible or role_possible else "No comparable technical or role evidence"),
        matching=matches, missing=gaps, requirements=important,
        supporting={label: excerpt[:420] for label, excerpt in supporting.items()},
        unknown=list(dict.fromkeys(unknown)), concerns=concerns, evidence=evidence,
        projects=projects, experience=experience,
        eligibility=("Schedule conflicts with verified availability or duration" if conflicts else
                     "Review mandatory requirements" if required_gaps or unresolved else "Eligibility needs confirmation"),
        apply=[*matches, *projects[:2], *experience[:2]], skip=concerns,
        adjustments=["Highlight " + item for item in [*projects[:2], *experience[:2], *matches[:4]]],
    )
