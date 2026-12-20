"""Move one simple Discord token assignment outside the project."""
import argparse
import io
import os
import re
from pathlib import Path

from dotenv import dotenv_values

from rotate_keys import write_atomic
from security.bot_token import check_directory, location, read_token
from verify_secrets import audit


def migrate(root, apply=False):
    if "DISCORD_TOKEN" in os.environ or audit(root, os.environ):
        raise ValueError("Unset shell token and run verify_secrets.py first.")
    source = root / ".env"
    original = source.read_bytes()
    pattern = rb"(?m)^[ \t]*(?:export[ \t]+)?DISCORD_TOKEN[ \t]*=[^\r\n]*(?:\r?\n|$)"
    remaining, count = re.subn(pattern, b"", original)
    if count != 1 or b"DISCORD_TOKEN" in remaining:
        raise ValueError("Expected one independent Discord token assignment.")
    before = dotenv_values(stream=io.StringIO(original.decode()), interpolate=False)
    token = before.pop("DISCORD_TOKEN")
    after = dotenv_values(stream=io.StringIO(remaining.decode()), interpolate=False)
    if before != after or not re.fullmatch(r"[A-Za-z0-9._-]{1,4096}", token):
        raise ValueError("Unsupported token or environment format.")
    target = location()
    if root.resolve() in target.resolve().parents:
        raise ValueError("Token destination must be outside the project.")
    if target.parent.exists() or target.parent.is_symlink():
        check_directory(target.parent)
    exists = target.exists() or target.is_symlink()
    if exists and read_token() != token:
        raise ValueError("Different token already exists.")
    if not apply:
        return
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_directory(target.parent)
    if not exists:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(token.encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
    if read_token() != token:
        raise ValueError("Token copy verification failed.")
    write_atomic(source, remaining, original)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        migrate(Path(__file__).resolve().parent, args.apply)
    except (OSError, ValueError, RuntimeError):
        raise SystemExit(
            "Stopped. Check verify_secrets.py, shell exports, token assignment "
            "and destination permissions. Do not paste credentials."
        ) from None
    print("Token migrated." if args.apply else "Ready. No files changed.")
