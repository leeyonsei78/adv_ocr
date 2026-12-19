"""Reject common private-source leaks in files intended for the repository."""

from __future__ import annotations

import re
from pathlib import Path


PRIVATE_NAME_RE = re.compile(r"(sources_private|insurer_codes_private|failures_private)", re.I)
URL_RE = re.compile(r"https?://", re.I)


def find_leaks(paths: list[Path]) -> list[str]:
    leaks: list[str] = []
    for path in paths:
        if PRIVATE_NAME_RE.search(path.name):
            leaks.append(f"{path}:private filename")
            continue
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if URL_RE.search(text):
            leaks.append(f"{path}:url")
    return leaks


def assert_anonymized(paths: list[Path]) -> None:
    leaks = find_leaks(paths)
    if leaks:
        raise AssertionError("\n".join(leaks))
