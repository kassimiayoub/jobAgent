"""Advisory evidence coverage. Unstated criteria do not contribute to the denominator."""

import re
from app.discovery.rules import fold, word

TECH = "Python Django FastAPI Flask Java JavaScript TypeScript React Vue Angular SQL PostgreSQL MySQL Docker Kubernetes Linux Git GitLab Jenkins Terraform AWS Azure Go Rust PHP Laravel Spring Kotlin C++ C#".split()
PREFERRED = r"preferred|nice.to.have|a plus|souhait|apprecie|atout|idealement"
REQUIRED = r"required|must|required skills|requirements|exige|obligatoire|requis|indispensable|competences requises"
CRITERIA = {
    "education": r"\b(?:master|bachelor|licence|bac\s*\+\s*[235]|ingenieur|degree)\b",
    "experience": r"\b\d+\+?\s*(?:years?|ans?)\s+(?:of |d.)?experience",
    "language": r"\b(?:english|anglais|french|francais|arabic|arabe)\b",
    "duration": r"\b\d+\s*(?:months?|mois)\b",
    "availability": r"(?:start(?:ing)?|debut|disponib\w*)\s*[: -]*\d{4}-\d{2}-\d{2}",
}
ALIASES = {
    "anglais": "english",
    "francais": "french",
    "arabe": "arabic",
    "maroc": "morocco",
    "mois": "months",
    "month": "months",
}


def comparable(value):
    return re.sub(r"\b\w+\b", lambda m: ALIASES.get(m[0], m[0]), fold(value))


def evaluate(job, records):
    text = fold(job.title + " " + job.description)
    lines = [fold(s) for s in re.split(r"[\n;.!?]+", job.description)]
    # Preserve section headings above bullet lists and reset at the next heading.
    heading = ""
    contexts_by_line = []
    for line in lines:
        if line.endswith(":"):
            heading = line
        else:
            contexts_by_line.append((heading + " " + line, line))
    skills = {
        fold(r.value): r.value
        for r in records
        if r.section in {"programming", "framework", "skill"}
    }
    catalog = {fold(s): s for s in TECH} | skills
    matches, gaps, important, evidence, concerns, unknown = [], [], [], [], [], []
    projects, experience = [], []
    points = possible = 0
    mentioned = []
    for term, label in catalog.items():
        if not word(term, text):
            continue
        mentioned.append(term)
        contexts = [context for context, line in contexts_by_line if word(term, line)]
        required = any(re.search(REQUIRED, line) for line in contexts)
        preferred = any(re.search(PREFERRED, line) for line in contexts)
        category, weight = (
            ("Required", 4)
            if required
            else ("Preferred", 2)
            if preferred
            else ("Mentioned", 1)
        )
        important.append(f"{category} · {label}")
        possible += weight
        if term in skills:
            matches.append(label)
            points += weight
        elif required or preferred:
            gaps.append(label)
    if not mentioned:
        unknown.append("Technical requirements unspecified or unrecognized")
    for section, pattern in CRITERIA.items():
        requirements = sorted(set(re.findall(pattern, text)))
        facts = [r for r in records if r.section == section]
        if not requirements:
            unknown.append(
                section.capitalize() + " requirement unspecified or unrecognized"
            )
        for requirement in requirements:
            important.append(f"{section.capitalize()} · {requirement}")
            possible += 1
            needle = comparable(requirement)
            if section == "availability":
                needle = needle[-10:]
            fact = next(
                (
                    r
                    for r in facts
                    if word(needle, comparable(" ".join([r.value, *r.fields.values()])))
                ),
                None,
            )
            if fact:
                points += 1
                evidence.append(f"{section.capitalize()} · {fact.value}")
            else:
                concerns.append(f"Verify {section} requirement · {requirement}")
    destinations = [r.value for r in records if r.section == "destination"]
    if destinations and job.location:
        possible += 1
        if any(word(comparable(loc), comparable(job.location)) for loc in destinations):
            points += 1
            evidence.append("Preferred location · " + job.location)
        else:
            concerns.append("Confirm location preference · " + job.location)
    else:
        unknown.append("Location comparison unavailable")
    for r in records:
        if r.section in {"project", "experience"}:
            body = fold(" ".join([r.value, *r.fields.values()]))
            if any(word(t, body) for t in mentioned):
                (projects if r.section == "project" else experience).append(r.value)
    for sentence in re.split(r"[\n.!?]+", job.description):
        if re.search(
            r"\b(apply by|deadline|submit|send your|joindre|envoyer|date limite|postuler)\b",
            fold(sentence),
        ):
            important.append("Application · " + sentence.strip()[:240])
            if sum(item.startswith("Application ·") for item in important) >= 4:
                break
    if gaps:
        concerns.append("No verified skill entry for " + ", ".join(gaps))
    return dict(
        score=round(100 * points / possible) if possible else 0,
        basis=f"{points} of {possible} weighted evidence points",
        matching=matches,
        missing=gaps,
        requirements=important,
        unknown=unknown,
        concerns=concerns,
        evidence=evidence,
        projects=projects,
        experience=experience,
        eligibility="Review flagged requirements"
        if concerns
        else "Eligibility needs confirmation",
        apply=[*matches, *projects[:2], *experience[:2]],
        skip=concerns,
        adjustments=[
            "Highlight " + s for s in [*projects[:2], *experience[:2], *matches[:4]]
        ],
    )
