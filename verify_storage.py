"""Inspect storage metadata without opening SQLite or printing file contents."""
import argparse
import os
import stat
import subprocess
from pathlib import Path

DATABASES = ("argus.db", "argus_queue.db")
SIDE = ("-wal", "-shm", "-journal")


def audit(root, backup=None):
    root = root.resolve()
    issues = []
    files = []
    checks = []

    def inspect(path, label, directory=False, optional=False):
        try:
            info = path.lstat()
        except FileNotFoundError:
            if not optional:
                issues.append(f"INCOMPLETE {label}: missing")
            return False
        except OSError:
            issues.append(f"INCOMPLETE {label}: cannot inspect")
            return False
        valid = stat.S_ISDIR if directory else stat.S_ISREG
        if not valid(info.st_mode):
            issues.append(f"REVIEW {label}: symlink or unexpected type")
            return False
        if info.st_uid != os.getuid():
            issues.append(f"REVIEW {label}: unexpected owner")
        mode = stat.S_IMODE(info.st_mode)
        allowed = (0o700,) if directory else (0o400, 0o600)
        if mode not in allowed or (label in DATABASES and mode != 0o600):
            issues.append(f"REVIEW {label}: mode {mode:04o}")
        if not directory:
            if info.st_nlink != 1:
                issues.append(f"REVIEW {label}: multiple hard links")
            files.append(path)
        return True

    if root.stat().st_mode & 0o022:
        issues.append("REVIEW project directory: group or other write permission")
    for name in DATABASES:
        for suffix in ("", *SIDE):
            path = root / (name + suffix)
            inspect(path, path.name, optional=bool(suffix))
            checks.append((path, path.name))

    if backup is None:
        backup = root / "backups"
    backup = Path(os.path.abspath(backup))
    if backup == root or backup.resolve() != backup:
        issues.append("INCOMPLETE backup directory: project root or linked path")
    elif inspect(backup, "backup directory", directory=True):
        pending = [backup]
        count = 0
        while pending:
            try:
                entries = list(pending.pop().iterdir())
            except OSError:
                issues.append("INCOMPLETE backup directory: unreadable")
                continue
            for entry in entries:
                try:
                    directory = stat.S_ISDIR(entry.lstat().st_mode)
                except OSError:
                    issues.append("INCOMPLETE backup entry: unavailable")
                    continue
                if inspect(entry, "backup entry", directory):
                    if directory:
                        pending.append(entry)
                    else:
                        count += 1
                        if entry.is_relative_to(root):
                            checks.append((entry, "backup file"))
        if count == 0:
            issues.append("INCOMPLETE backup directory: no regular files")

    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, timeout=10, check=False
        )

    try:
        index = git("ls-files", "-z")
        if index.returncode:
            raise OSError
        tracked = set(index.stdout.split(b"\0"))
        for path, label in checks:
            relative = str(path.relative_to(root))
            if os.fsencode(relative) in tracked:
                issues.append(f"REVIEW {label}: tracked by Git")
            result = git("check-ignore", "--no-index", "-q", "--", relative)
            if result.returncode == 1:
                issues.append(f"REVIEW {label}: no Git ignore rule")
            elif result.returncode:
                raise OSError
    except (OSError, subprocess.TimeoutExpired):
        issues.append("INCOMPLETE Git checks")
    return len(files), sorted(set(issues))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backup-dir", type=Path)
    args = parser.parse_args()
    count, issues = audit(Path(__file__).parent, args.backup_dir)
    print(f"Inspected {count} regular files.")
    for issue in issues:
        print(issue)
    if not issues:
        print("PASS: storage metadata and project Git checks.")
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
