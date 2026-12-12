"""Coordinate backend access and offline maintenance for one workspace."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import stat

from app.database import DEFAULT_DATA


def data_path():
    return Path(os.getenv("JOBAGENT_DATA_DIR", DEFAULT_DATA)).resolve()


def private(path, *, directory=False):
    metadata = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(metadata.st_mode) or metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
        raise RuntimeError(f"Expected an owner-only {'directory' if directory else 'file'}: {path.name}")


def read_private(path, limit):
    """Validate the opened descriptor before reading any credential bytes."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_size > limit):
            raise ValueError("Expected a bounded owner-only credential file.")
        with os.fdopen(fd, "rb", closefd=False) as file:
            data = file.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Credential file exceeds its size limit.")
        return data.decode("utf-8")
    finally:
        os.close(fd)


@contextmanager
def workspace_lock(path, *, recovery=False):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    private(path, directory=True)
    fd = os.open(path / "agent.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise RuntimeError("Invalid workspace lock file.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Workspace is busy. Stop the JobAgent backend before maintenance.") from None
        if not recovery and (path / ".restore-pending").exists():
            raise RuntimeError("A restore was interrupted. Resume it with the backup restore command.")
        yield
    finally:
        os.close(fd)
