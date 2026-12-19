"""S6 OCR-text-only runner."""

from __future__ import annotations

import json
import urllib.request
from typing import Any, Callable, Iterable

from .runner_common import execute_run, parse_json_response


def build_payload(
    unit: dict[str, Any],
    *,
    model: str,
    prompt: str,
    temperature: float = 0,
    seed: int = 42,
    top_p: float = 1,
    num_ctx: int | None = None,
) -> dict[str, Any]:
    if "image_bytes" in unit or "image_path" in unit:
        raise ValueError("S6 input must not contain image data")
    if "ocr_text" not in unit:
        raise ValueError("S6 input requires frozen ocr_text")
    options: dict[str, Any] = {
        "temperature": temperature,
        "seed": seed,
        "top_p": top_p,
    }
    if num_ctx is not None:
        options["num_ctx"] = num_ctx
    return {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {
                "role": "user",
                "content": f"{prompt}\n\n[OCR_TEXT]\n{unit['ocr_text']}",
            }
        ],
        "options": options,
    }


class OllamaTextClient:
    def __init__(self, endpoint: str, timeout_seconds: float = 120.0) -> None:
        self.endpoint = endpoint.rstrip("/") + "/api/chat"
        self.timeout_seconds = timeout_seconds

    def __call__(self, payload: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
            body = json.loads(response.read().decode("utf-8"))
        message = body.get("message", body)
        content = message.get("content", message) if isinstance(message, dict) else message
        return parse_json_response(content)


def run_llm_text(
    units: Iterable[dict[str, Any]],
    *,
    output_dir,
    run_id: str,
    client: Callable[[dict[str, Any]], Any],
    model: str,
    prompt: str,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    settings = settings or {"temperature": 0, "seed": 42, "top_p": 1}

    def handler(unit: dict[str, Any]) -> dict[str, Any]:
        payload = build_payload(unit, model=model, prompt=prompt, **settings)
        return parse_json_response(client(payload))

    return execute_run(
        output_dir,
        run_id=run_id,
        units=units,
        handler=handler,
        metadata={
            "model_id": model,
            "endpoint_type": "injected_client",
            "actual_settings": settings,
        },
    )
