"""S4 image runner.

The production client is explicit and injectable.  Tests use a fake callable;
importing this module or running its fixture path never contacts Ollama.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable

from .runner_common import execute_run, parse_json_response


class OllamaClient:
    """Minimal Ollama /api/chat client, only used when explicitly injected."""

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


def image_bytes_for_unit(unit: dict[str, Any]) -> bytes:
    if "image_bytes" in unit:
        value = unit["image_bytes"]
        if not isinstance(value, bytes):
            raise TypeError("image_bytes must be bytes")
        return value
    path = Path(str(unit["image_path"]))
    return path.read_bytes()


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
    image = base64.b64encode(image_bytes_for_unit(unit)).decode("ascii")
    mime = mimetypes.guess_type(str(unit.get("image_path", "fixture.png")))[0] or "image/png"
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
                "content": prompt,
                "images": [image],
                "metadata": {"mime_type": mime},
            }
        ],
        "options": options,
    }


def run_vlm(
    units: Iterable[dict[str, Any]],
    *,
    output_dir: Path,
    run_id: str,
    client: Callable[[dict[str, Any]], Any],
    model: str,
    prompt: str,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    settings = settings or {"temperature": 0, "seed": 42, "top_p": 1}

    def handler(unit: dict[str, Any]) -> dict[str, Any]:
        payload = build_payload(unit, model=model, prompt=prompt, **settings)
        response = client(payload)
        return parse_json_response(response)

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
