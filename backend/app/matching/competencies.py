"""Small bilingual taxonomy with directional, scope-limited transfers."""
import re

from app.discovery.rules import fold

DOMAINS = {
    "AI application development": r"\b(?:ai[- ](?:powered|assisted)|generative ai|intelligence artificielle|ia|genai|llms?|large language models?|ai agents?|agents? intelligents?|gemini(?:[- ](?:api|assisted|powered))?|google gemini|openai)\b",
    "Workflow automation": r"\b(?:automat\w*|workflows?|pipelines?|ci/cd|power automate)\b",
    "Systems programming": r"(?<!\w)c\+\+\d*|\b(?:embedded|embarque\w*|systems? programming|programmation systeme|irc|ipc|socket server)\b",
    "Hardware verification": r"\b(?:fpga|vhdl|rtl|questasim|system.on.chip|soc architecture|hardware verification|verification materielle)\b",
    "Linux environments": r"\b(?:linux|gnu/linux)\b",
    "Software development": r"\b(?:programming|programmation|software (?:engineering|development)|genie logiciel|developpement (?:logiciel|informatique)|architecture logicielle)\b",
    "Web and API development": r"\b(?:web|rest|apis?|frontend|backend|full.stack|react|nestjs|typeScript|javascript)\b",
    "Relational databases": r"\b(?:databases?|bases? de donnees|sql|postgresql|migrations?)\b",
    "Containers and deployment": r"\b(?:container\w*|conteneur\w*|docker|nginx|deploiement|deployment)\b",
    "Software testing": r"\b(?:unit tests?|integration tests?|tests? unitaires?|googleTest|gmock|software testing)\b",
}

PROGRAMMING = {"c", "c++", "c#", "javascript", "typescript", "python", "java", "php", "ruby", "go", "rust", "kotlin"}
TRANSFERS = {
    "Workflow automation": {"Web and API development": "API integration is a starting point for workflow automation; automation itself is unverified."},
    "AI application development": {"Web and API development": "API integration can transfer to model-backed applications; this does not establish AI experience."},
    "Hardware verification": {"Systems programming": "Systems programming transfers to validation work. FPGA, RTL and simulator experience still require evidence."},
    "Systems programming": {"Linux environments": "Linux use transfers to a systems environment; it does not establish embedded development."},
    "Software development": {"Web and API development": "Application development supports general software engineering foundations.",
                             "Systems programming": "Systems project work supports general programming foundations."},
}

LEVELS = {"individual": 3, "verified_skill": 2, "team_context": 1, "transferable": 1}


def domains(value):
    return {name for name, pattern in DOMAINS.items() if re.search(pattern, fold(value), re.I)}


def role_evidence(targets, records, key_for_skill):
    """Prefer personally scoped evidence. A team feature is context only."""
    candidate = {}
    seen_skills = set()
    for row in records:
        if row.section in {"skill", "programming", "framework"}:
            skill = key_for_skill(row.value)
            if skill in seen_skills:
                continue
            seen_skills.add(skill)
            skills = domains(skill) | domains(row.value)
            if skill in PROGRAMMING:
                skills.add("Software development")
            for topic in skills:
                candidate.setdefault(topic, []).append((row, "verified_skill", row.value))
        if row.section not in {"project", "experience"}:
            continue
        work = row.fields.get("responsibilities", "")
        context = " ".join(row.fields.get(field, "") for field in ("features", "technologies", "details"))
        # Ambiguous ownership limits the claim even when the technology appears in a verified project.
        scoped = work and not re.search(r"\b(?:not (?:been )?confirmed|remains to be confirmed|ownership unknown)\b", fold(work))
        personal_topics = domains(work) if scoped else set()
        if scoped and row.section == "experience":
            personal_topics |= domains(row.value)
        for topic in personal_topics:
            candidate.setdefault(topic, []).append((row, "individual", work))
        for topic in domains(context + " " + work):
            candidate.setdefault(topic, []).append((row, "team_context", context.strip() or work))

    results = []
    for topic, job_excerpt in targets.items():
        possible = [(row, scope, evidence, "") for row, scope, evidence in candidate.get(topic, [])]
        for related, note in TRANSFERS.get(topic, {}).items():
            possible.extend((row, "transferable", evidence, note)
                            for row, _, evidence in candidate.get(related, []))
        if not possible:
            results.append(dict(topic=topic, scope="unverified", job_excerpt=job_excerpt, points=0))
            continue
        row, scope, evidence, note = max(possible, key=lambda value: (LEVELS[value[1]], value[0].section in {"project", "experience"}))
        if topic == "AI application development" and scope == "team_context":
            note = "Verified project context supports applied AI relevance. Individual ownership and model training are unverified."
        result = dict(topic=topic, scope=scope, candidate=row.value, section=row.section, fact_id=getattr(row, "id", None),
                      candidate_excerpt=evidence[:320], job_excerpt=job_excerpt, points=LEVELS[scope], note=note)
        results.append(result)
    return results
