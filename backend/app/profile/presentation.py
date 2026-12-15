"""Present verified profile data while retaining original values for review and export."""
import re

from app.profile.languages import programming_name
from app.profile.normalization import folded, key_for


EDUCATION_TITLES = {
    "software development studies": ("Software Development Studies", "Formation en développement logiciel"),
    "software development": ("Software Development", "Développement logiciel"),
    "developpement logiciel": ("Software Development", "Développement logiciel"),
    "bachelor's degree in database administration": ("Bachelor’s Degree in Database Administration", "Licence en administration des bases de données"),
    "specialized technician diploma in it development": ("Specialized Technician Diploma in IT Development", "Diplôme de technicien spécialisé en développement informatique"),
    "baccalaureate, experimental sciences — physical sciences": ("Baccalaureate in Experimental Sciences, Physical Sciences", "Baccalauréat sciences expérimentales, sciences physiques"),
}
EDUCATION_STATUS = {
    "current studies": ("Ongoing studies", "Formation en cours"),
    "currently studying": ("Ongoing studies", "Formation en cours"),
    "in progress": ("Ongoing studies", "Formation en cours"),
    "ongoing": ("Ongoing studies", "Formation en cours"),
    "en cours": ("Ongoing studies", "Formation en cours"),
}
DATE_RANGE = re.compile(r"(?:19|20)\d{2}(?:\s*(?:-|–|—|to|à)\s*(?:(?:19|20)\d{2}|present|actuel))?", re.I)


def education_display(record, language="en"):
    parts = [part.strip() for part in record.value.split("|")]
    title = parts[0]
    translated = EDUCATION_TITLES.get(folded(title), (title, title))[language == "fr"]
    fields = {key: record.fields[key] for key in ("institution", "location", "dates") if record.fields.get(key)}
    if len(parts) in (3, 4) and (period := parts[-1]):
        status = EDUCATION_STATUS.get(folded(period))
        dated = DATE_RANGE.fullmatch(period)
        if (dated or status and re.search(r"1337|school|universit|institut|ecole|lycee", folded(parts[1]))) and parts[1]:
            fields.setdefault("institution", parts[1])
            if len(parts) == 4 and parts[2]:
                fields.setdefault("location", parts[2])
            fields.setdefault("dates", status[language == "fr"] if status else period)
    if language == "fr" and fields.get("dates"):
        fields["dates"] = re.sub(r"(?i)\bpresent\b", "aujourd’hui", fields["dates"])
    return {"title": translated, **fields}


# Order defines display order. Exact aliases and conservative term groups share CV and profile labels.
FAMILIES = {
    "programming": ("Programming languages", "Langages de programmation", r""),
    "frontend": ("Frontend development", "Développement front-end", r"react|vue|angular|html|css|vite|hooks|context api|usereducer|global state"),
    "backend": ("Backend development", "Développement back-end", r"node\.js|nestjs|express|fastapi|django|flask|jee|java ee|spring|laravel|dependency injection|backend architecture"),
    "data": ("Databases and ORM", "Bases de données et ORM", r"sql|database|postgresql|mysql|sqlite|mongodb|mariadb|prisma|orm"),
    "api": ("APIs and integrations", "API et intégrations", r"api|socket\.io|integration|graphql"),
    "infra": ("DevOps and infrastructure", "DevOps et infrastructure", r"docker|nginx|linux|ubuntu|wsl2|virtualization|container|git|ci/cd|systemd|kubernetes|makefiles"),
    "systems": ("Systems programming", "Programmation système", r"tcp/ip|socket|shell|networking|pointers|linked lists|debugging|unix"),
    "security": ("Security and authentication", "Sécurité et authentification", r"authenticat|authoriz|two-factor|session management|https|ssl/tls|sso"),
    "ai": ("AI and automation", "IA et automatisation", r"automation|ollama|qwen|gemini|llm|generative ai"),
    "other": ("Other verified technologies", "Autres technologies vérifiées", r""),
}

SKILL_NAMES = {
    "jee (java ee)": "Java EE", "nestjs": "NestJS", "prisma orm": "Prisma ORM",
    "react hooks": "React Hooks", "rest api development": ("REST API development", "Développement d’API REST"),
    "api integration": ("API integration", "Intégration d’API"),
    "object-oriented programming": ("Object-oriented programming", "Programmation orientée objet"),
    "dependency injection": ("Dependency injection", "Injection de dépendances"),
    "modular backend architecture": ("Modular backend architecture", "Architecture back-end modulaire"),
    "relational database modeling": ("Relational database modeling", "Modélisation de bases relationnelles"),
    "database migrations": ("Database migrations", "Migrations de bases de données"),
    "authentication and authorization concepts": ("Authentication and authorization concepts", "Principes d’authentification et d’autorisation"),
    "two-factor authentication concepts": ("Two-factor authentication concepts", "Principes de l’authentification à deux facteurs"),
    "session management concepts": ("Session management concepts", "Principes de gestion des sessions"),
    "networking and client/server programming concepts": ("Networking and client/server programming concepts", "Principes des réseaux et de la programmation client-serveur"),
    "pointers": ("Pointers", "Pointeurs"), "linked lists": ("Linked lists", "Listes chaînées"),
    "shell programming": ("Shell programming", "Programmation shell"), "debugging": ("Debugging", "Débogage"),
    "socket programming": ("Socket programming", "Programmation par sockets"),
    "linux system administration": ("Linux system administration", "Administration de systèmes Linux"),
    "virtualization": ("Virtualization", "Virtualisation"), "container networking": ("Container networking", "Réseaux de conteneurs"),
    "global state management": ("Global state management", "Gestion de l’état global"),
    "custom react hooks": ("Custom React Hooks", "Hooks React personnalisés"),
}


def skill_display(value, section, language="en"):
    key = key_for("skill", value)
    family = "programming" if key != "sql" and (programming_name(value) or section == "programming") else next(
        (name for name, (_, _, pattern) in FAMILIES.items() if pattern and re.search(pattern, key)), "other")
    spelling = SKILL_NAMES.get(key, "SQL" if key == "sql" else programming_name(value) or value)
    if isinstance(spelling, tuple):
        spelling = spelling[language == "fr"]
    return key, family, spelling


def skill_groups(records):
    results = {key: {} for key in FAMILIES}
    for row in records:
        if row.section in {"skill", "framework", "programming"}:
            key, family, name = skill_display(row.value, row.section)
            results[family].setdefault(key, {"name": name, "ids": []})["ids"].append(row.id)
    return [{"label": FAMILIES[family][0], "skills": list(values.values())} for family, values in results.items() if values]
