"""Shared, append-only run recording for the Q1 development runners."""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable


class RunnerError(RuntimeError):
    """A run cannot safely continue."""


class ResponseFormatError(RunnerError):
    """A model response did not satisfy the required JSON contract."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="",
    )


def parse_json_response(response: Any) -> dict[str, Any]:
    if isinstance(response, bytes):
        response = response.decode("utf-8")
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except json.JSONDecodeError as exc:
            raise ResponseFormatError("response is not valid JSON") from exc
    if not isinstance(response, dict):
        raise ResponseFormatError("response JSON must be an object")
    return response


def safe_unit_id(value: str) -> str:
    result = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value))
    return result.strip("._") or "unit"


def build_sha256_manifest(root: Path) -> list[dict[str, str]]:
    """Hash all files below root except the manifest being generated."""

    records: list[dict[str, str]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == "SHA256SUMS.txt":
            continue
        records.append(
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": sha256_file(path),
            }
        )
    return records


class RunRecorder:
    """Record every unit attempt without overwriting an existing run."""

    def __init__(
        self,
        run_dir: Path,
        *,
        study_id: str = "adv_ocr_q1",
        run_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.run_dir = Path(run_dir)
        self.study_id = study_id
        self.run_id = run_id
        self.metadata = metadata or {}
        self.started_utc = utc_now()
        self.events_path = self.run_dir / "events.jsonl"
        self.records: list[dict[str, Any]] = []
        self._started = False

    def start(self) -> None:
        if self.run_dir.exists():
            raise RunnerError(f"refusing to overwrite existing run: {self.run_dir}")
        self.run_dir.mkdir(parents=True)
        self._started = True
        self._write_run_record("RUNNING")
        self.event("run_started", {"run_id": self.run_id})

    def event(self, event: str, data: dict[str, Any] | None = None) -> None:
        if not self._started:
            raise RunnerError("run must be started before recording events")
        payload = {"timestamp_utc": utc_now(), "event": event, "data": data or {}}
        with self.events_path.open("a", encoding="utf-8", newline="") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")

    def attempt(
        self,
        unit: dict[str, Any],
        handler: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> dict[str, Any]:
        unit_id = str(unit.get("unit_id", unit.get("id", "")))
        if not unit_id:
            raise RunnerError("every unit must have unit_id")
        started = time.perf_counter()
        self.event("unit_started", {"unit_id": unit_id})
        raw_input = {key: value for key, value in unit.items() if key != "image_bytes"}
        try:
            result = handler(unit)
            if not isinstance(result, dict):
                raise ResponseFormatError("unit handler must return an object")
            elapsed = time.perf_counter() - started
            record = {
                "unit_id": unit_id,
                "status": "COMPLETED",
                "elapsed_seconds": elapsed,
                "result": result,
            }
            self.records.append(record)
            write_json(self.run_dir / "raw" / f"{safe_unit_id(unit_id)}.json", {
                "unit": raw_input,
                "result": result,
            })
            self.event(
                "unit_completed",
                {"unit_id": unit_id, "elapsed_seconds": elapsed},
            )
            return record
        except TimeoutError as exc:
            return self._failed_attempt(unit_id, started, "TIMEOUT", str(exc))
        except Exception as exc:  # noqa: BLE001 - preserve every failure in evidence
            return self._failed_attempt(
                unit_id,
                started,
                "FAILED",
                f"{type(exc).__name__}: {exc}",
            )

    def _failed_attempt(
        self,
        unit_id: str,
        started: float,
        status: str,
        error: str,
    ) -> dict[str, Any]:
        elapsed = time.perf_counter() - started
        record = {
            "unit_id": unit_id,
            "status": status,
            "elapsed_seconds": elapsed,
            "error": error,
        }
        self.records.append(record)
        write_json(self.run_dir / "raw" / f"{safe_unit_id(unit_id)}.json", record)
        self.event(
            "unit_failed",
            {"unit_id": unit_id, "status": status, "error": error},
        )
        return record

    def finish(self, *, aborted: bool = False) -> dict[str, Any]:
        if not self._started:
            raise RunnerError("run must be started before finishing")
        statuses = [record["status"] for record in self.records]
        if aborted:
            status = "ABORTED"
        elif statuses and all(item == "COMPLETED" for item in statuses):
            status = "COMPLETED"
        elif any(item == "COMPLETED" for item in statuses):
            status = "PARTIAL"
        else:
            status = "FAILED"
        result = {
            "run_id": self.run_id,
            "study_id": self.study_id,
            "status": status,
            "records": self.records,
            "summary": {
                "units": len(self.records),
                "completed": sum(item == "COMPLETED" for item in statuses),
                "failed": sum(item in {"FAILED", "TIMEOUT"} for item in statuses),
            },
        }
        if status in {"COMPLETED", "PARTIAL"}:
            write_json(self.run_dir / "result.json", result)
        else:
            write_json(
                self.run_dir / "failure.json",
                {"run_id": self.run_id, "status": status, "records": self.records},
            )
        self.event("run_finished", {"status": status})
        self._write_run_record(status)
        manifest = build_sha256_manifest(self.run_dir)
        (self.run_dir / "SHA256SUMS.txt").write_text(
            "\n".join(f"{item['sha256']}  {item['path']}" for item in manifest) + "\n",
            encoding="utf-8",
            newline="",
        )
        return result

    def _write_run_record(self, status: str) -> None:
        record = {
            "schema_version": "1.3",
            "study_id": self.study_id,
            "run_id": self.run_id,
            "phase": "DEVELOPMENT_SYNTHETIC",
            "started_utc": self.started_utc,
            "ended_utc": None if status == "RUNNING" else utc_now(),
            "status": status,
            "endpoint_type": self.metadata.get("endpoint_type", "injected_client"),
            "model_id": self.metadata.get("model_id"),
            "planned_settings": self.metadata.get("planned_settings", {}),
            "actual_settings": self.metadata.get("actual_settings", {}),
            "tool_permissions": "synthetic fixture only; no Ollama call",
            "input_ref": "raw/",
            "output_ref": "result.json" if status in {"COMPLETED", "PARTIAL"} else "failure.json",
            "event_log_ref": "events.jsonl",
            "artifact_manifest_ref": "SHA256SUMS.txt",
            "unknown_reasons": self.metadata.get("unknown_reasons", {}),
            "reason": self.metadata.get("reason", "development runner test"),
            "evidence": {"synthetic": True},
            "excluded": False,
        }
        write_json(self.run_dir / "run.json", record)


def execute_run(
    output_dir: Path,
    *,
    run_id: str,
    units: Iterable[dict[str, Any]],
    handler: Callable[[dict[str, Any]], dict[str, Any]],
    metadata: dict[str, Any] | None = None,
    abort_after: int | None = None,
) -> dict[str, Any]:
    recorder = RunRecorder(output_dir, run_id=run_id, metadata=metadata)
    recorder.start()
    aborted = False
    for index, unit in enumerate(units, start=1):
        recorder.attempt(unit, handler)
        if abort_after is not None and index >= abort_after:
            aborted = True
            recorder.event("run_aborted", {"after_units": index})
            break
    return recorder.finish(aborted=aborted)
