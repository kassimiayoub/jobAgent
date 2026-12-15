import html
import re
from email.utils import parseaddr
from app.discovery.rules import fold, word
from app.calendar.invitations import evidence

RULES = {
    "rejection": r"regret to|unfortunately|not selected|other candidates|candidature non retenue|ne pas donner suite",
    "offer": r"offer letter|pleased to offer|internship offer|proposition de stage|offre de contrat",
    "technical_test": r"technical (?:test|assessment)|coding (?:test|challenge)|test technique|exercice technique",
    "interview": r"interview|entretien",
    "documents": r"send (?:us |your )?(?:cv|resume|transcript|documents)|provide .*documents|faire parvenir|envoyer .*cv|documents? requis",
    "confirmation": r"application (?:received|confirmation)|received your application|candidature .*recue|reception de votre candidature",
    "response": r"your application|votre candidature|recruiter|recruteur",
}
BROADCAST = {"job_alert", "alert_confirmation", "newsletter", "promotion"}
CATEGORIES = [*RULES, "job_alert", "alert_confirmation", "newsletter", "promotion", "uncertain", "unrelated"]
ALERT = re.compile(
    r"\b(job alerts?|new jobs?|jobs matching|recommended jobs|"
    r"alertes? (?:d['’]emploi|emplois?|pour)|nouvelles? offres?(?: d['’]emploi)?)\b"
)
PROVIDER_DOMAINS = {"linkedin.com", "indeed.com", "indeedemail.com", "indeedmail.com", "jooble.org", "jooble.com"}
ALERT_SETUP = re.compile(
    r"\b(?:a ete creee?|cree avec succes|est active|a ete activee?|alert (?:has been )?(?:created|activated)|"
    r"(?:created|activated) (?:a |your )?job alert|confirm (?:your )?job alert|"
    r"confirmez votre alerte|alerte .{0,50}(?:creee|activee)|"
    r"subscribed to (?:a |your )?job alert)\b"
)
NEWS = re.compile(r"\b(newsletter|career advice|interview tips|interview questions|conseils? (?:carriere|pour|d.entretien)|preparer (?:un|votre) entretien|mail de remerciement|thank.you email (?:after|following))\b")
INTERVIEW_ACTION = re.compile(
    r"\b(?:we (?:would like to |are pleased to )?invite you|invite you (?:to|for|on)|"
    r"(?:nous )?vous invitons|vous etes convoque\w*|convenir d.un entretien|"
    r"(?:schedule|confirm|planifier|confirmer) (?:an? |your |un |votre |the |l[’'])?(?:interview|entretien)|"
    r"(?:interview|entretien) (?:pour votre candidature|for your application))\b"
)
PERSONAL = re.compile(r"\b(?:your application|votre candidature|reply to this email|"
                      r"repondre a ce (?:mail|message)|your interview|votre entretien)\b")
SCHEDULING = re.compile(r"\b(?:availability|available|disponib\w*|scheduled|prevu\w*|"
                        r"teams|meet|zoom|utc|time zone|fuseau horaire)\b")
TEST_ACTION = re.compile(r"\b(?:complete|submit|deadline|due (?:on|by)|assessment invitation|"
                         r"realiser|effectuer|remettre|soumettre|date limite|avant le|consignes)\b")
PROMOTION = re.compile(r"\b(?:download (?:the |our )?app|telechargez (?:notre |l[’']|la )?application|"
                      r"(?:mobile app|application mobile)|premium|limited.time offer|offre promotionnelle)\b")
NEW_LISTINGS = re.compile(r"\b(?:new jobs?|jobs matching|recommended jobs|nouvelles? offres?|"
                         r"offres? recentes?|view jobs|voir les offres|apply now|postulez)\b")


def provider_domain(sender):
    domain = parseaddr(sender)[1].rpartition("@")[2].casefold()
    return next((host for host in sorted(PROVIDER_DOMAINS) if domain == host or domain.endswith("." + host)), None)


def has_interview_intent(subject, excerpt):
    text = fold(subject + " " + excerpt)
    if not re.search(r"\b(?:interview|entretien)\b", text):
        return False
    if INTERVIEW_ACTION.search(text):
        return True
    explicit = re.search(r"\b(?:interview invitation|invitation [aà] (?:un |l[’'])?entretien)\b", fold(subject))
    when = evidence(text)
    return bool((explicit or SCHEDULING.search(text)) and (when["dates"] or when["times"])
                and not NEWS.search(fold(subject)))


def broadcast_category(sender, subject, excerpt, headers):
    provider = provider_domain(sender)
    headline, snippet = fold(subject), fold(excerpt)
    # A concrete scheduling request can appear alongside generic boilerplate.
    if has_interview_intent(subject, excerpt) or (
            PERSONAL.search(snippet) and re.search(RULES["technical_test"], snippet) and TEST_ACTION.search(snippet)):
        return None
    if provider and (ALERT.search(headline) or "alerte" in headline) and (
            ALERT_SETUP.search(headline) or ALERT_SETUP.search(snippet[:240])):
        return "alert_confirmation"
    if provider and (NEW_LISTINGS.search(headline) or ALERT.search(headline) and NEW_LISTINGS.search(snippet)):
        return "job_alert"
    recruiting = re.search(r"\b(?:career|carriere|interview|entretien|job|emploi|recrutement)\b", headline)
    if ((provider or recruiting) and NEWS.search(headline)) or ((provider or headers.get("list-unsubscribe")) and NEWS.search(snippet)):
        return "newsletter"
    if (provider or headers.get("list-unsubscribe")) and PROMOTION.search(headline + " " + snippet):
        return "promotion"
    return None


def reply_draft(category, text, language=None):
    french = language == "fr" or (language is None and bool(re.search(
        r"\b(?:candidature|entretien|bonjour|merci|cordialement|stage)\b", fold(text))))
    if category == "interview":
        schedule = evidence(text)
        if not schedule["timezones"]:
            return ("Bonjour,\n\nMerci pour votre invitation. Pourriez-vous préciser le fuseau horaire de l’entretien ?\n\nCordialement,"
                    if french else "Hello,\n\nThank you for the invitation. Could you confirm the time zone for the interview?\n\nKind regards,")
    if category == "technical_test":
        return ("Bonjour,\n\nMerci de m’avoir transmis les consignes du test technique. Je vais en prendre connaissance.\n\nCordialement,"
                if french else "Hello,\n\nThank you for sending the technical assessment instructions. I will review them.\n\nKind regards,")
    return ("Bonjour,\n\nJe vous remercie pour votre message.\n\nCordialement,"
            if french else "Hello,\n\nThank you for your message.\n\nKind regards,")

def inspect_message(raw, applications):
    headers = {
        h["name"].lower(): h["value"] for h in raw.get("payload", {}).get("headers", [])
    }
    sender = headers.get("from", "")[:300]
    subject = headers.get("subject", "")[:500]
    excerpt = html.unescape(raw.get("snippet", ""))[:1200]
    text = fold(subject + " " + excerpt)
    broadcast = broadcast_category(sender, subject, excerpt, headers)
    matches = [
        category for category, pattern in RULES.items() if re.search(pattern, text)
        and (category != "interview" or has_interview_intent(subject, excerpt))
        and (category != "technical_test" or TEST_ACTION.search(text) or PERSONAL.search(text))
    ] if not broadcast else []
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
        not broadcast
        and not [c for c in matches if c not in ("rejection", "documents")]
        and not re.search(
            r"internship|candidature|recruitment|stage pfe|recrutement|applicant|application|candidates|hiring|resume|curriculum vitae", text
        )
        and not (precise or (matches and candidates))
    ):
        return None
    specific = [c for c in matches if c != "response"]
    if len(specific) > 1 and "confirmation" in specific:
        specific.remove("confirmation")  # Receipt wording can accompany the next concrete step.
    category = broadcast or (
        specific[0]
        if len(specific) == 1
        else "uncertain"
        if len(specific) > 1 or not matches
        else matches[0]
    )
    unique = candidates[0] if not broadcast and len(candidates) == 1 else None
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
    schedule = evidence(subject + " " + excerpt) if category in {"interview", "technical_test"} else {}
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
            schedule=schedule,
            list_mail=bool(headers.get("list-unsubscribe")),
        ),
    )
