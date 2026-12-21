"""Run one ARGUS monitoring cycle or prepare its macOS LaunchAgent."""
import argparse
import fcntl
import json
import os
import plistlib
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from monitor_incidents import STATE, private_fd
from security.storage import private_creation

ROOT = Path(__file__).resolve().parent
LABEL = "com.argus.monitor"
PLIST = Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")
INTERVAL = 300
LAST = "monitor-result.json"


def prepare():
    # Preserve the virtual environment's interpreter symlink.
    program = [sys.executable, str(ROOT / "monitor_agent.py"), "run"]
    data = plistlib.dumps({
        "Label": LABEL,
        "ProgramArguments": program,
        "WorkingDirectory": str(ROOT),
        "RunAtLoad": True,
        "StartInterval": INTERVAL,
        "Umask": 0o077,
    })
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    if PLIST.is_symlink():
        raise PermissionError
    if PLIST.exists():
        if PLIST.read_bytes() != data:
            raise FileExistsError("Different LaunchAgent already exists")
        print("LaunchAgent already prepared.")
        return
    with PLIST.open("xb") as stream:
        stream.write(data)
    print("Prepared", PLIST)


def execute(script, args, timeout):
    try:
        proc = subprocess.run(
            [sys.executable, str(ROOT / script), *args],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        return "TIMEOUT"
    except OSError:
        return "UNAVAILABLE"
    return proc.returncode


def cycle():
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = STATE.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise PermissionError
    fd = private_fd(STATE / "cycle.lock")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        checks = execute("monitor_incidents.py", [], 260)
        # A nonzero check result can mean an incident just opened.
        delivery = execute("incident_alerts.py", ["--send"], 120)
        record = {
            "completed": datetime.now(timezone.utc).isoformat(),
            "checks": checks, "delivery": delivery,
        }
        with tempfile.NamedTemporaryFile(dir=STATE, delete=False, mode="w") as out:
            json.dump(record, out)
        os.replace(out.name, STATE / LAST)
        return display(record)
    finally:
        os.close(fd)


def display(record):
    completed = datetime.fromisoformat(record["completed"])
    delta = (datetime.now(timezone.utc) - completed).total_seconds()
    checks, delivery = record["checks"], record["delivery"]
    print(f"Completed {completed.isoformat()} | checks={checks} | delivery={delivery}")
    if delta < 0 or delta > 3 * INTERVAL:
        print("INCOMPLETE | Future or stale cycle timestamp")
        return 2
    if delivery != 0 or checks not in (0, 1):
        print("INCOMPLETE | Inspect monitor and delivery commands")
        return 2
    print("REVIEW | Active incident" if checks else "PASS | Cycle completed")
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "run", "status"])
    args = parser.parse_args()
    private_creation()
    try:
        if args.action == "prepare":
            prepare()
            return 0
        if args.action == "status":
            return display(json.loads((STATE / LAST).read_text()))
        return cycle()
    except BlockingIOError:
        print("INCOMPLETE | Another cycle is running")
    except FileExistsError:
        print("INCOMPLETE | Existing LaunchAgent differs. Inspect before replacing.")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print("INCOMPLETE |", type(exc).__name__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
