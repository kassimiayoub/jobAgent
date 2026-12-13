"""Conservative text normalization for local CV imports and profile comparisons."""

import re
import unicodedata
from urllib.parse import urlsplit

from app.profile.languages import PROGRAMMING

TECH_SECTIONS = {"skill", "programming", "framework"}
TECH_NAMES = {
    **PROGRAMMING,
    "langage c": "C", "c language": "C", "go": "Go", "js": "JavaScript", "ts": "TypeScript",
    "html5": "HTML", "css3": "CSS", "html": "HTML", "css": "CSS", "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL", "mysql": "MySQL", "sqlite": "SQLite", "nodejs": "Node.js",
    "node.js": "Node.js", "vue.js": "Vue", "vuejs": "Vue", "react.js": "React", "reactjs": "React",
    "gnu/linux": "Linux", "rest api": "REST API", "rest apis": "REST API", "api rest": "REST API",
    "apis rest": "REST API", "api gemini": "Gemini API", "gemini api": "Gemini API",
}
TECH_NAMES.update({name.casefold(): name for name in (
    "React", "Vue", "Next.js", "NestJS", "FastAPI", "Django", "Flask", "Angular", "Spring Boot",
    "Laravel", "Docker", "Docker Compose", "Linux", "Git", "GitHub", "GitLab", "CI/CD",
    "Kubernetes", "Nginx", "Redis", "MongoDB", "Tailwind CSS", "Ollama", "Postman",
)})
LANGUAGES = {"anglais": "english", "francais": "french", "arabe": "arabic", "espagnol": "spanish",
             "allemand": "german", "italien": "italian"}
LEVELS = {"langue maternelle": "native", "maternel": "native", "native speaker": "native",
          "courant": "fluent", "courante": "fluent", "intermediaire": "intermediate",
          "debutant": "beginner", "avance": "advanced"}
TITLES = {
    "experience": {
        "stagiaire en developpement logiciel": "software development intern",
        "stage en developpement logiciel": "software development intern",
        "stagiaire en developpement web": "web development intern",
    },
    "education": {"developpement logiciel": "software development",
                  "administration de bases de donnees": "database administration",
                  "administration des bases de donnees": "database administration"},
}
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
URL = re.compile(r"(?:https?://|www\.)[^\s<>]+|(?:linkedin\.com/in|github\.com)/[^\s<>]+", re.I)
PHONE = re.compile(r"(?<![\w/])(?:\+\s*|00)?\(?\d[\d ().-]{6,25}\d(?![\w/])")
SPACED = re.compile(r"(?<!\w)(?:[^\W\d_] ){2,}[^\W\d_](?!\w)")
INSTRUCTIONS = re.compile(
    r"^(?:please\s+)?(?:this (?:file|document|template) (?:is intended|is designed|contains instructions)|fill (?:in|out)|complete (?:this|the)|replace (?:this|the)|"
    r"enter (?:your|the)|paste (?:your|the)|add your|remove this|use this|"
    r"do not (?:share|include|publish|commit)|never (?:share|include|publish|commit)|"
    r"remplissez|renseignez|remplacez|ne (?:partagez|publiez|commitez) pas)\b"
)
IGNORED_HEADINGS = {
    "instructions", "import instructions", "instructions d'importation", "privacy", "privacy notes",
    "privacy and security", "confidentialite", "notes de confidentialite", "template instructions",
    "how to use this template", "how to use", "verification notes", "notes de verification",
    "table of contents", "sommaire", "privacy notice", "privacy and sharing", "instructions for use",
    "import and review instructions", "instructions d'utilisation", "notice de confidentialite",
}


def folded(value: str) -> str:
    return " ".join("".join(ch for ch in unicodedata.normalize("NFKD", value.casefold())
                            if not unicodedata.combining(ch)).split())


def clean_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).translate(
        dict.fromkeys(map(ord, "\u00ad\ufeff\u200b\u200c\u200d\u2060\ufffd"))
    )
    return " ".join(text.split())


def pdf_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).replace("\xa0", " ")
    text = clean_text(SPACED.sub(lambda hit: hit[0].replace(" ", ""), text))
    text = re.sub(r"(?<=\w)\s*@\s*(?=[\w.-])", "@", text)
    text = re.sub(r"https?\s*:\s*/\s*/\s*", lambda hit: hit[0].replace(" ", ""), text)
    text = re.sub(r"\b(github|linkedin)\s*\.\s*com\s*/\s*",
                  lambda hit: hit[1].lower() + ".com/", text, flags=re.I)
    text = re.sub(r"(?<=linkedin\.com/in)\s*/\s*", "/", text, flags=re.I)
    return re.sub(r"(?<!\w)(C)\s*\+\s*\+(?!\w)", r"\1++", text, flags=re.I)


def phone_digits(value: str) -> str:
    international = value.startswith(("+", "00"))
    if international:
        value = re.sub(r"^((?:\+|00)\s*\d{1,3}\s*)\(0\)", r"\1", value)
    digits = re.sub(r"\D", "", value)
    return digits[2:] if value.startswith("00") else digits


def contact_value(section: str, value: str) -> str:
    if section == "phone" and PHONE.fullmatch(value) and 8 <= len(phone_digits(value)) <= 15:
        return ("+" if value.startswith(("+", "00")) else "") + phone_digits(value)
    if section == "website":
        value = value.strip("<>").rstrip(".,;)")
        if URL.fullmatch(value) and not value.startswith(("https://", "http://")):
            value = "https://" + value
    return value


def key_for(section: str, value: str) -> str:
    value = clean_text(value)
    key = folded(value)
    if section in TECH_SECTIONS:
        return TECH_NAMES.get(key, key).casefold()
    if section == "phone":
        return phone_digits(value) if PHONE.fullmatch(value) else key
    if section == "website":
        try:
            url = urlsplit(contact_value(section, value))
            if url.hostname:
                host = url.netloc.casefold().removeprefix("www.")
                path = url.path.rstrip("/")
                if host in {"linkedin.com", "github.com"}:
                    path = path.casefold()
                return host + path + ("?" + url.query if url.query else "") + ("#" + url.fragment if url.fragment else "")
        except ValueError:
            pass
        return value
    if section == "language":
        return LANGUAGES.get(key, key)
    return TITLES.get(section, {}).get(key, key)


def skill_values(value: str) -> list[str]:
    """Split deliberate lists without breaking CI/CD, C/C++, or punctuation in technology names."""
    pieces = re.split(r"\s*[,;|•]\s*|\s+/\s+", value)
    values = [pdf_text(piece.strip(" *`")) for piece in pieces]
    return [TECH_NAMES.get(folded(value), value) for value in values if value]


def invalid_fragment(value: str, section: str) -> bool:
    text = folded(value.strip("#*_- :"))
    return bool(not any(ch.isalnum() for ch in text) or INSTRUCTIONS.match(text)
                or text in IGNORED_HEADINGS
                or re.fullmatch(r"(?:page )?\d+(?:\s*/\s*\d+)?", text)
                or (section in TECH_SECTIONS and (
                    text in {"skills", "technical skills", "competences", "competences techniques",
                             "languages", "tools", "technologies", "autres", "other"}
                    or re.search(r"[,;|]\s*$|(?:,|;)\s*(?:etc\.?|and more|et autres)$", text)
                )))
