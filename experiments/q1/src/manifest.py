"""Run artifact SHA-256 manifest helper."""

from __future__ import annotations

from pathlib import Path

from .runner_common import build_sha256_manifest, write_json


def write_manifest(run_dir: Path) -> list[dict[str, str]]:
    records = build_sha256_manifest(Path(run_dir))
    write_json(Path(run_dir) / "artifact_manifest.json", records)
    return records
