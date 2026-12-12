"""Offline, owner-only SQLite and document snapshots."""
import argparse
from contextlib import closing
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from uuid import uuid4

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from app.workspace import data_path, private, workspace_lock

DB = "workspace.sqlite3"
NAME = re.compile(r"(?:backup|safety|pre-migration)-[0-9TZ]+-[0-9a-f]{8}")
DOCUMENT = re.compile(r"[0-9a-f]{32}(?:\.pdf)?")


def connect_read(path):
    private(path)
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def digest(path):
    private(path)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def contents(path):
    files = {DB: digest(path / DB)}
    docs = path / "documents"
    private(docs, directory=True)
    for file in docs.iterdir():
        if not DOCUMENT.fullmatch(file.name):
            raise RuntimeError("Unexpected filename in document storage.")
        files[f"documents/{file.name}"] = digest(file)
    return files


def check_database(path, files):
    with closing(connect_read(path / DB)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("SQLite integrity or foreign key check failed.")
        revision, = db.execute("SELECT version_num FROM alembic_version").fetchone()
        columns = {row[1] for row in db.execute("PRAGMA table_info(generated_document)")}
        if columns:
            pdf = "pdf_sha256" if "pdf_sha256" in columns else "NULL"
            for token, checksum in db.execute(f"SELECT token, {pdf} FROM generated_document WHERE NOT deleted"):
                if f"documents/{token}" not in files:
                    raise RuntimeError("A saved document is missing.")
                if checksum and files.get(f"documents/{token}.pdf") != checksum:
                    raise RuntimeError("A saved PDF does not match its stored checksum.")
    return revision


def backup_root(workspace):
    path = workspace / "backups"
    path.mkdir(mode=0o700, exist_ok=True)
    private(path, directory=True)
    return path


def sync(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def sync_snapshot(path, files):
    for relative in files:
        sync(path / relative)
    sync(path / "documents")
    sync(path)


def snapshot(workspace, prefix="backup"):
    root = backup_root(workspace)
    name = f"{prefix}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
    with TemporaryDirectory(dir=root, prefix=".creating-") as tmp:
        path = Path(tmp) / name
        path.mkdir(mode=0o700)
        with closing(connect_read(workspace / DB)) as source, closing(sqlite3.connect(path / DB)) as dest:
            source.backup(dest)
        (path / DB).chmod(0o600)
        docs = workspace / "documents"
        target = path / "documents"
        target.mkdir(mode=0o700)
        if docs.exists() or docs.is_symlink():
            private(docs, directory=True)
            for file in docs.iterdir():
                if not DOCUMENT.fullmatch(file.name):
                    raise RuntimeError("Unexpected filename in document storage.")
                private(file)
                shutil.copy(file, target / file.name)
        files = contents(path)
        revision = check_database(path, files)
        manifest = path / "manifest.json"
        manifest.write_text(json.dumps({"revision": revision, "files": files}, indent=2))
        manifest.chmod(0o600)
        sync_snapshot(path, [*files, "manifest.json"])
        path.rename(root / name)
        sync(root)
    return name


def preserve_damaged(workspace):
    """Keep a locked, unreadable workspace for recovery without treating it as a snapshot."""
    root = backup_root(workspace)
    name = f"damaged-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}"
    with TemporaryDirectory(dir=root, prefix=".preserving-") as tmp:
        path = Path(tmp) / name
        path.mkdir(mode=0o700)
        docs = workspace / "documents"
        target = path / "documents"
        target.mkdir(mode=0o700)
        files = []
        for file in (workspace / (DB + suffix) for suffix in ("", "-wal", "-shm", "-journal")):
            if file.exists():
                private(file)
                shutil.copy(file, path / file.name)
                files.append(file.name)
        if docs.exists():
            private(docs, directory=True)
            for file in docs.iterdir():
                private(file)
                shutil.copy(file, target / file.name)
                files.append(f"documents/{file.name}")
        sync_snapshot(path, files)
        path.rename(root / name)
        sync(root)
    return name


def validate(workspace, name):
    if not NAME.fullmatch(name):
        raise RuntimeError("Choose a snapshot name from backup list.")
    path = backup_root(workspace) / name
    private(path, directory=True)
    private(path / "manifest.json")
    manifest = json.loads((path / "manifest.json").read_text())
    files = contents(path)
    if files != manifest["files"] or check_database(path, files) != manifest["revision"]:
        raise RuntimeError("Backup manifest does not match its contents.")
    return path, manifest["revision"]


def restore(workspace, name, config):
    path, revision = validate(workspace, name)
    if revision != ScriptDirectory.from_config(config).get_current_head():
        raise RuntimeError(f"Backup schema {revision} requires its matching application checkout.")
    marker = workspace / ".restore-pending"
    safety = None
    if marker.exists():
        private(marker)
        safety = json.loads(marker.read_text())["safety"]
    elif (workspace / DB).exists():
        try:
            safety = snapshot(workspace, "safety")
        except (RuntimeError, sqlite3.DatabaseError):
            safety = preserve_damaged(workspace)
    elif (workspace / "documents").exists():
        safety = preserve_damaged(workspace)
    with TemporaryDirectory(dir=workspace, prefix=".restoring-") as tmp:
        stage = Path(tmp)
        shutil.copy(path / DB, stage / DB)
        shutil.copytree(path / "documents", stage / "documents")
        with closing(sqlite3.connect(stage / DB)) as db, db:
            # Preserve policy, and require an owner decision before resuming side effects.
            db.execute("UPDATE agent_control SET state='disabled'")
            db.execute("UPDATE agent_run SET status='cancelled', cancel=1, ended=unixepoch() WHERE status='queued'")
            db.execute("UPDATE telegram_settings SET enabled=0")
            db.execute("UPDATE telegram_delivery SET state='skipped', message='' WHERE state='queued'")
        (stage / "marker").write_text(json.dumps({"source": name, "safety": safety}))
        (stage / "marker").chmod(0o600)
        sync_snapshot(stage, [DB, "marker", *(f"documents/{p.name}" for p in (stage / "documents").iterdir())])
        (stage / "marker").replace(marker)
        sync(workspace)
        docs = workspace / "documents"
        if docs.exists():
            private(docs, directory=True)
            docs.rename(stage / "previous-documents")
        (stage / "documents").rename(docs)
        for suffix in ("-wal", "-shm", "-journal"):
            (workspace / (DB + suffix)).unlink(missing_ok=True)
        (stage / DB).replace(workspace / DB)
        check_database(workspace, contents(workspace))
        sync(workspace)
        marker.unlink()
        sync(workspace)
    return safety


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("migrate", "create", "list", "validate", "restore"))
    parser.add_argument("name", nargs="?")
    args = parser.parse_args()
    if bool(args.name) != (args.action in {"validate", "restore"}):
        parser.error("Supply a snapshot name only for validate or restore.")
    workspace = data_path()
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    try:
        with workspace_lock(workspace, recovery=args.action in {"list", "validate", "restore"}):
            match args.action:
                case "migrate":
                    if (workspace / DB).exists() and (workspace / DB).stat().st_size:
                        with closing(connect_read(workspace / DB)) as db:
                            old = db.execute("SELECT version_num FROM alembic_version").fetchone()
                        if old != (ScriptDirectory.from_config(config).get_current_head(),):
                            print("Pre-migration backup:", snapshot(workspace, "pre-migration"))
                    command.upgrade(config, "head")
                case "create":
                    print(snapshot(workspace))
                case "list":
                    for path in sorted(backup_root(workspace).iterdir(), reverse=True):
                        if NAME.fullmatch(path.name):
                            print(path.name)
                case "validate":
                    print("Valid backup, revision", validate(workspace, args.name)[1])
                case "restore":
                    validate(workspace, args.name)
                    print("Restoring replaces workspace records and document versions. Automation will be disabled.")
                    if input(f"Type {args.name} to continue: ") != args.name:
                        raise RuntimeError("Restore cancelled.")
                    print("Restore complete. Safety backup:", restore(workspace, args.name, config) or "none (empty workspace)")
    except (RuntimeError, OSError, ValueError, KeyError, sqlite3.Error, EOFError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
