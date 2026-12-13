"""Evidence-based matching for English and French internship descriptions."""

import re

from app.discovery.rules import destination_list, fold, location_matches, word
from app.matching.competencies import PROGRAMMING, domains, role_evidence, work_scope
from app.profile.normalization import TECH_NAMES, key_for
from app.matching.posting import ACTION, BACKGROUND, excerpts, posting_summary
from app.matching.eligibility import LANGUAGES, FIELD, academic_fit, academic_types, language_fit, language_level_in_line

VERSION = "matching-v9"
TECH = ("Python Django FastAPI Flask Java JavaScript TypeScript React Vue Angular SQL PostgreSQL MySQL "
        "Docker Kubernetes Linux Git GitLab Jenkins Terraform AWS Azure Go Rust PHP Laravel Spring Kotlin "
        "C++ C# C R HTML CSS ServiceNow Node.js Ruby PowerShell Bash .NET Jira CMake GoogleTest GMock UART MCP LLM FPGA RTL VHDL Verilog QuestaSim Xcelium SystemVerilog YAML Makefiles").split() + ["Power Automate", "Embedded Linux", "Embedded C", "Gemini API"]
REQUIRED = re.compile(r"\b(required|must|essential|requirements|exige\w*|obligatoire\w*|requis\w*|indispensable\w*)\b")
PREFERRED = re.compile(r"\b(preferred|nice.to.have|a plus|souhait\w*|apprecie\w*|appreciated|idealement|atout\w*|bonus)\b|\(\s*plus\s*\)")
CANDIDATE = re.compile(r"\b(knowledge|experience|proficiency|familiar(?:ity)?|proficient|maitris\w*|connaissance\w*|competence\w*|bases)\b")
TOPICS = {
    "Web development": r"\b(web|full.stack|backend|frontend|html|css|javascript|react|angular|next\.js|api(?:s)?)\b",
    "AI": r"\b(ia|ai|genai|intelligence artificielle|artificial intelligence|machine learning|llm|ollama|gemini)\b",
    "Systems": r"\b(linux|systems? programming|programmation systeme|embedded|embarque|networking|reseaux?|fpga|vhdl|rtl|questasim|soc|irc|pipes|redirections|signals)\b",
    "DevOps": r"\b(devops|cloud|docker|kubernetes|terraform|deployment|deploiement)\b",
    "Databases": r"\b(database|bases? de donnees|sql|postgresql|mysql)\b",
    "Automation": r"\b(automation|automatisation|workflow\w*|automatis\w*|ci/cd|pipeline\w*)\b",
}
DURATION = re.compile(r"\b(\d{1,2})(?:\s*(?:-|–|to|a)\s*(\d{1,2}))?\s*(?:mois|months?)\b")
START = re.compile(r"\b(?:date de debut|start date|starting date|date de demarrage|"
                   r"a partir (?:du |de |d['’])|debut(?:ant)? (?:en|le) |start(?:ing)? (?:from|in|on) |"
                   r"demarr(?:age|ant|e) (?:en|le|entre) |(?:start|debut|demarrage)\s*:)\s*[: -]*")
MONTHS = ("janvier january", "fevrier february", "mars march", "avril april", "mai may", "juin june",
          "juillet july", "aout august", "septembre september", "octobre october", "novembre november", "decembre december")
EUROPEAN_DATE = re.compile(r"\b([0-3]?\d)[/.]([01]?\d)[/.](20\d{2})\b")
DATE = re.compile(r"\b(20\d{2})(?:-(0[1-9]|1[0-2])(?:-([0-3]\d))?)?\b")
NAMED_DATE = re.compile(
    rf"\b(?:(\d{{1,2}})\s+)?({'|'.join(' '.join(MONTHS).split())})(?:\s+(\d{{1,2}}),?)?\s+(20\d{{2}})\b"
)


def technology(term, raw, text):
    if term == "embedded c":
        return bool(re.search(r"\b(?:embedded c|c embarque)\b", text))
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
        if term == "c":
            raw = re.sub(r"\b(?:embedded C|C embarqu[ée])\b", "", raw, flags=re.I)
        return bool(re.search(rf"(?<![\w.'’]){name}(?![\w+#'’])", raw)) and (
            bool(re.search(r"\b(langage|language|programming|programmation|coding|code)\b", text))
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


def requirement_category(section, text):
    if section in {"background", "purpose", "duties", "education", "language"} or BACKGROUND.search(text):
        return "Optional"
    if re.search(r"\b(?:beneficierez d.une formation|training provided|we will train|learn on the job|"
                 r"strong interest|fort interet|interest in|interet pour)\b", text):
        return "Optional"
    if PREFERRED.search(text) or section == "preferred":
        return "Preferred"
    if REQUIRED.search(text) or section in {"required", "expected"}:
        return "Required"
    if section == "profile" and (CANDIDATE.search(text) or re.search(
        r"\b(?:good knowledge|good.{1,48}skills|(?:programming|coding) skills|understanding|bonnes? capacites?|bonne maitrise)\b", text
    )):
        return "Required"
    return "Optional"


def technology_mentions(segments, skills=()):
    catalog = {skill_key(name): name for name in TECH}
    for name in skills:
        catalog.setdefault(skill_key(name), name)
    for section, raw, text in segments:
        if section == "background" or BACKGROUND.search(text):
            continue
        category = requirement_category(section, text)
        hits = {term: name for term, name in catalog.items() if technology(term, raw, text)}
        # A format offered only as an example is work context, not a specific prerequisite.
        if "yaml" in hits and re.search(r"\b(?:par exemple|e\.g\.|for example)\b", text):
            yield "environment", raw, "Optional", {"yaml": hits.pop("yaml")}
        if hits:
            yield section, raw, category, hits


def technologies(description, skills=()):
    found = {}
    strength = {"Required": 3, "Preferred": 2, "Optional": 1}
    for _, raw, category, hits in technology_mentions(excerpts(description), skills):
        for term, name in hits.items():
            if term not in found or strength[category] > strength[found[term][1]]:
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
        excerpt = ""
        scope = work_scope(record)
        work = record.fields.get("responsibilities", "")
        if score:
            for key in ("responsibilities", "features", "details", "technologies"):
                text = record.fields.get(key, "")
                if not text:
                    continue
                topics = [topic for topic in role_topics if re.search(TOPICS[topic], fold(text))]
                skills = [term for term in terms if technology(term, text, fold(text))]
                if topics or skills:
                    excerpt = text[:320]
                    if key != "responsibilities":
                        scope = "technology_context" if key == "technologies" else "team_context"
                    break
            if not excerpt:
                excerpt = (work or contribution or stack)[:320]
            related = [topic for topic in role_topics if re.search(TOPICS[topic], fold(excerpt))]
            related += [terms[term][0] for term in terms if technology(term, excerpt, fold(excerpt))]
            ranked[record.section].append((score, {
                "name": record.value, "section": record.section, "scope": scope, "excerpt": excerpt,
                "topics": list(dict.fromkeys(related))[:4], "fact_id": getattr(record, "id", None),
            }))
    return {section: [item for _, item in sorted(values, key=lambda row: -row[0])]
            for section, values in ranked.items()}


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
    duties = []
    starts = []
    start_to_confirm = None

    def add(label, raw):
        if label not in supporting:
            important.append(label)
            supporting[label] = raw

    def assess(section, label, raw, status):
        key = f"{section} · {label}"
        if key in supporting:
            return
        add(key, raw)
        if status is None or isinstance(status, bool):
            status = "unknown" if status is None else "supported" if status else "conflict"
        conditions[key] = status
        if status in {"unknown", "potential"}:
            unresolved.append(key)
            unknown.append(f"Verify {section.lower()} · {label}")
        elif status == "supported":
            evidence.append(key)
        elif status == "conflict":
            concerns.append(f"{section} differs from verified profile · {label}")
            conflicts.append(key)

    groups = {}
    technical_groups = []
    # Broad LLM knowledge is a competency. No specific model stack is implied.
    broad_terms = {"llm"}
    for term, (label, category, raw) in terms.items():
        add(f"{category} · {label}", raw)
        if category == "Optional" or term in broad_terms:
            continue
        # In a simulator list RTL describes the design level, while the named tools are the options.
        if term == "rtl" and re.search(r"\b(?:simulat\w*|outils? de simulation)\b", fold(raw)):
            continue
        has_or = re.search(r"\b(?:ou|or)\b|and/or|et/ou", raw, re.I)
        examples = re.search(r"\b(?:such as|tels? que|par exemple|e\.g\.)\b", raw, re.I)
        parenthetical = re.search(r"\([^()]*,[^()]*\)", raw)
        clause = next((part for part in re.split(r"(?<!/)\b(?:plus|as well as|ainsi que|and(?!/)|et(?!/))\b",
                      raw, flags=re.I) if technology(term, part, fold(part))), raw)
        same_choice = bool(has_or and re.search(r"\b(?:ou|or)\b", clause, re.I)
                           or examples or parenthetical and technology(term, parenthetical[0], fold(parenthetical[0])))
        group = (category, (raw, clause) if same_choice else term)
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
        relationship = next(((term, skills[foundation]) for term, _ in members
                             for foundation in ({"embedded linux": ("linux",), "embedded c": ("c", "c++")}.get(term, ()))
                             if foundation in skills), None)
        if hits:
            matches.extend(hits)
            technical_points += weight
            state = "verified"
        else:
            state = "transferable" if relationship else "unverified"
            if relationship:
                target = "Embedded Linux" if relationship[0] == "embedded linux" else "Embedded C"
                transferable.append(f"{relationship[1]} → {target}: verified foundations are relevant; embedded experience needs confirmation.")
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
    if not technical_groups:
        unknown.append("Technical requirements unspecified or unrecognized")

    for topic in domains(job.title):
        targets[topic] = job.title
    role_topics = {topic: True for topic, pattern in TOPICS.items() if re.search(pattern, fold(job.title))}
    segments = list(excerpts(job.description))
    competency_targets = {}
    qualification_competencies = {"AI application development", "Agentic systems", "Programming foundations",
                                  "Software architecture", "Software lifecycle and quality", "Software testing",
                                  "Workflow automation", "Hardware verification"}
    education_segments = {"profile", "required", "education"}
    structured_education = any(section in education_segments and academic_types(text) for section, _, text in segments)
    education_fields = any(FIELD.search(text) for section, _, text in segments if section in {"education", "profile"})
    for section, raw, text in segments:
        explicit_language = any(re.match(rf"(?:{pattern})\s*:", text) for pattern in LANGUAGES.values())
        if (section == "background" and not explicit_language) or BACKGROUND.search(text):
            continue
        if section == "duties" and (ACTION.match(raw) or raw.endswith(".")) and len(duties) < 14:
            duties.append(raw[:420])
        if section in {"purpose", "duties", "profile", "required", "expected", "preferred"}:
            category = requirement_category(section, text)
            for topic in domains(raw):
                if section in {"purpose", "duties"} or category == "Required":
                    targets.setdefault(topic, raw[:420])
                if topic in qualification_competencies and category in {"Required", "Preferred"}:
                    if topic not in competency_targets or category == "Required":
                        competency_targets[topic] = (category, raw[:420])
        if section in {"profile", "duties", "preferred", "purpose"}:
            for topic, pattern in TOPICS.items():
                if re.search(pattern, text):
                    role_topics.setdefault(topic, False)
                    add("Role interest · " + topic, raw)
        education = academic_types(text)
        if education and (section in education_segments | {"preferred"} or (
            not structured_education and section in {"", "purpose"} and re.search(r"etudiant|student|enrolled", text)
        )):
            if section == "preferred" or PREFERRED.search(text):
                add("Preferred education · " + " / ".join(education), raw)
            else:
                assess("Education", " / ".join(education), raw, academic_fit(education, text, records, education_fields))
        for language, pattern in LANGUAGES.items():
            if not re.search(rf"\b(?:{pattern})\b", text):
                continue
            language_line = section == "language" or bool(re.match(rf"(?:{pattern})\s*:", text))
            assessment = bool(re.search(r"niveau d.anglais|english (?:assessment|level|proficiency)", text))
            level = language_level_in_line(language, raw)
            if language_line or (section in {"profile", "required"} and level):
                if section == "preferred" or PREFERRED.search(text):
                    add(f"Preferred language · {language}", raw)
                else:
                    assess("Language", language, raw, language_fit(language, level, records))
            elif assessment and language == "English" and "Language · English" not in conditions:
                assess("Language", "English assessment", raw, None)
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
            if window := start_window(text[start.end():start.end() + 80]):
                if window not in [entry[0] for entry in starts]:
                    starts.append((window, raw))
            elif re.search(r"\b(?:start(?:ing)? date|date de (?:debut|demarrage)|asap|des que possible)\b", text):
                start_to_confirm = raw
        if re.search(r"\b(apply by|deadline|submit|send your|joindre|envoyer|date limite|postuler)\b", text):
            add("Application · " + raw, raw)

    if starts:
        # Prefer a stated range or finer precision over the same date mentioned in headline metadata.
        narrow = [(window, raw) for window, raw in starts if not any(
            window != other and all(date[0] == window[0][0] for date in other)
            and not window[0][1] and window[0] == window[1] for other, _ in starts
        )]
        if len(narrow) == 1:
            (earliest, latest), raw = narrow[0]
            label = date_label(earliest) + (" to " + date_label(latest) if earliest != latest else "")
            candidate = next((value for r in records if r.section == "availability"
                              and not re.search(r"\b(?:if|si|confirm\w*)\b", fact_text(r))
                              and (value := timing(fact_text(r)))), None)
            precision = sum(bool(part) for part in latest)
            comparable = min(precision, sum(bool(part) for part in candidate)) if candidate else 0
            if comparable and candidate[:comparable] != latest[:comparable]:
                satisfied = candidate[:comparable] < latest[:comparable]
            else:
                satisfied = True if comparable == precision else None
            assess("Start", label, raw, satisfied)
        else:
            assess("Start", "Multiple dates stated", " / ".join(raw for _, raw in narrow), "unknown")
    elif start_to_confirm:
        assess("Start", "Exact date needs confirmation", start_to_confirm, "unknown")
    if "Language · English" in conditions and "Language · English assessment" in conditions:
        key = "Language · English assessment"
        del conditions[key]
        del supporting[key]
        important.remove(key)
        unresolved.remove(key)
        unknown.remove("Verify language · English assessment")
    for group in ("Education", "Experience", "Language", "Duration", "Start"):
        if not any(label.startswith(group + " ·") for label in important):
            unknown.append(group + " requirement not stated or not extracted")
    destinations = destination_list(r.value for r in records if r.section == "destination")
    remote = bool(re.search(r"\b(fully remote|full remote|100% remote|100% teletravail|entierement a distance|fully distributed)\b", fold(job.description + " " + job.title)))
    geography = "Search scope comparison unavailable"
    if destinations and (job.location or remote):
        geography = ("Within preferred search scope" if any(location_matches(place, job.location, remote) for place in destinations)
                     else "Outside preferred search scope")
    if job.location or remote:
        add("Location · " + (job.location or "Remote"), job.location or job.title)
        unknown.append("On-site attendance or relocation requires confirmation" if not remote else "Confirm any remote-work location restrictions")
    ranked = rank_evidence(records, terms, role_topics)
    projects, experience = ([item["name"] for item in ranked[section]] for section in ("project", "experience"))
    if required_gaps:
        concerns.append("Review mandatory technical evidence for " + ", ".join(required_gaps))
    work_mode = ("Remote" if remote or fold(job.location) == "remote" else
                 "Hybrid mentioned" if re.search(r"\b(?:hybrid|hybride)\b", fold(job.description)) else
                 "On-site mentioned" if re.search(r"\b(?:on.site|presentiel|based in .* office|bureaux d.)\b", fold(job.description)) else "Unspecified")
    if "Programming foundations" in targets:
        targets.pop("Software development", None)
    scope = role_evidence(dict(sorted(targets.items())), records, skill_key)
    competency_fit = role_evidence({topic: raw for topic, (_, raw) in competency_targets.items()}, records, skill_key)
    for item in competency_fit:
        item["category"] = competency_targets[item["topic"]][0]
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

    overall = (round(.6 * technical_score + .4 * role_score)
               if relevance > 0 and technical_score is not None and role_score is not None else
               technical_score if relevance > 0 and technical_score is not None else None)
    if overall == 100 and (unresolved or not any(status == "supported" for status in conditions.values())):
        overall = None
    competency_gaps = [item["topic"] for item in competency_fit if item["category"] == "Required"
                       and item["scope"] not in {"individual", "verified_skill"}]
    assessed = len(conditions) + len(technical_groups) + len(competency_fit)
    known = (sum(status in {"supported", "conflict"} for status in conditions.values())
             + sum(group["status"] == "verified" for group in technical_groups)
             + sum(item["scope"] in {"individual", "verified_skill"} for item in competency_fit))
    if conflicts:
        priority, recommendation = "Confirmed incompatibility", "Deprioritize until the verified eligibility conflict is resolved."
    elif relevance <= 0:
        priority, recommendation = "Low relevance", "Review software relevance and responsibilities before using a match score."
    elif not duties and not technical_groups and not competency_fit:
        priority, recommendation = "Insufficient information", "Verify responsibilities and candidate expectations before prioritizing."
    elif required_gaps or competency_gaps:
        priority, recommendation = "Stretch opportunity", "Confirm the mandatory gaps with the employer and prepare examples of your related experience."
    elif overall is not None and overall >= 75 and not unresolved and not required_gaps:
        priority, recommendation = "Strong opportunity", "Prioritize the application and prepare examples for the core requirements."
    elif matches or any(item["scope"] != "unverified" for item in competency_fit) or role_points:
        priority, recommendation = "Promising opportunity", "Review the duties that fit your verified experience and confirm remaining eligibility."
    else:
        priority, recommendation = "Insufficient information", "Check the full posting and which requirements apply before prioritizing."
    for row in scope:
        if row["scope"] == "transferable":
            transferable.append(f"{row['candidate']} → {row['topic']}: {row['note']}")
    examples = [*ranked["project"][:3], *ranked["experience"][:2]]
    scope_words = {"individual":"verified responsibilities", "ai_assisted":"verified AI-assisted work",
                   "learning":"verified practice", "team_context":"project context", "technology_context":"verified stack"}
    adjustments, talking_points = [], []
    for item in examples[:4]:
        topic = ", ".join(item["topics"][:2])
        relationship = f" for {topic}" if topic else ""
        context = scope_words[item["scope"]]
        if item["scope"] in {"team_context", "technology_context"}:
            adjustments.append(f"{item['name']}{relationship}. Describe the {context} and identify your own contribution where verified.")
        else:
            adjustments.append(f"{item['name']}{relationship}. Emphasize the {context}: {item['excerpt']}")
        talking_points.append(f"Discuss {item['name']}{relationship} using the {context}: {item['excerpt']}")
    if matches:
        adjustments.append("Lead with verified matches: " + ", ".join(matches[:5]) + ".")
    learning = [f"Practice {group['label']} using the posting’s example of {group['excerpt'][:170]}"
                for group in technical_groups if group["status"] != "verified"]
    if not learning and relevance > 0:
        learning = [f"Prepare an example for {row['topic'].lower()} that addresses this expectation: {row['job_excerpt'][:160]}"
                    for row in scope if row["scope"] in {"unverified", "transferable", "team_context"}][:3]
    work_tools = {}
    for section, _, _, hits in technology_mentions(segments):
        if section in {"purpose", "duties", "environment"}:
            work_tools.update(hits)
    return dict(
        version=VERSION, score=overall,
        assessment_scope=("combined" if role_score is not None and technical_score is not None else
                          "role evidence only" if role_score is not None else
                          "technical evidence only" if technical_score is not None else "unscored"),
        role_score=role_score, role_evidence=scope, technical_groups=technical_groups,
        work_technologies=list(work_tools.values()), competency_fit=competency_fit, candidate_examples=examples,
        transferable=list(dict.fromkeys(transferable)), conditions=conditions, recommendation=recommendation,
        priority_label=priority, coverage_counts={"compared": known, "extracted": assessed},
        learning_points=learning[:8],
        summary=posting_summary(segments, duties),
        responsibilities=duties,
        required_skills=[group["label"] for group in technical_groups if group["category"] == "Required"],
        preferred_skills=[group["label"] for group in technical_groups if group["category"] == "Preferred"],
        required_gaps=required_gaps, required_competency_gaps=competency_gaps,
        preferred_gaps=preferred_gaps,
        incompatibilities=conflicts,
        workplace=work_mode, geography=geography,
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
        eligibility=("Verified eligibility conflict" if conflicts else
                     "Review mandatory requirements and eligibility" if required_gaps or unresolved else
                     "Stated eligibility evidence supported" if conditions else "Eligibility needs confirmation"),
        apply=[*matches, *projects[:2], *experience[:2]], skip=concerns,
        adjustments=adjustments,
    )
