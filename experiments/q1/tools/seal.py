"""Seal and verify expert-label archives without handling passwords.

7-Zip receives ``-p`` without a value, so it prompts directly.  The password
is never a command-line argument, Python value, log field, or output field.
The unseal command is intentionally guarded by an explicit preflight JSON
whose booleans must all be true.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_7Z = Path(r"C:\Program Files\7-Zip\7z.exe")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record_path(archive: Path) -> Path:
    return archive.with_name(archive.name + ".sha256.json")


def archive_record(archive: Path) -> dict[str, Any]:
    return {
        "archive": archive.name,
        "sha256": sha256_file(archive),
        "bytes": archive.stat().st_size,
    }


def seven_zip(path: Path | None = None) -> Path:
    executable = path or DEFAULT_7Z
    if not executable.is_file():
        raise RuntimeError(f"7-Zip executable not found: {executable}")
    return executable


def run_7z(args: list[str], *, executable: Path | None = None) -> None:
    command = [str(seven_zip(executable)), *args]
    # No capture: 7-Zip itself owns the password prompt.  The password is not
    # present in command, environment, Python arguments, or recorded output.
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"7-Zip failed with exit code {completed.returncode}")


def seal(
    archive: Path,
    inputs: list[Path],
    *,
    executable: Path | None = None,
) -> dict[str, Any]:
    if archive.exists():
        raise FileExistsError(f"refusing to overwrite archive: {archive}")
    if not inputs:
        raise ValueError("at least one input is required")
    missing = [str(path) for path in inputs if not path.is_file()]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    archive.parent.mkdir(parents=True, exist_ok=True)
    run_7z(
        ["a", "-t7z", "-mhe=on", "-p", str(archive), *(str(path) for path in inputs)],
        executable=executable,
    )
    record = archive_record(archive)
    record_path(archive).write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="",
    )
    return record


def verify(archive: Path, expected_record: Path | None = None) -> dict[str, Any]:
    if not archive.is_file():
        raise FileNotFoundError(archive)
    record_file = expected_record or record_path(archive)
    expected = json.loads(record_file.read_text(encoding="utf-8"))
    actual = archive_record(archive)
    if expected.get("sha256") != actual["sha256"] or expected.get("bytes") != actual["bytes"]:
        raise RuntimeError("archive SHA-256 or byte count does not match record")
    return {"verified": True, **actual}


def preflight(preflight_file: Path) -> dict[str, Any]:
    data = json.loads(preflight_file.read_text(encoding="utf-8"))
    required = [
        "preregistration_tag",
        "sealed_commit_ancestor",
        "run_list_committed",
        "paul_labels_after_tag_before_runs",
        "working_tree_clean",
        "sha256_matches",
    ]
    missing = [key for key in required if data.get(key) is not True]
    if missing:
        raise RuntimeError("unseal preflight failed: " + ", ".join(missing))
    return {"passed": True, "checks": required}


def unseal(
    archive: Path,
    output_dir: Path,
    *,
    preflight_file: Path,
    executable: Path | None = None,
) -> dict[str, Any]:
    verified = verify(archive)
    checks = preflight(preflight_file)
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"refusing to overwrite output directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    run_7z(
        # For extraction, omitting -p makes 7-Zip prompt for the password.
        # Supplying a bare -p is interpreted differently by 7-Zip x.
        ["x", "-y", str(archive), f"-o{output_dir}"],
        executable=executable,
    )
    result = {
        "archive": archive.name,
        "archive_sha256": verified["sha256"],
        "unsealed_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "preflight": checks,
        "output_dir": str(output_dir),
    }
    (output_dir / "unseal_log.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="",
    )
    return result


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description="Q1 7-Zip sealing helper")
    sub = root.add_subparsers(dest="command", required=True)
    seal_parser = sub.add_parser("seal")
    seal_parser.add_argument("--archive", type=Path, required=True)
    seal_parser.add_argument("inputs", type=Path, nargs="+")
    verify_parser = sub.add_parser("verify")
    verify_parser.add_argument("--archive", type=Path, required=True)
    verify_parser.add_argument("--record", type=Path)
    unseal_parser = sub.add_parser("unseal")
    unseal_parser.add_argument("--archive", type=Path, required=True)
    unseal_parser.add_argument("--output-dir", type=Path, required=True)
    unseal_parser.add_argument("--preflight", type=Path, required=True)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "seal":
            result = seal(args.archive, args.inputs)
        elif args.command == "verify":
            result = verify(args.archive, args.record)
        else:
            result = unseal(
                args.archive,
                args.output_dir,
                preflight_file=args.preflight,
            )
    except (FileNotFoundError, FileExistsError, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
