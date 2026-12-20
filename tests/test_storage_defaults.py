import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("initial", ["000", "022", "077"])
@pytest.mark.parametrize("journal", ["WAL", "DELETE"])
def test_sqlite_modes(tmp_path, initial, journal):
    program = """
import os, sqlite3, sys
from pathlib import Path
from security.storage import private_creation

os.umask(int(sys.argv[1], 8))
private_creation()
folder = Path(sys.argv[2]) / 'private'
folder.mkdir()
assert folder.stat().st_mode & 0o777 == 0o700
path = folder / 'fresh.db'
db = sqlite3.connect(path)
mode = sys.argv[3]
assert db.execute('PRAGMA journal_mode=' + mode).fetchone()[0].upper() == mode
db.execute('CREATE TABLE sample (n INTEGER)')
db.execute('INSERT INTO sample VALUES (1)')
suffixes = ['-wal', '-shm'] if mode == 'WAL' else ['-journal']
for suffix in ['', *suffixes]:
    assert Path(str(path) + suffix).stat().st_mode & 0o777 == 0o600
db.commit()
db.close()
"""
    subprocess.run(
        [sys.executable, "-c", program, initial, str(tmp_path), journal],
        cwd=ROOT, check=True,
    )


def test_standalone_defaults(tmp_path):
    shutil.copy(ROOT / "private_run.py", tmp_path)
    package = tmp_path / "security"
    package.mkdir()
    (package / "__init__.py").touch()
    shutil.copy(ROOT / "security/storage.py", package)
    (tmp_path / "sample.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "Path(sys.argv[1]).write_text('synthetic')\n"
    )
    subprocess.run(
        [sys.executable, "private_run.py", "sample.py", "sample.bak"],
        cwd=tmp_path, check=True, umask=0o022,
    )
    assert (tmp_path / "sample.bak").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("name", ["../other.py", "private_run.py", ".env"])
def test_reject_invalid_script(name):
    result = subprocess.run(
        [sys.executable, "private_run.py", name], cwd=ROOT, check=False,
        capture_output=True,
    )
    assert result.returncode != 0
    assert b"Expected a Python script" in result.stderr
