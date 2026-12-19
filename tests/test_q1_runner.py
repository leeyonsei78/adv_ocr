from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.q1.src.combine import combine_predictions
from experiments.q1.src.inject import inject_fixture
from experiments.q1.src.run_llm_text import build_payload as build_text_payload
from experiments.q1.src.run_llm_text import run_llm_text
from experiments.q1.src.run_vlm import build_payload as build_vlm_payload
from experiments.q1.src.run_vlm import run_vlm
from experiments.q1.src.runner_common import execute_run
from experiments.q1.src.score import score_predictions


def test_vlm_normal_fixture_never_needs_ollama(tmp_path: Path) -> None:
    seen = []

    def fake_response(payload):
        seen.append(payload)
        return {"checks": []}

    units = [
        {"unit_id": "fixture_001", "image_bytes": b"synthetic-image"},
        {"unit_id": "fixture_002", "image_bytes": b"synthetic-image-2"},
    ]
    result = run_vlm(
        units,
        output_dir=tmp_path / "vlm",
        run_id="synthetic_vlm_normal",
        client=fake_response,
        model="fake-vlm",
        prompt="return JSON",
    )

    assert result["status"] == "COMPLETED"
    assert len(seen) == 2
    assert all(payload["messages"][0]["images"] for payload in seen)
    assert (tmp_path / "vlm" / "result.json").is_file()
    assert (tmp_path / "vlm" / "SHA256SUMS.txt").is_file()


def test_text_runner_has_no_image_input(tmp_path: Path) -> None:
    seen = []

    def fake_response(payload):
        seen.append(payload)
        return '{"checks": ["CB-01"]}'

    result = run_llm_text(
        [{"unit_id": "fixture_001", "ocr_text": "synthetic OCR"}],
        output_dir=tmp_path / "text",
        run_id="synthetic_text_normal",
        client=fake_response,
        model="fake-text",
        prompt="return JSON",
    )

    assert result["status"] == "COMPLETED"
    assert "images" not in seen[0]["messages"][0]
    assert "synthetic OCR" in seen[0]["messages"][0]["content"]
    with pytest.raises(ValueError, match="must not contain image"):
        build_text_payload(
            {"unit_id": "bad", "ocr_text": "x", "image_path": "x.png"},
            model="fake",
            prompt="x",
        )


def test_failure_partial_timeout_and_abort_are_preserved(tmp_path: Path) -> None:
    def handler(unit):
        if unit["unit_id"] == "timeout":
            raise TimeoutError("synthetic timeout")
        if unit["unit_id"] == "error":
            raise ValueError("synthetic model error")
        return {"checks": []}

    partial = execute_run(
        tmp_path / "partial",
        run_id="synthetic_partial",
        units=[
            {"unit_id": "ok"},
            {"unit_id": "timeout"},
            {"unit_id": "error"},
        ],
        handler=handler,
    )
    assert partial["status"] == "PARTIAL"
    assert partial["summary"]["completed"] == 1
    assert partial["summary"]["failed"] == 2
    assert (tmp_path / "partial" / "result.json").is_file()
    assert "TIMEOUT" in (tmp_path / "partial" / "raw" / "timeout.json").read_text()

    aborted = execute_run(
        tmp_path / "aborted",
        run_id="synthetic_aborted",
        units=[{"unit_id": "first"}, {"unit_id": "second"}],
        handler=lambda unit: {"checks": []},
        abort_after=1,
    )
    assert aborted["status"] == "ABORTED"
    assert (tmp_path / "aborted" / "failure.json").is_file()


def test_invalid_json_is_failed_not_success(tmp_path: Path) -> None:
    result = run_vlm(
        [{"unit_id": "bad", "image_bytes": b"x"}],
        output_dir=tmp_path / "invalid",
        run_id="synthetic_invalid_json",
        client=lambda payload: "not-json",
        model="fake",
        prompt="x",
    )
    assert result["status"] == "FAILED"
    assert "ResponseFormatError" in (
        tmp_path / "invalid" / "failure.json"
    ).read_text(encoding="utf-8")


def test_injection_combiner_and_scorer_are_deterministic() -> None:
    injected = inject_fixture({"unit_id": "fixture", "ocr_text": "base"})
    combined = combine_predictions(
        {"checks": ["A"]},
        injected["expected"],
    )
    assert combined["checks"] == ["A", "synthetic_check_needed"]
    scored = score_predictions(
        [
            {
                "unit_id": "fixture",
                "status": "COMPLETED",
                "result": combined,
            },
            {"unit_id": "failed", "status": "FAILED"},
        ],
        {
            "fixture": {"checks": ["A", "synthetic_check_needed"]},
            "failed": {"checks": []},
        },
    )
    assert scored["exact_matches"] == 1
    assert scored["excluded_failures"] == 1


def test_payload_has_locked_generation_settings() -> None:
    payload = build_vlm_payload(
        {"unit_id": "fixture", "image_bytes": b"x"},
        model="fake",
        prompt="x",
    )
    assert payload["options"] == {"temperature": 0, "seed": 42, "top_p": 1}
    assert payload["format"] == "json"
