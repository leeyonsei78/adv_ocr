"""Pre-declared, simple union combiner for development fixtures."""

from __future__ import annotations

from typing import Any


def combine_predictions(
    rule_prediction: dict[str, Any],
    model_prediction: dict[str, Any],
    *,
    mode: str = "union",
) -> dict[str, Any]:
    if mode != "union":
        raise ValueError("only the pre-declared union mode is implemented")
    rule_checks = set(rule_prediction.get("checks", []))
    model_checks = set(model_prediction.get("checks", []))
    checks = sorted(rule_checks | model_checks)
    return {
        "checks": checks,
        "decision": "check_needed" if checks else "pass",
        "combination_mode": mode,
    }
