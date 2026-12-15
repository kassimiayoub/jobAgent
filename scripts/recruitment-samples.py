"""Generate local review artifacts through the protected CV Studio endpoints."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import tempfile
from contextlib import closing

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import make_engine
from app.documents.content import Options, cv_data
from app.documents.render import render_pdf
from app.main import create_app
from app.profile.store import verified_entries
from app.workspace import private, read_private, workspace_lock

ROOT = Path(__file__).resolve().parents[1]
DOCS = "/api/profile/documents"

PROFILE = (
    ("name", "Camille Laurent", {}),
    ("email", "camille.laurent@example.org", {}),
    ("location", "Rabat, Maroc", {}),
    ("education", "Informatique", {"institution": "Institut des sciences numériques", "dates": "2024–2027"}),
    ("experience", "Software Development Intern", {
        "employer": "Atelier Numérique", "dates": "2025",
        "responsibilities": "Added request validation to a REST API and tested error responses.",
        "technologies": "Python, FastAPI, SQLite",
        "wording_en": "Added input validation to a REST API and tested error responses.",
        "wording_fr": "J’ai ajouté la validation des requêtes à une API REST et testé les réponses d’erreur.",
    }),
    ("project", "Atlas", {
        "responsibilities": "Implemented REST endpoints for study-room bookings and wrote integration tests.",
        "technologies": "Python, FastAPI, PostgreSQL, React",
        "wording_en": "Implemented REST endpoints for study-room bookings and wrote integration tests.",
        "wording_fr": "J’ai développé des points d’accès REST pour la réservation de salles et écrit des tests d’intégration.",
    }),
    ("project", "Balise", {
        "responsibilities": "Built Docker images for two services and automated test runs with GitHub Actions.",
        "technologies": "Docker, GitHub Actions, Nginx, Bash",
        "wording_en": "Built Docker images for two services and automated test runs with GitHub Actions.",
        "wording_fr": "J’ai préparé les images Docker de deux services et automatisé l’exécution des tests avec GitHub Actions.",
    }),
    ("project", "Relais", {
        "responsibilities": "Configured Nginx and documented deployment steps for a student web service.",
        "technologies": "Linux, Nginx",
        "wording_en": "Configured Nginx and documented deployment steps for a student web service.",
        "wording_fr": "J’ai configuré Nginx et documenté les étapes de déploiement d’un service web étudiant.",
    }),
    ("project", "Workflow Lab", {
        "kind": "AI-assisted",
        "responsibilities": "Defined requirements for workflow automation and wrote integration tests in Python.",
        "technologies": "Python, FastAPI, Redis",
        "wording_en": "I defined requirements for workflow automation and wrote integration tests in Python on an AI-assisted project.",
        "wording_fr": "J’ai défini les besoins d’automatisation et écrit des tests d’intégration en Python dans un projet assisté par l’IA.",
    }),
    ("project", "Document Portal", {
        "responsibilities": "Wrote integration tests in Python for the document upload flow.",
        "features": "The team used Gemini to summarize documents.",
        "technologies": "Gemini, React",
        "wording_en": "I wrote integration tests in Python for the document upload flow on our team project.",
        "wording_fr": "J’ai écrit des tests d’intégration en Python pour le dépôt de documents dans notre projet d’équipe.",
    }),
    ("programming", "Python", {}), ("programming", "TypeScript", {}),
    ("programming", "C++", {}), ("skill", "Git", {}), ("skill", "Linux", {}),
    ("language", "French", {"level": "Fluent"}),
    ("language", "English", {"level": "Professional"}),
)
ROLES = {
    "applied-ai": {
        "fr": ("Stage PFE – AI Engineer", "Vos missions : Intégrer des agents IA dans des applications internes. Automatiser les processus de traitement de documents. Tester les workflows."),
        "en": ("AI Engineer Internship", "Responsibilities: Integrate AI agents into internal applications. Automate document processing workflows. Test the workflows."),
    },
    "backend": {
        "en": ("Backend Internship", "Responsibilities: Develop REST endpoints for booking operations. Write integration tests and validate incoming requests. Requirements: Python, FastAPI and PostgreSQL."),
        "fr": ("Stage en développement backend", "Vos missions : Développer des points d’accès REST pour les réservations. Écrire des tests d’intégration et valider les requêtes. Compétences requises : Python, FastAPI et PostgreSQL."),
    },
    "devops": {
        "en": ("DevOps Internship", "Responsibilities: Automate deployments for internal services. Maintain Docker images and CI/CD pipelines. Document the release process. Requirements: Docker, Linux and Git."),
        "fr": ("Stage DevOps", "Vos missions : Automatiser le déploiement des services internes. Maintenir les images Docker et les pipelines CI/CD. Documenter les étapes de mise en service. Compétences requises : Docker, Linux et Git."),
    },
}


def migrate(directory):
    os.environ["JOBAGENT_DATA_DIR"] = str(directory)
    command.upgrade(Config("alembic.ini"), "head")


def authorized_client(directory, key):
    # These routes use the normal profile authentication middleware. Omitting lifespan
    # keeps scheduler and integration workers offline in the disposable workspace.
    app = create_app(directory)
    app.state.engine = make_engine(directory)
    app.state.profile_key = key
    app.state.browser_session = secrets.token_urlsafe(32)
    app.state.document_lock = asyncio.Lock()
    return TestClient(app, base_url="http://localhost", headers={"X-JobAgent-Key": key})


def package(client, job, language, target):
    target.mkdir(mode=0o700)
    report = {}
    for kind in ("cv", "letter", "email"):
        options = {"job_id": job, "language": language, "kind": kind}
        if kind == "email":
            options["attachments"] = ["cv", "letter"]
        plan = client.post(DOCS + "/draft", json=options).raise_for_status().json()
        doc = client.post(DOCS, json=options | {
            "entries": plan["selected"], "revision": plan["revision"],
        }).raise_for_status().json()
        extension = "txt" if kind == "email" else "pdf"
        path = target / f"{kind}.{extension}"
        data = client.get(f"{DOCS}/{doc['id']}/file?format={extension if extension == 'pdf' else 'text'}")
        path.write_bytes(data.raise_for_status().content)
        report[kind] = {key: doc[key] for key in ("quality_issues", "quality_suggestions", "evidence_references")}
        if extension == "pdf":
            extracted = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], text=True)
            report[kind]["page_words"] = [len(page.split()) for page in extracted.split("\f") if page.strip()]
            path.with_suffix(".txt").write_text(extracted, encoding="utf-8")
    (target / "review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def synthetic(client, target):
    for section, value, fields in PROFILE:
        profile = client.get("/api/profile").raise_for_status().json()
        client.post("/api/profile/entries", json={
            "revision": profile["revision"], "fact": {"section": section, "value": value, "fields": fields},
        }).raise_for_status()
    for role, locales in ROLES.items():
        for language, (title, description) in locales.items():
            posting = client.post("/api/profile/discovery/jobs/manual", json={
                "url": f"https://example.org/{role}/{language}", "title": title,
                "company": {"backend": "Cobalt Booking", "devops": "Northline Services", "applied-ai": "Example Manufacturer"}[role],
                "location": "Rabat, Morocco", "description": description,
            }).raise_for_status().json()
            package(client, posting["id"], language, target / f"{role}-{language}")
    with Session(client.app.state.engine) as session:
        records = verified_entries(session)
    payload = cv_data(Options(), records)
    tail = "This final sentence remains visible in the rendered document."
    payload["cv"]["sections"].pop("Profile", None)
    payload["cv"]["sections"] = {"Profile": [
        "I document verified design decisions and explain the tradeoffs behind implementation. " * 58 + tail,
    ], **payload["cv"]["sections"]}
    stress = target / "stress-en-lossless"
    stress.mkdir(mode=0o700)
    path = stress / "cv.pdf"
    path.write_bytes(asyncio.run(render_pdf(payload, stress)))
    subprocess.run(["pdftotext", "-layout", path, path.with_suffix(".txt")], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--private-workspace", type=Path)
    args = parser.parse_args()
    target = args.destination.resolve()
    source = args.private_workspace.resolve() if args.private_workspace else None
    if not target.is_relative_to(ROOT / ("data" if args.private_workspace else "output")):
        parser.error("Use a new destination under the ignored data/ or output/ directory as appropriate.")
    os.umask(0o077)
    target.mkdir(mode=0o700)
    os.chdir(ROOT / "backend")
    with tempfile.TemporaryDirectory() as folder:
        workspace = Path(folder)
        if source:
            private(source, directory=True)
            private(source / "agent.lock")
            private(source / "workspace.sqlite3")
            key = read_private(source / "profile.key", 64).strip()
            if len(key) != 43:
                raise SystemExit("Existing profile authorization unavailable.")
            with workspace_lock(source), closing(sqlite3.connect(
                (source / "workspace.sqlite3").as_uri() + "?mode=ro", uri=True,
            )) as original, closing(sqlite3.connect(workspace / "workspace.sqlite3")) as copy:
                original.backup(copy)
        else:
            key = secrets.token_urlsafe(32)
        migrate(workspace)
        client = authorized_client(workspace, key)
        try:
            if source:
                for language in ("fr", "en"):
                    package(client, 4, language, target / language)
            else:
                synthetic(client, target)
        finally:
            client.close()
            client.app.state.engine.dispose()


if __name__ == "__main__":
    main()
