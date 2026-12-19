# -*- coding: utf-8 -*-
"""corpus_expand_20261219 — metadata.jsonl / manifest.sha256 생성·검증 (2026-12-19).

- official_sources.json + sns_ga_sources.json 을 합쳐 이미지 1장당 1줄인 metadata.jsonl 을 쓴다.
- 각 레코드의 파일 존재·SHA-256·해상도·최소 크기(가로·세로 200px)를 다시 계산해 대조한다.
- 기존 49건 SHA-256 및 신규 내부 중복(SHA-256·URL)을 확인한다.
- manifest.sha256 은 `sha256sum -c` 형식의 체크섬 목록(이미지 원본 + 메타·스크립트).
  이미지 원본은 저작권·비공개 보관 원칙으로 커밋하지 않으므로(.gitignore),
  저장소만 받은 곳에서는 이미지 줄이 "No such file" 로 나오고 메타데이터 줄만 통과한다.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
PREFIX = "experiments/corpus_expand_20261219/"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    excl = json.loads((HERE / "existing_49_exclusions.json").read_text(encoding="utf-8"))
    excl_sha = set(excl["sha256"])

    records: list[dict] = []
    for name in ("official_sources.json", "sns_ga_sources.json"):
        records += json.loads((HERE / name).read_text(encoding="utf-8"))

    # 레코드 필드 정규화
    for r in records:
        if not r["file"].startswith(PREFIX):
            r["file"] = PREFIX + r["file"].split("experiments/corpus_expand_20261219/")[-1]
        r["resolution"] = f"{r['width']}x{r['height']}"

    errors: list[str] = []
    seen_sha: dict[str, str] = {}
    seen_url: dict[str, str] = {}
    for r in records:
        rel = r["file"][len(PREFIX):]
        p = HERE / rel
        if not p.exists():
            errors.append(f"missing file {rel}")
            continue
        actual = sha256_file(p)
        if actual != r["sha256"]:
            errors.append(f"sha mismatch {r['id']}: {actual} != {r['sha256']}")
        if r["sha256"] in excl_sha:
            errors.append(f"duplicate with existing 49 sha {r['id']}")
        if r["sha256"] in seen_sha:
            errors.append(f"internal duplicate sha {r['id']} == {seen_sha[r['sha256']]}")
        seen_sha[r["sha256"]] = r["id"]
        if r.get("image_url"):
            if r["image_url"] in seen_url:
                errors.append(f"internal duplicate url {r['id']} == {seen_url[r['image_url']]}")
            seen_url[r["image_url"]] = r["id"]
        try:
            im = Image.open(p)
            im.load()
            if (im.width, im.height) != (r["width"], r["height"]):
                errors.append(f"dims mismatch {r['id']}: {(im.width, im.height)} != {(r['width'], r['height'])}")
            if min(im.width, im.height) < 200:
                errors.append(f"too small {r['id']}: {im.size}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"decode fail {r['id']}: {e}")

    if errors:
        print("VALIDATION ERRORS:", file=sys.stderr)
        for e in errors:
            print("  -", e, file=sys.stderr)
        return 1

    # metadata.jsonl (이미지 1장 = 1줄)
    with (HERE / "metadata.jsonl").open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # manifest.sha256 (sha256sum -c 형식)
    files: list[Path] = []
    for sub in ("official", "sns_ga"):
        files += sorted((HERE / sub).glob("*"))
    files += [
        HERE / "metadata.jsonl",
        HERE / "official_sources.json",
        HERE / "sns_ga_sources.json",
        HERE / "rule_v2_offline_check.json",
        HERE / "existing_49_exclusions.json",
        HERE / "collect_official.py",
        HERE / "collect_sns_ga.py",
        HERE / "verify_rule_v2_offline.py",
        HERE / "build_manifest.py",
    ]
    if (HERE / "README.md").exists():
        files.append(HERE / "README.md")
    lines = [
        "# corpus_expand_20261219 SHA-256 체크섬 (2026-12-19)",
        "# official/, sns_ga/ 이미지 원본은 저작권·비공개 보관 원칙으로 커밋하지 않는다(.gitignore).",
        "# 이미지 원본은 연구 PC의 같은 폴더에 있을 때만 검증된다:",
        "#   cd experiments/corpus_expand_20261219 && sha256sum -c manifest.sha256",
        "# 저장소만 받은 곳에서 메타데이터만 검증하려면:",
        "#   grep -v -E '  (official|sns_ga)/' manifest.sha256 | sha256sum -c -",
        "",
    ]
    for p in files:
        rel = p.relative_to(HERE).as_posix()
        lines.append(f"{sha256_file(p)}  {rel}")
    (HERE / "manifest.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 요약
    g = Counter(r["group"] for r in records)
    comp = Counter(r.get("company") or "SNS·GA" for r in records)
    print("TOTAL", len(records), dict(g))
    print("by company/channel:", dict(comp))
    print("official by company:", dict(Counter(r["company"] for r in records if r["group"] == "official")))
    print("sns by keyword:", dict(Counter(r.get("keyword") for r in records if r["group"] == "sns_ga")))
    print("dimensions min:", min(min(r["width"], r["height"]) for r in records))
    print("unique sha:", len(seen_sha), "unique image_url:", len(seen_url))
    print("validation errors: 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
