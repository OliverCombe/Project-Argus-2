"""Read-only ARGUS credential exposure assessment. Never print secret values."""
import os
import plistlib
import subprocess
import sys
from pathlib import Path

NAMES = (
    "DISCORD_TOKEN", "ARGUS_INGESTION_KEY", "ARGUS_LOCAL_ANALYTICS_KEY",
    "ARGUS_REPORTING_KEY", "ARGUS_ADMINISTRATION_KEY", "ARGUS_API_KEY",
)

PROBE = """
import contextlib, importlib, io, os, sys
names = sys.argv[2:]
with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    module = importlib.import_module(sys.argv[1])
print(''.join('1' if os.environ.get(name) else '0' for name in names))
"""


def probe(root, module, environment):
    clean = {key: value for key, value in environment.items() if key not in NAMES}
    result = subprocess.run(
        [sys.executable, "-B", "-c", PROBE, module, *NAMES],
        check=False, cwd=root, env=clean, capture_output=True, timeout=30,
    )
    bits = result.stdout.strip()
    if result.returncode or len(bits) != len(NAMES) or set(bits) - set(b"01"):
        raise ValueError("Import probe failed.")
    return {name for name, bit in zip(NAMES, bits) if bit == 49}


def inspect_agent(path):
    with path.open("rb") as stream:
        data = plistlib.load(stream)
    if not isinstance(data, dict):
        raise TypeError("Invalid plist.")
    env = data.get("EnvironmentVariables", {})
    args = data.get("ProgramArguments", [])
    if not isinstance(env, dict) or not isinstance(args, list):
        raise TypeError("Invalid agent configuration.")
    return (
        set(NAMES).intersection(env),
        {name for name in NAMES if any(name in str(arg) for arg in args)},
    )


def report(root, agents, environment):
    review = False
    incomplete = False
    inherited = set(NAMES).intersection(environment)
    if inherited:
        print("REVIEW shell exports:", ", ".join(sorted(inherited)))
        review = True
    for label, module in (("api", "api"), ("bot client", "api_client")):
        try:
            names = probe(root, module, environment)
        except (OSError, ValueError, subprocess.SubprocessError):
            print("INCOMPLETE import:", label)
            incomplete = True
            continue
        print(label, "environment after import:", ", ".join(sorted(names)) or "none")
        if "ARGUS_API_KEY" in names or (label == "api" and "DISCORD_TOKEN" in names):
            print("REVIEW unnecessary credential loaded:", label)
            review = True
    for label in ("api", "bot"):
        try:
            env, args = inspect_agent(agents / f"com.argus.{label}.plist")
        except (OSError, TypeError, ValueError, plistlib.InvalidFileException, EOFError):
            print("INCOMPLETE LaunchAgent:", label)
            incomplete = True
            continue
        if env or args:
            print("REVIEW LaunchAgent", label, "named variables:", ", ".join(sorted(env | args)))
            review = True
        else:
            print("LaunchAgent", label, "no recognized credential names in env or arguments.")
    return 2 if incomplete else int(review)


if __name__ == "__main__":
    raise SystemExit(report(
        Path(__file__).resolve().parent, Path.home() / "Library/LaunchAgents", os.environ
    ))
