# -*- coding: utf-8 -*-
"""규칙 v2 (`config/rules.yaml` sha12 b126a60ce67a) 오프라인 실행 확인 (2026-12-19).

- API 키 없이 로컬 OCR(rapidocr_onnxruntime + 로컬 한국어 PP-OCRv5 모델)과
  `adreview.checks.check_file` 규칙 검사만으로 동작하는지 새 표본 5장에서 확인한다.
- 이 서버에는 paddlepaddle의 libgomp.so.1 이 없어 `--engine paddle` 은 불러오지 못하고
  tesseract 바이너리도 설치돼 있지 않다. `adreview` 밖의 로컬 OCR(rapidocr)로 텍스트 블록을
  만든 뒤 규칙 v2 를 그대로 돌리는 방식(직전 `adv_ocr_illegal_pilot/run_illegal_pilot.py` 와 동일)을 썼다.
- 개인정보(전화번호)가 결과 파일에 남지 않도록 matched_text 는 저장하지 않고 규칙 ID·건수만 남긴다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from adreview.checks import check_file, load_yaml          # noqa: E402
from adreview.models import AdPage, TextBlock              # noqa: E402
from adreview.ocr import load_bgr, merge_blocks, sort_reading_order  # noqa: E402

SAMPLES = [
    ("meritz_01", "official/meritz_01.png", []),
    ("hanwha_05", "official/hanwha_05.png", []),
    ("db_01", "official/db_01.png", []),
    ("sns_001", "sns_ga/sns_001.jpg", []),
    ("sns_021", "sns_ga/sns_021.png", []),
]


class RapidOCREngine:
    name = "rapidocr_onnxruntime"

    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR
        cache = Path.home() / ".cache" / "adv_ocr_ko"
        rec = str(cache / "korean_PP-OCRv5_mobile_rec.onnx")
        keys = str(cache / "korean_dict.txt")
        self._ocr = RapidOCR(rec_model_path=rec, rec_keys_path=keys)

    def recognize(self, image_path: str) -> list:
        img = load_bgr(image_path)
        H, W = img.shape[:2]

        def run(mat, scale, variant):
            res, _ = self._ocr(mat)
            blocks = []
            for item in (res or []):
                box, text, conf = item[0], str(item[1]), float(item[2])
                xs, ys = [p[0] for p in box], [p[1] for p in box]
                x0, x1 = min(xs) / scale, max(xs) / scale
                y0, y1 = min(ys) / scale, max(ys) / scale
                if not text.strip():
                    continue
                blocks.append(TextBlock(text=text, bbox=(x0, y0, x1, y1), conf=conf * 100,
                                        source="ocr", height_px=(y1 - y0), variant=variant))
            return blocks

        groups = [run(img, 1.0, "rapid")]
        if W < 1200:
            groups.append(run(cv2.resize(img, None, fx=1.5, fy=1.5,
                                         interpolation=cv2.INTER_CUBIC), 1.5, "rapid-x1.5"))
        return sort_reading_order(merge_blocks(groups) if len(groups) > 1 else groups[0])


def main() -> int:
    rules_path = ROOT / "config" / "rules.yaml"
    rules_bytes = rules_path.read_bytes()
    rules = load_yaml(str(rules_path))
    master = load_yaml(str(ROOT / "config" / "product_master.yaml"))
    engine = RapidOCREngine()
    today = dt.date.today()
    out = {
        "note": "규칙 v2 오프라인 실행 확인 — API 키 미사용, 로컬 OCR(rapidocr) + adreview.checks.check_file",
        "checked_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "adreview_root": str(ROOT),
        "rules_yaml_sha256_12": hashlib.sha256(rules_bytes).hexdigest()[:12],
        "ocr_engine": engine.name + " + ~/.cache/adv_ocr_ko/korean_PP-OCRv5_mobile_rec.onnx",
        "today": str(today),
        "samples": [],
    }
    for sid, rel, ptypes in SAMPLES:
        p = HERE / rel
        blocks = engine.recognize(str(p))
        for b in blocks:
            b.image = "main"
        page = AdPage(file=sid, label="image", images={"main": str(p)}, blocks=blocks)
        res = check_file([page], rules, master, product_types=ptypes, today=today)
        fs = [f.to_dict() for f in res.findings]
        status = Counter(f["status"] for f in fs)
        rules_cnt = Counter(f["rule_id"] for f in fs)
        out["samples"].append({
            "id": sid, "file": "experiments/corpus_expand_20261219/" + rel,
            "ocr_blocks": len(blocks),
            "findings": len(fs),
            "status": dict(status),
            "rule_counts": dict(sorted(rules_cnt.items())),
        })
        print(f"{sid:10s} blocks={len(blocks):3d} findings={len(fs):3d} status={dict(status)}", flush=True)
    (HERE / "rule_v2_offline_check.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote rule_v2_offline_check.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
