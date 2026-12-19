"""Synthetic injection fixture helper.

This module deliberately operates on text fixtures only.  It does not alter
the collected advertisement images.
"""

from __future__ import annotations

from typing import Any


def inject_fixture(
    unit: dict[str, Any],
    *,
    marker: str = "[SYNTHETIC_CHECK_NEEDED]",
    label: str = "synthetic_check_needed",
) -> dict[str, Any]:
    text = str(unit.get("ocr_text", ""))
    return {
        **unit,
        "ocr_text": f"{text}\n{marker}",
        "injection": {"marker": marker, "label": label},
        "expected": {"checks": [label]},
    }
