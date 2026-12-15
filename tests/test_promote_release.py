import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import promote_release


@pytest.mark.parametrize("matches_checksum", [False, True])
def test_checksum_check_preserves_active_release(tmp_path, matches_checksum):
    active = tmp_path / "active.json"
    previous = b'{"release_id": "previous-release"}\n'
    active.write_bytes(previous)
    manifest = tmp_path / "release.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "release_id": "candidate-release",
                "status": "staged",
                "index_bundle": {},
                "index_bundle_sha256": "0" * 64,
            }
        ),
        encoding="utf-8",
    )
    expected = hashlib.sha256(manifest.read_bytes()).hexdigest()
    if not matches_checksum:
        expected = ("0" if expected[0] != "0" else "1") + expected[1:]

    script = Path(__file__).resolve().parents[1] / "scripts" / "promote_release.py"
    result = subprocess.run(
        [
            sys.executable,
            str(script),
            "--check-only",
            "--manifest",
            str(manifest),
            "--expected-sha256",
            expected,
        ],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(script.parents[1] / "src")},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    if matches_checksum:
        assert result.returncode == 0, result.stderr
        assert f"checksum verified: {expected}" in result.stdout
    else:
        assert result.returncode == 2
        assert "Staging manifest checksum mismatch" in result.stderr
    assert active.read_bytes() == previous


@pytest.mark.parametrize(
    ("scenario", "error"),
    [
        ("failed_gate", "Quality gate did not pass"),
        ("missing_approval", "Explicit approval is required"),
        ("wrong_release", "Quality report differs from staged release: index_version"),
        (
            "wrong_approval",
            "Approval differs from the staged manifest or quality report",
        ),
        ("approved", None),
    ],
)
@pytest.mark.parametrize("activate", [False, True])
def test_release_review(tmp_path, monkeypatch, capsys, scenario, error, activate):
    monkeypatch.setattr(
        promote_release, "resolve_release", lambda entry: ({}, {}, None)
    )
    monkeypatch.setattr(promote_release, "verify_bundle", lambda bundle, **paths: None)
    monkeypatch.chdir(tmp_path)
    old_entry = {
        "release_id": "previous-release",
        "manifest_path": "old.json",
        "manifest_sha256": "0" * 64,
    }
    pointer = Path("active.json")
    previous = json.dumps(
        {"schema_version": 1, "active": old_entry, "previous": None}
    ).encode()
    pointer.write_bytes(previous)
    index_fields = {
        "model_revision": "model",
        "index_version": "index",
        "index_type": "local_parquet",
        "chunker_version": "chunker",
    }
    manifest = {
        "schema_version": 1,
        "release_id": "candidate",
        "status": "staged",
        "index_bundle": {**index_fields, "chunks_sha256": "corpus"},
    }
    report = {
        "schema_version": 1,
        "release_id": "candidate",
        "evaluation_split": "val",
        "quality_gate": "FAIL" if scenario == "failed_gate" else "PASS",
        "model_index_check": "PASS",
        "corpus_sha256": "corpus",
        **index_fields,
    }
    if scenario == "wrong_release":
        report["index_version"] = "other-index"
    manifest_bytes = json.dumps(manifest).encode()
    report_bytes = json.dumps(report).encode()
    Path("release.json").write_bytes(manifest_bytes)
    Path("quality.json").write_bytes(report_bytes)
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    approval = {
        "schema_version": 1,
        "decision": "approved",
        "approved_by": "Example Reviewer",
        "release_manifest_sha256": manifest_sha,
        "quality_report_sha256": (
            "0" * 64
            if scenario == "wrong_approval"
            else hashlib.sha256(report_bytes).hexdigest()
        ),
    }
    Path("approval.json").write_text(json.dumps(approval), encoding="utf-8")
    argv = [
        "promote_release",
        "--manifest",
        "release.json",
        "--expected-sha256",
        manifest_sha,
        "--quality-report",
        "quality.json",
    ]
    argv.extend(["--activate-pointer", str(pointer)] if activate else ["--check-only"])
    if scenario != "missing_approval":
        argv.extend(["--approval", "approval.json"])
    monkeypatch.setattr(sys, "argv", argv)

    if error is None:
        promote_release.main()
        assert "Quality gate and explicit approval verified" in capsys.readouterr().out
    else:
        with pytest.raises(SystemExit) as caught:
            promote_release.main()
        assert caught.value.code == 2
        assert error in capsys.readouterr().err
    if activate and error is None:
        result = json.loads(pointer.read_bytes())
        assert result["active"] == {
            "release_id": "candidate",
            "manifest_path": str(tmp_path / "release.json"),
            "manifest_sha256": manifest_sha,
        }
        assert result["previous"] == old_entry
        activated = pointer.read_bytes()
        promote_release.main()
        assert pointer.read_bytes() == activated
    else:
        assert pointer.read_bytes() == previous
    assert not Path("active.json.lock").exists()


def test_failed_pointer_replace_preserves_active(tmp_path, monkeypatch):
    monkeypatch.setattr(
        promote_release, "resolve_release", lambda entry: ({}, {}, None)
    )
    monkeypatch.setattr(promote_release, "verify_bundle", lambda bundle, **paths: None)
    pointer = tmp_path / "active.json"
    previous = b'{"schema_version": 1, "active": {"release_id": "old"}}'
    pointer.write_bytes(previous)

    def fail_replace(source, target):
        assert source.parent == target.parent
        raise OSError("replace failed")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError, match="replace failed"):
        promote_release.activate(pointer, {"release_id": "candidate"})
    assert pointer.read_bytes() == previous
    assert list(tmp_path.iterdir()) == [pointer]
