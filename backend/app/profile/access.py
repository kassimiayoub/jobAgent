import os
import re
import secrets
from pathlib import Path

from app.workspace import read_private


def access_key(directory: Path) -> str:
    path = directory / "profile.key"
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        key = read_private(path, 64).strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", key):
            raise RuntimeError("Check the local profile.key contents and owner-only permissions")
        return key
    key = secrets.token_urlsafe(32)
    with os.fdopen(descriptor, "w") as stream:
        stream.write(key + "\n")
    return key
