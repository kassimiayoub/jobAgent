import html
import re
from email.utils import parseaddr
from app.discovery.rules import fold, word

RULES = {
    "rejection": r"regret to|unfortunately|not selected|other candidates|candidature non retenue|ne pas donner suite",
    "offer": r"offer letter|pleased to offer|internship offer|proposition de stage|offre de contrat",
    "technical_test": r"technical (?:test|assessment)|coding (?:test|challenge)|test technique|exercice technique",
    "interview": r"interview|entretien",
    "documents": r"send (?:us |your )?(?:cv|resume|transcript|documents)|provide .*documents|faire parvenir|envoyer .*cv|documents? requis",
    "confirmation": r"application (?:received|confirmation)|received your application|candidature .*recue|reception de votre candidature",
    "response": r"your application|votre candidature|recruiter|recruteur",
}
CATEGORIES = [*RULES, "uncertain", "unrelated"]


def inspect_message(raw, applications):
    headers = {
        h["name"].lower(): h["value"] for h in raw.get("payload", {}).get("headers", [])
    }
    sender = headers.get("from", "")[:300]
    subject = headers.get("subject", "")[:500]
    excerpt = html.unescape(raw.get("snippet", ""))[:1200]
    text = fold(subject + " " + excerpt)
    matches = [
        category for category, pattern in RULES.items() if re.search(pattern, text)
    ]
    domain = parseaddr(sender)[1].partition("@")[2].lower().split(".")
    candidates = []
    for app, job in applications:
        company = fold(job.company)
        role = fold(job.title)
        company_hit = len(company) >= 3 and (
            word(company, text) or company.replace(" ", "") in domain
        )
        if company_hit:
            candidates.append((app.id, job.company, job.title, word(role, text)))
    precise = [c for c in candidates if c[3]]
    candidates = precise or candidates
    if (
        not [c for c in matches if c not in ("rejection", "documents")]
        and not re.search(
            r"internship|candidature|recruitment|stage pfe|recrutement|applicant|application|candidates|hiring|resume|curriculum vitae", text
        )
        and not (precise or (matches and candidates))
    ):
        return None
    specific = [c for c in matches if c != "response"]
    category = (
        specific[0]
        if len(specific) == 1
        else "uncertain"
        if len(specific) > 1 or not matches
        else matches[0]
    )
    unique = candidates[0] if len(candidates) == 1 else None
    months = (r"jan(?:uary|vier)?|feb(?:ruary)?|fevrier|mar(?:ch|s)?|apr(?:il)?|avril|may|mai|"
              r"juin|june?|juillet|july?|aug(?:ust)?|aout|sept(?:ember|embre)?|oct(?:ober|obre)?|"
              r"nov(?:ember|embre)?|dec(?:ember|embre)?")
    dates = re.findall(
        rf"\b(?:\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}[/.-]\d{{1,2}}[/.-]\d{{2,4}}|"
        rf"\d{{1,2}} (?:{months})(?: \d{{4}})?|(?:{months}) \d{{1,2}}(?:,? \d{{4}})?|"
        r"\d{1,2}[:h]\d{2}(?: ?[ap]m)?|\d{1,2} ?[ap]m)\b",
        text,
    )
    docs = re.findall(
        r"\b(?:cv|resume|transcript|portfolio|diplome|releve de notes)\b", text
    )
    message_id = headers.get("message-id", "")
    reference = message_id if re.fullmatch(r"<[^<>\s@]+@[^<>\s@]+>", message_id) and len(message_id) < 255 else ""
    return dict(
        sender=sender,
        subject=subject,
        excerpt=excerpt,
        received=int(raw.get("internalDate", 0)),
        category=category,
        confirmed=False,
        application_id=unique[0] if unique else None,
        facts=dict(
            company=unique[1] if unique else "",
            position=unique[2] if unique else "",
            recruiter=sender,
            reference=reference,
            requested_action=excerpt if specific else "",
            interview_date_time=dates if category == "interview" else [],
            test_deadline=dates if category == "technical_test" else [],
            documents=list(dict.fromkeys(docs)),
        ),
    )
