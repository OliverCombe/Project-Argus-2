"""Run ARGUS storage checks without stopping services or replacing live files."""
import argparse
import math
from datetime import datetime, timezone
from pathlib import Path

from security.storage import private_creation
from verify_backups import FILES
from verify_backups import audit as backup_audit
from verify_integrity import inspect_db
from verify_recovery import drill
from verify_storage import audit as storage_audit


def acceptance(root, max_hours=None):
    backups = root / "backups"
    results = []

    def record(stage, status, detail):
        results.append(status)
        print(f"{status} | {stage} | {detail}")

    def incomplete(stage, exc):
        record(stage, "INCOMPLETE", type(exc).__name__)

    try:
        count, issues = storage_audit(root)
        status = "REVIEW" if issues else "PASS"
        if any(issue.startswith("INCOMPLETE") for issue in issues):
            status = "INCOMPLETE"
        record("Storage metadata", status, f"{count} files, {len(issues)} issues")
        for issue in issues:
            print("  ", issue)
    except Exception as exc:  # noqa: BLE001 - Report incomplete checks and continue independent checks.
        incomplete("Storage metadata", exc)

    for name in FILES:
        try:
            issues = inspect_db(root / name, queue=name == FILES[1])
            status = "REVIEW" if issues else "PASS"
            if any(issue.startswith("incomplete:") for issue in issues):
                status = "INCOMPLETE"
            record(name, status, ", ".join(sorted(issues)) or "integrity checked")
        except Exception as exc:  # noqa: BLE001 - Report incomplete checks and continue independent checks.
            incomplete(name, exc)

    try:
        good, bad, older = backup_audit(backups)
        record("Backup inventory", "PASS" if good and not bad else "REVIEW",
               f"{good} verified sets, {bad} issues, {older} legacy pairs")
    except Exception as exc:  # noqa: BLE001 - Report incomplete checks and continue independent checks.
        incomplete("Backup inventory", exc)

    try:
        selected = drill(backups)
        record("Recovery drill", "PASS", selected)
    except Exception as exc:  # noqa: BLE001 - Report incomplete checks and continue independent checks.
        incomplete("Recovery drill", exc)
        record("Backup age", "INCOMPLETE", "no successful drill")
    else:
        try:
            stamp = datetime.strptime(selected[4:26], "%Y%m%d_%H%M%S_%f")
            delta = datetime.now(timezone.utc) - stamp.replace(tzinfo=timezone.utc)
            hours = delta.total_seconds() / 3600
            if hours < 0:
                record("Backup age", "REVIEW", "future set timestamp")
            elif max_hours is None:
                record("Backup age", "INFO", f"{hours:.2f} h, no age limit selected")
            else:
                record("Backup age", "PASS" if hours <= max_hours else "REVIEW",
                       f"{hours:.2f} h, limit {max_hours:g} h")
        except Exception as exc:  # noqa: BLE001 - Report incomplete checks and continue independent checks.
            incomplete("Backup age", exc)

    code = 2 if "INCOMPLETE" in results else int("REVIEW" in results)
    print("Storage acceptance:", ("PASS", "REVIEW", "INCOMPLETE")[code])
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-age-hours", type=float)
    hours = parser.parse_args().max_age_hours
    if hours is not None and (not math.isfinite(hours) or hours <= 0):
        parser.error("--max-age-hours must be finite and positive")
    private_creation()
    return acceptance(Path(__file__).resolve().parent, hours)


if __name__ == "__main__":
    raise SystemExit(main())
