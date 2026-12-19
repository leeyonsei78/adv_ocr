from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest


SEAL = Path("experiments/q1/tools/seal.py")
SEVEN_ZIP = Path(r"C:\Program Files\7-Zip\7z.exe")
PASSWORD = "synthetic-temporary-password"


@pytest.mark.skipif(not SEVEN_ZIP.is_file(), reason="7-Zip is not installed")
def test_seal_verify_unseal_synthetic_roundtrip(tmp_path: Path) -> None:
    source = tmp_path / "labels_expert.csv"
    source.write_text("unit_id,label\nfixture_001,synthetic\n", encoding="utf-8")
    archive = tmp_path / "expert_labels.7z"

    sealed = subprocess.run(
        [sys.executable, str(SEAL), "seal", "--archive", str(archive), str(source)],
        input=f"{PASSWORD}\n{PASSWORD}\n",
        text=True,
        capture_output=True,
        check=False,
    )
    assert sealed.returncode == 0, sealed.stderr
    assert PASSWORD not in sealed.stdout + sealed.stderr

    verified = subprocess.run(
        [sys.executable, str(SEAL), "verify", "--archive", str(archive)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert verified.returncode == 0, verified.stderr
    assert PASSWORD not in verified.stdout + verified.stderr
    record = json.loads(verified.stdout)
    assert record["verified"] is True

    preflight = tmp_path / "preflight.json"
    preflight.write_text(
        json.dumps(
            {
                "preregistration_tag": True,
                "sealed_commit_ancestor": True,
                "run_list_committed": True,
                "paul_labels_after_tag_before_runs": True,
                "working_tree_clean": True,
                "sha256_matches": True,
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "unsealed"
    unsealed = subprocess.run(
        [
            sys.executable,
            str(SEAL),
            "unseal",
            "--archive",
            str(archive),
            "--output-dir",
            str(output),
            "--preflight",
            str(preflight),
        ],
        input=f"{PASSWORD}\n{PASSWORD}\n",
        text=True,
        capture_output=True,
        check=False,
    )
    assert unsealed.returncode == 0, unsealed.stderr
    assert PASSWORD not in unsealed.stdout + unsealed.stderr
    assert (output / "labels_expert.csv").is_file()
    assert (output / "unseal_log.json").is_file()


@pytest.mark.skipif(not SEVEN_ZIP.is_file(), reason="7-Zip is not installed")
def test_unseal_preflight_failure_happens_before_password_prompt(tmp_path: Path) -> None:
    source = tmp_path / "fixture.txt"
    source.write_text("synthetic", encoding="utf-8")
    archive = tmp_path / "fixture.7z"
    sealed = subprocess.run(
        [sys.executable, str(SEAL), "seal", "--archive", str(archive), str(source)],
        input=f"{PASSWORD}\n{PASSWORD}\n",
        text=True,
        capture_output=True,
        check=False,
    )
    assert sealed.returncode == 0, sealed.stderr
    preflight = tmp_path / "bad_preflight.json"
    preflight.write_text(
        json.dumps({"preregistration_tag": False}),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            sys.executable,
            str(SEAL),
            "unseal",
            "--archive",
            str(archive),
            "--output-dir",
            str(tmp_path / "blocked"),
            "--preflight",
            str(preflight),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert "unseal preflight failed" in result.stderr
    assert PASSWORD not in result.stdout + result.stderr
