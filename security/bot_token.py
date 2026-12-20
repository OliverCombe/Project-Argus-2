"""Read the bot credential only when explicitly requested."""
import os
import stat
from pathlib import Path


def location():
    return Path.home() / "Library/Application Support/Project-Argus/discord.token"


def check_directory(folder):
    info = folder.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise ValueError("Expected a private, owner-only token directory.")


def read_token():
    path = location()
    check_directory(path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise ValueError("Invalid token file permissions or ownership.")
        value = stream.read(4097)
    if not value or len(value) > 4096 or any(c < 33 or c > 126 for c in value):
        raise ValueError("Invalid Discord token file.")
    return value.decode("ascii")
