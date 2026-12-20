"""Offline ARGUS history audit. Output excludes paths, text and credential values."""
import os
import re
import subprocess
from pathlib import Path

from dotenv import dotenv_values

NAMES = (
    "DISCORD_TOKEN", "ARGUS_API_KEY", "ARGUS_INGESTION_KEY",
    "ARGUS_LOCAL_ANALYTICS_KEY", "ARGUS_REPORTING_KEY", "ARGUS_ADMINISTRATION_KEY",
)
ASSIGN = re.compile(
    rb"(?i)(?<![a-z0-9_])(?:"
    + b"|".join(x.encode() for x in NAMES)
    + rb""")["']?[ \t]*[:=][ \t]*["']?([A-Za-z0-9_./+=-]{20,})"""
)
TOKEN = re.compile(rb"[\w-]{20,32}\.[\w-]{6}\.[\w-]{23,100}")
PRIVATE = re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")
LIMIT = 16 * 1024 * 1024


def audit(root):
    def git(*args):
        return subprocess.run(
            ["git", "--no-replace-objects", *args], cwd=root, check=True,
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ).stdout

    if git("rev-parse", "--show-prefix").strip():
        raise ValueError("Run from checkout root")
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("Shallow repository")
    path = root / ".env"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing local configuration")
    values = dotenv_values(path, interpolate=False)
    if "DISCORD_TOKEN" not in values:
        from security.bot_token import read_token

        values["DISCORD_TOKEN"] = read_token()
    if any(not values.get(k) for k in NAMES if k != "ARGUS_API_KEY"):
        raise ValueError("Missing current credential")
    keys = [values[k].encode() for k in NAMES if values.get(k)]
    findings = set()
    seen = set()
    flags = set()

    def inspect(data, origin, kind):
        if any(key in data for key in keys):
            findings.add((origin, kind, "exact local credential"))
        for regex, label in (
            (ASSIGN, "possible literal credential"),
            (TOKEN, "possible Discord token"),
            (PRIVATE, "private key marker"),
        ):
            # Only this exact reviewed test blob contains the synthetic header.
            if regex is PRIVATE and kind == "d8ec83c2702243809374f10dcec65cdaeddf85d0":
                continue
            if regex.search(data):
                findings.add((origin, kind, label))

    commits = git("rev-list", "--all", "--reflog", "HEAD").splitlines()
    for raw in commits:
        commit = raw.decode("ascii")
        inspect(git("cat-file", "commit", commit), commit, "commit")
        tree = git("ls-tree", "-rlz", commit)
        for entry in tree.split(b"\0"):
            if not entry:
                continue
            meta, name = entry.split(b"\t", 1)
            _, kind, oid, size = meta.split()
            if kind != b"blob":
                flags.add("submodule")
                continue
            base = name.rsplit(b"/", 1)[-1].lower()
            if (base == b".env" or base.startswith(b".env.")) and base not in (
                b".env.example", b".env.sample", b".env.template",
            ) and oid not in flags:
                findings.add((commit, oid.decode(), "tracked environment file"))
                flags.add(oid)
            if oid in seen:
                continue
            seen.add(oid)
            if int(size) > LIMIT:
                flags.add("oversized blob")
                continue
            data = git("cat-file", "blob", oid.decode())
            inspect(data, commit, oid.decode())
            if data.startswith(b"version https://git-lfs.github.com/spec/v1"):
                flags.add("LFS payload")
            if data.startswith((b"PK\x03\x04", b"\x1f\x8b", b"7z\xbc\xaf")):
                flags.add("archive")
    gaps = sorted(x for x in flags if isinstance(x, str))
    return len(commits), len(seen), sorted(findings), gaps


def main(root):
    try:
        commits, blobs, findings, gaps = audit(root)
    except (OSError, ValueError, subprocess.SubprocessError):
        print("INCOMPLETE: check Git, full local history and .env configuration.")
        return 2
    print(f"Examined {commits} commits and inventoried {blobs} unique blobs.")
    for commit, obj, label in findings:
        print("REVIEW", commit, obj, label)
    for gap in gaps:
        print("INCOMPLETE:", gap)
    if gaps:
        return 2
    if findings:
        return 1
    print("PASS: no matches in scanned local history.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(__file__).resolve().parent))
