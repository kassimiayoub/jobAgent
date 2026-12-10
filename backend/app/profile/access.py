import os
import secrets
from pathlib import Path


def access_key(directory: Path) -> str:
    path = directory / "profile.key"
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        key = path.read_text().strip()
        if len(key) != 43 or path.stat().st_mode & 0o077:
            raise RuntimeError("Check the local profile.key contents and owner-only permissions")
        return key
    key = secrets.token_urlsafe(32)
    with os.fdopen(descriptor, "w") as stream:
        stream.write(key + "\n")
    return key
