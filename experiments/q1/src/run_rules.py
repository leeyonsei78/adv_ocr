"""S1/S2/S3 adapter with an injected deterministic rule engine."""

from __future__ import annotations

from typing import Any, Callable, Iterable

from .runner_common import execute_run


def run_rules(
    units: Iterable[dict[str, Any]],
    *,
    output_dir,
    run_id: str,
    rule_engine: Callable[[str], dict[str, Any]],
    engine_id: str = "synthetic_rules",
) -> dict[str, Any]:
    def handler(unit: dict[str, Any]) -> dict[str, Any]:
        text = str(unit.get("ocr_text", unit.get("text", "")))
        return rule_engine(text)

    return execute_run(
        output_dir,
        run_id=run_id,
        units=units,
        handler=handler,
        metadata={"model_id": engine_id, "endpoint_type": "local_rule_engine"},
    )
