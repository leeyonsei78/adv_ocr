"""Small deterministic scorer for synthetic development responses."""

from __future__ import annotations

from typing import Any, Iterable


def score_predictions(
    predictions: Iterable[dict[str, Any]],
    expected_by_unit: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    rows = []
    for row in predictions:
        unit_id = str(row["unit_id"])
        if row.get("status") != "COMPLETED":
            rows.append({"unit_id": unit_id, "status": "excluded_failure"})
            continue
        predicted = set(row.get("result", {}).get("checks", []))
        expected = set(expected_by_unit[unit_id].get("checks", []))
        rows.append({
            "unit_id": unit_id,
            "status": "scored",
            "exact_match": predicted == expected,
            "predicted": sorted(predicted),
            "expected": sorted(expected),
        })
    scored = [row for row in rows if row["status"] == "scored"]
    return {
        "rows": rows,
        "scored_units": len(scored),
        "excluded_failures": len(rows) - len(scored),
        "exact_matches": sum(row["exact_match"] for row in scored),
        "exact_match_rate": (
            sum(row["exact_match"] for row in scored) / len(scored)
            if scored
            else None
        ),
    }
