"""Rotate local ARGUS keys. Run with the services stopped and .env editor closed."""
import argparse
import io
import os
import re
import secrets
import stat
import tempfile
from pathlib import Path

from dotenv import dotenv_values

from security.credentials import CREDENTIAL_VARIABLES, CredentialStore
from verify_secrets import audit

NAMES = tuple(CREDENTIAL_VARIABLES.values())


def replace_keys(text, replacements):
    for name in NAMES:
        pattern = rf"(?m)^([ \t]*(?:export[ \t]+)?{name}[ \t]*=[ \t]*)(['\"]?)([a-f0-9]{{64}})\2([ \t]*(?:#[^\r\n]*)?\r?)$"
        if len(re.findall(rf"(?m)^[ \t]*(?:export[ \t]+)?{name}[ \t]*=", text)) != 1:
            raise ValueError("Missing or duplicate key assignment.")
        text, count = re.subn(
            pattern, lambda m, key=name: m[1] + m[2] + replacements[key] + m[2] + m[4], text
        )
        if count != 1:
            raise ValueError("Unsupported key format.")
    parsed = dotenv_values(stream=io.StringIO(text), interpolate=False)
    CredentialStore(parsed)
    if any(parsed[name] != replacements[name] for name in NAMES):
        raise ValueError("Configuration parsing mismatch.")
    return text


def write_atomic(path, contents, expected):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".argus-rotate-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        if path.is_symlink() or path.read_bytes() != expected:
            raise ValueError("Configuration changed during rotation.")
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def rotate(root, confirm, check_only=False):
    path = root / ".env"
    if audit(root, os.environ):
        raise ValueError("Run verify_secrets.py first.")
    if any(name in os.environ for name in NAMES):
        raise ValueError("Unset exported scoped keys first.")
    if stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("Rotation requires mode 600.")
    original = path.read_bytes()
    old = dotenv_values(stream=io.StringIO(original.decode()), interpolate=False)
    keys = {name: secrets.token_hex(32) for name in NAMES}
    if set(keys.values()).intersection(old.values()):
        raise ValueError("Generated key collision.")
    updated = replace_keys(original.decode(), keys).encode()
    if check_only:
        print("PASS: configuration supports rotation. No changes made.")
        return
    if confirm("Services stopped? Type ROTATE to continue: ") != "ROTATE":
        print("Cancelled. No changes made.")
        return
    write_atomic(path, updated, original)
    keep = False
    try:
        print("New keys installed. In another terminal start both services,")
        print("run verify_access.py and verify Discord ingestion.")
        print("For rollback, stop both services before typing ROLLBACK.")
        while True:
            choice = confirm("Type KEEP or ROLLBACK: ")
            if choice in ("KEEP", "ROLLBACK"):
                keep = choice == "KEEP"
                break
    finally:
        if not keep:
            write_atomic(path, original, updated)
            print("Original keys restored. Restart both services.")
    print("Rotation committed." if keep else "Rotation rolled back.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        rotate(Path(__file__).resolve().parent, input, not args.apply)
    except (OSError, RuntimeError, ValueError, EOFError, KeyboardInterrupt):
        raise SystemExit("Rotation interrupted. Check .env and service state before retrying.") from None
