import plistlib

import pytest

import verify_isolation as vi


@pytest.mark.parametrize("module", ["api", "api_client"])
def test_fresh_probe(tmp_path, module, capsys):
    (tmp_path / f"{module}.py").write_text(
        "import os\nprint('secret-marker')\nos.environ['ARGUS_REPORTING_KEY']='secret-marker'\n"
    )
    assert vi.probe(tmp_path, module, {"DISCORD_TOKEN": "secret-marker"}) == {
        "ARGUS_REPORTING_KEY"
    }
    assert "secret-marker" not in str(capsys.readouterr())


def test_failed_import_redacted(tmp_path, capsys):
    (tmp_path / "api.py").write_text("raise RuntimeError('secret-marker')")
    with pytest.raises(ValueError):
        vi.probe(tmp_path, "api", {})
    assert "secret-marker" not in str(capsys.readouterr())


@pytest.mark.parametrize("case,code", [
    ("clean", 0), ("token", 1), ("shell", 1), ("plist", 1),
    ("args", 1), ("missing", 2), ("bad", 2),
])
def test_summary(tmp_path, monkeypatch, capsys, case, code):
    def fake_probe(root, module, environment):
        return {"DISCORD_TOKEN"} if module == "api" and case == "token" else set()

    monkeypatch.setattr(vi, "probe", fake_probe)
    for label in ("api", "bot"):
        path = tmp_path / f"com.argus.{label}.plist"
        if case == "missing":
            continue
        data = {}
        if case == "plist":
            data["EnvironmentVariables"] = {"DISCORD_TOKEN": "secret-marker"}
        if case == "args":
            data["ProgramArguments"] = ["ARGUS_API_KEY=secret-marker"]
        path.write_bytes(b"bad" if case == "bad" else plistlib.dumps(data))
    env = {"DISCORD_TOKEN": "secret-marker"} if case == "shell" else {}
    assert vi.report(tmp_path, tmp_path, env) == code
    assert "secret-marker" not in str(capsys.readouterr())
