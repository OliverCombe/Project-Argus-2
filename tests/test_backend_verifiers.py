import os
import weakref
from pathlib import Path

import pytest

from security.authentication import AuthenticationError, CredentialAuthenticator
from security.credentials import CREDENTIAL_VARIABLES, CredentialStore
from security.models import CredentialRole
from verify_isolation import probe


@pytest.fixture
def keys():
    return {name: str(i) * 64 for i, name in enumerate(CREDENTIAL_VARIABLES.values(), 1)}


def test_store_released(keys):
    store = CredentialStore(keys)
    ref = weakref.ref(store)
    auth = CredentialAuthenticator(store)
    del store
    assert ref() is None
    assert all(len(value) == 32 for value in auth._digests.values())


@pytest.mark.parametrize("role", list(CredentialRole))
def test_verifier_is_not_a_credential(keys, role):
    auth = CredentialAuthenticator(CredentialStore(keys))
    with pytest.raises(AuthenticationError):
        auth.authenticate(auth._digests[role].hex())
    assert auth.authenticate(keys[CREDENTIAL_VARIABLES[role]]).role is role


@pytest.mark.parametrize("module", ["api", "api_client"])
def test_no_secret_exports(module, tmp_path, keys):
    import shutil

    root = Path(__file__).resolve().parents[1]
    for name in ("api.py", "config.py", "api_client.py", "maintenance.py"):
        shutil.copy(root / name, tmp_path)
    for name in ("security", "ontology"):
        shutil.copytree(root / name, tmp_path / name, ignore=shutil.ignore_patterns(
            "__pycache__", "*.db", "*.sqlite", ".env"
        ))
    (tmp_path / ".env").write_text("".join(f"{k}={v}\n" for k, v in keys.items()))
    assert not probe(tmp_path, module, os.environ)
