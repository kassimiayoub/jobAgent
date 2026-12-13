"""Compare stated qualifications with like-for-like verified evidence."""

import re

from app.discovery.rules import fold

EDUCATION = {
    "engineering school": r"ecole[s]? d.ingenieur[s]?|engineering school|engineering degree|engineering student|engineering or master[’']s student|cycle ingenieur|diplome d.ingenieur",
    "business school": r"ecole[s]? de commerce|, de commerce|business school",
    "university": r"universit\w*|college|faculte|faculty",
    "career change": r"reconversion professionnell\w*|career chang\w*",
    "master": r"\bmaster(?:[’']s)?\b",
    "bachelor": r"\bbachelor\b|\blicence\b",
    "Bac+5": r"\bbac\s*\+\s*5\b",
    "Bac+3": r"\bbac\s*\+\s*3\b",
}
FIELD = re.compile(r"\b(?:informatique|computing|computer science|computer engineering|software (?:engineering|development)|"
                   r"developpement logiciel|genie logiciel|embedded systems|systemes embarques|electronics|"
                   r"genie electrique|electrical engineering|intelligence artificielle|artificial intelligence|"
                   r"database administration|administration de bases de donnees)\b")
FINAL = re.compile(r"\b(?:final[- ]year|derniere annee)\b")
ENROLLED = re.compile(r"\b(?:current\w* (?:student|studying|pursuing|enrolled)|student|enrolled|"
                      r"etudiant\w*|en cours|poursui\w*|final[- ]year)\b")
NOT_ENROLLED = re.compile(r"\b(?:not (?:currently )?enrolled|no longer enrolled|non inscrit\w*|plus inscrit\w*)\b")
LANGUAGES = {"English": r"english|anglais", "French": r"french|francais", "Arabic": r"arabic|arabe"}
LEVELS = {
    "native or bilingual": r"native|natif\w*|bilingual|bilingue|langue maternelle|mother tongue",
    "fluent": r"fluen\w*|courant\w*",
    "professional": r"professional|professionnel\w*",
    "conversational": r"conversational|conversationnel\w*|comfortable express\w*|aisance suffisante",
}
CEFR = ("A1", "A2", "B1", "B2", "C1", "C2")


def academic_types(text):
    hits = [name for name, pattern in EDUCATION.items() if re.search(pattern, text)]
    if re.search(r"\bpursuing a degree\b|\bcursus universitaire\b", text) and "university" not in hits:
        hits.append("university")
    return hits


def academic_fit(kinds, requirement, records, relevant_fields=False):
    final_year = bool(FINAL.search(requirement))
    currently_studying = final_year or bool(ENROLLED.search(requirement) or "pursuing" in requirement)
    field_required = relevant_fields or bool(FIELD.search(requirement))
    related = False
    for record in records:
        if record.section != "education":
            continue
        text = fold(" ".join([record.value, record.fields.get("details", "")]))
        institution = fold(record.fields.get("institution", ""))
        enrolled = bool(ENROLLED.search(text)) and not NOT_ENROLLED.search(text)
        domain_match = not field_required or bool(FIELD.search(text))
        current_match = not currently_studying or enrolled
        level_match = not final_year or bool(FINAL.search(text))
        # A university name or completed degree does not establish current enrollment.
        tracks = academic_types(text + " " + institution)
        related |= bool(FIELD.search(text) or set(tracks).intersection(kinds))
        if domain_match and current_match and level_match and set(tracks).intersection(kinds):
            return "supported"
    if currently_studying and any(
        record.section == "education" and NOT_ENROLLED.search(fold(record.value)) for record in records
    ):
        return "conflict"
    return "potential" if related else "unknown"


def language_level(text):
    text = fold(text)
    if level := re.search(r"\b([abc][12])\b", text):
        return level[1].upper()
    # Remove rejected higher bars before reading the actual threshold.
    text = re.sub(r"(?:le niveau )?(?:bilingue|bilingual)(?: level)? (?:n.est pas exige|is not required)", "", text)
    for name, pattern in LEVELS.items():
        if re.search(rf"\b(?:{pattern})\b", text):
            return name
    return None


def language_fit(language, required_level, records):
    if not required_level:
        return "unknown"
    pattern = LANGUAGES[language]
    levels = [language_level(record.fields.get("level", "") or record.value) for record in records
              if record.section == "language" and re.search(rf"\b(?:{pattern})\b", fold(record.value))]
    outcomes = []
    for level in levels:
        if level in CEFR and required_level in CEFR:
            outcomes.append(CEFR.index(level) >= CEFR.index(required_level))
        elif level in LEVELS and required_level in LEVELS:
            outcomes.append(tuple(LEVELS).index(level) <= tuple(LEVELS).index(required_level))
    # Multiple verified levels can describe distinct speaking/writing abilities.
    if outcomes and all(outcomes):
        return "supported"
    if outcomes and all(not supported for supported in outcomes):
        return "conflict"
    return "unknown"


def language_level_in_line(language, raw):
    text = fold(raw)
    markers = sorted((match.start(), name) for name, pattern in LANGUAGES.items()
                     for match in re.finditer(rf"\b(?:{pattern})\b", text))
    if len({name for _, name in markers}) < 2:
        return language_level(text)
    levels = []
    sections = {}
    for position, (begin, name) in enumerate(markers):
        end = markers[position + 1][0] if position + 1 < len(markers) else len(text)
        level = language_level(text[begin:end])
        sections[name] = level or sections.get(name)
        if level:
            levels.append(level)
    if sections.get(language):
        return sections[language]
    # A shared proficiency can follow a connected list of language names.
    shared = re.search(r"(?:english|anglais|french|francais|arabic|arabe)\s+(?:and|et)\s+", text)
    if shared and len(set(levels)) <= 1:
        return language_level(text)
    return None
