"""Read structure without changing the posting or interpreting it as instructions."""

import re

from app.discovery.rules import fold

# Long aliases come before short aliases so a subsection cannot leave a heading fragment.
SECTIONS = {
    "purpose": r"pr[ée]sentation du poste|description du stage|project overview|job overview|about the project|internship overview",
    "duties": r"missions principales|job responsibilities|(?:key )?responsibilities|vos missions|missions|domaines d.intervention|what you(?:’|')ll do|what you will do",
    "required": r"comp[ée]tences techniques recherch[ée]es|comp[ée]tences requises|required skills|technical skills|requirements|required|pr[ée]requis",
    "preferred": r"comp[ée]tences compl[ée]mentaires appr[ée]ci[ée]es|additional skills\s*(?:/|and|&)\s*preferences|preferred skills|preferred|nice.to.have|atouts",
    "environment": r"technical environment|environnement technique|technology stack|stack technique",
    "profile": r"vos atouts pour nous rejoindre|profil (?:recherch[ée]|souhait[ée])|your profile|candidate profile|job qualifications|qualifications|what you bring",
    "education": r"education|formation",
    "language": r"languages|langues",
    "expected": r"academic or project.based experience with|une exp[ée]rience acad[ée]mique.{0,140}est attendue|experience",
    "background": r"pr[ée]sentation de l[’'](?:[ée]quipe|entreprise)|description de l[’']entreprise|pourquoi nous rejoindre|[àa] propos de nous|about (?:us|the company)|who we are|our (?:company|partners|benefits)|company (?:overview|background)|additional information|informations compl[ée]mentaires|what you will gain|soft skills(?: expected)?|qualit[ée]s personnelles attendues|technological partners|nos partenaires|comment se d[ée]roule le processus de recrutement",
}
BACKGROUND = re.compile(
    r"\b(partenaire\w* technologique\w*|technology partners?|partner ecosystem|point de vue|our clients include)\b"
)
SECTION = re.compile(
    "|".join(rf"(?P<{kind}>{pattern})" for kind, pattern in SECTIONS.items()), re.I
)
# Known title-cased headings also occur without line breaks on some feeds.
INLINE = re.compile(
    r"(?<![\w’'-])(?:Présentation de l[’']équipe|Pourquoi nous rejoindre|Vos missions|Vos atouts pour nous rejoindre|"
    r"Candidate Profile|Key Responsibilities|Technical Environment|Required Skills|Preferred Skills|"
    r"Soft Skills|About the company(?=\s*:)|What You Will Gain|"
    r"(?:Qualifications|Requirements|Required|Preferred|Technical Skills|Languages|Job Overview)(?=\s*:))(?!\w)"
)
DUAL = re.compile(r"(?im)^\s*[*#\-–—]*\s*(?:version anglaise|english version|version française|french version)\s*[:*#\-–—]*\s*$")
BULLET = re.compile(r"^\s*(?:(?:[-*#•▪◦‣–—]+)\s+|(?:\(?\d{1,2}[.)])\s*)")
FRAGMENT = re.compile(r"^[\d\W]+$|^(?:principales?|and|or|et|ou)\W*$", re.I)
ACTION = re.compile(
    r"^(?:[àa] partir|analy[sz]\w*|build|classer|collaborat\w*|concevoir|contribut?\w*|creat\w*|cr[ée]er|"
    r"design|d[ée]velopper|develop\w*|document(?:er|ing)?|estim\w*|[ée]tudi\w*|examin\w*|execut\w*|"
    r"identif\w*|implement\w*|int[ée]gr\w*|interfac\w*|maintain|manage|model\w*|"
    r"particip\w*|program\w*|r[ée]dig\w*|review|support|tester|test|validate|valider|validating|write)\b", re.I
)
PURPOSE = re.compile(
    r"\b(?:ce stage|this internship|this role|l.objectif (?:du|de ce) (?:stage|projet)|"
    r"vous participerez|you will (?:work|develop|design)|the project aims|le projet vise)\b", re.I
)
SENTENCE = re.compile(r"(?<=[.!?;])\s+(?=[^\W\d])")


def excerpts(description):
    """Yield section, source excerpt and normalized text for a bounded posting."""
    description = description[:40000]
    if secondary := DUAL.search(description):
        primary = description[:secondary.start()]
        if len(primary.split()) > 50 and re.search(r"qualifications|profil recherch|candidate profile", primary, re.I):
            description = primary
    description = INLINE.sub(lambda match: "\n" + match[0], description)
    section = ""
    seen = set()
    for original in description.splitlines():
        stripped = original.strip()
        raw = BULLET.sub("", stripped).strip(" \t•:–—")
        if not raw or FRAGMENT.fullmatch(raw):
            continue
        heading = SECTION.match(raw)
        if heading:
            tail = raw[heading.end():]
            if not tail.strip() or tail.lstrip().startswith(":") or INLINE.fullmatch(heading[0]):
                section = heading.lastgroup
                raw = tail.strip(" \t:–—")
        if not raw:
            continue
        # Numbered and colon-terminated subsection captions belong to their parent.
        if section == "duties" and not ACTION.match(raw):
            if (stripped.endswith(":") and len(raw.split()) <= 10
                    or BULLET.match(stripped) and stripped[:1].isdigit() and not raw.endswith(".") and len(raw.split()) <= 10):
                continue
        for sentence in SENTENCE.split(raw):
            text = fold(sentence)
            if not text or FRAGMENT.fullmatch(text) or (section, text) in seen:
                continue
            seen.add((section, text))
            # A provider can omit the transition from company text to an intro.
            if section in {"", "background"} and PURPOSE.search(sentence):
                yield "purpose", sentence, text
            else:
                yield section, sentence, text


def posting_summary(segments, duties):
    purpose = []
    for section, raw, _ in segments:
        if section != "purpose":
            continue
        if purpose and re.search(r"\b(?:a|an|the|de|du|le|la|les|un|une)\s*$", purpose[-1], re.I):
            purpose[-1] += " " + raw
        else:
            purpose.append(raw)
    return [item[:420] for item in (purpose or duties)[:3]]
