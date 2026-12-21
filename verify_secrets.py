"""Read-only checks for the ARGUS checkout on macOS or Linux."""
import os
import stat
import subprocess
from pathlib import Path

from dotenv import dotenv_values

from security.credentials import (
    CREDENTIAL_VARIABLES,
    CredentialConfigurationError,
    CredentialStore,
)


def audit(root, environment):
    problems = []

    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, timeout=10,
            check=False,
        )

    try:
        tracked = git("ls-files", "--", ".env")
        ignored = git("check-ignore", "--no-index", "-q", "--", ".env")
        if tracked.returncode or ignored.returncode not in (0, 1):
            problems.append("Cannot verify Git index and ignore rules.")
        else:
            if tracked.stdout:
                problems.append(".env is tracked in the Git index.")
            if ignored.returncode:
                problems.append(".env is not ignored by Git.")
    except (OSError, subprocess.TimeoutExpired):
        problems.append("Git check unavailable.")

    path = root / ".env"
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return problems + [".env must be a regular file without links."]
        if info.st_uid != os.getuid():
            return problems + [".env has a different owner."]
        if stat.S_IMODE(info.st_mode) not in (0o400, 0o600):
            problems.append(".env permissions should be 400 or 600.")
        with open(path, encoding="utf-8", opener=lambda p, f: os.open(p, f | os.O_NOFOLLOW)) as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                return problems + [".env changed during verification."]
            values = dotenv_values(stream=stream, interpolate=False)
    except (OSError, UnicodeError):
        return problems + ["Cannot read .env as UTF-8."]

    if "ARGUS_API_KEY" in values or "ARGUS_API_KEY" in environment:
        problems.append("Legacy ARGUS_API_KEY is still configured.")
    try:
        CredentialStore(values)
    except CredentialConfigurationError as exc:
        problems.append(str(exc))

    if "DISCORD_TOKEN" not in values:
        from security.bot_token import read_token

        try:
            values["DISCORD_TOKEN"] = read_token()
        except (OSError, ValueError):
            problems.append("Cannot verify private Discord token file.")
    token = values.get("DISCORD_TOKEN")
    if not token or not token.strip():
        problems.append("Missing DISCORD_TOKEN.")
    elif any(token == values.get(name) for name in CREDENTIAL_VARIABLES.values()):
        problems.append("Discord token reused as an API key.")

    for name in (*CREDENTIAL_VARIABLES.values(), "DISCORD_TOKEN"):
        if name in environment and environment[name] != values.get(name):
            problems.append(f"Shell override differs from .env for {name}.")
    return problems


if __name__ == "__main__":
    failures = audit(Path(__file__).resolve().parent, os.environ)
    for failure in failures:
        print("FAIL", failure)
    if not failures:
        print("PASS: local credential file and Git checks.")
    raise SystemExit(int(bool(failures)))
