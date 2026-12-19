"""Verify the anonymous Q1 manifest and SHA-256 overlap without visual access."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    required = {"ad_id", "split", "sha256"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("manifest must contain ad_id, split, and sha256")
    if len({row["ad_id"] for row in rows}) != len(rows):
        raise ValueError("duplicate ad_id in anonymous manifest")
    if len({row["sha256"] for row in rows}) != len(rows):
        raise ValueError("duplicate SHA-256 in anonymous manifest")
    return rows


def read_corpus_hashes(path: Path) -> set[str]:
    hashes: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        digest, relative = line.split(maxsplit=1)
        if relative.startswith(("official/", "sns_ga/")):
            hashes.add(digest)
    return hashes


def verify(
    manifest_path: Path,
    *,
    image_root: Path | None = None,
    corpus_manifest: Path | None = None,
) -> dict[str, Any]:
    rows = read_manifest(manifest_path)
    result: dict[str, Any] = {
        "manifest_records": len(rows),
        "split_counts": {
            split: sum(row["split"] == split for row in rows)
            for split in sorted({row["split"] for row in rows})
        },
        "image_hash_matches": None,
        "missing_images": [],
        "hash_mismatches": [],
        "corpus_overlap_count": None,
        "test_overlap_ids": [],
    }
    if image_root is not None:
        for row in rows:
            path = image_root / f"{row['ad_id']}.png"
            if not path.is_file():
                result["missing_images"].append(row["ad_id"])
                continue
            actual = sha256(path)
            if actual != row["sha256"]:
                result["hash_mismatches"].append(row["ad_id"])
        result["image_hash_matches"] = (
            len(rows) - len(result["missing_images"]) - len(result["hash_mismatches"])
        )
    if corpus_manifest is not None:
        corpus = read_corpus_hashes(corpus_manifest)
        overlap = [row for row in rows if row["sha256"] in corpus]
        result["corpus_overlap_count"] = len(overlap)
        result["test_overlap_ids"] = [
            row["ad_id"] for row in overlap if row["split"] == "test"
        ]
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--image-root", type=Path)
    parser.add_argument("--corpus-manifest", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            verify(
                args.manifest,
                image_root=args.image_root,
                corpus_manifest=args.corpus_manifest,
            ),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
