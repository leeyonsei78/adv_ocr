# -*- coding: utf-8 -*-
"""파일럿 실측 스크립트 — 12장 보험사 공개 이미지 광고를 adreview 로 실제 검수한다.

조건 분리 (adv_ocr 연구의 비교 실험 설계):
  A. image_only            : 이미지 파일 단독 OCR + 규칙 판정 (STAMP-001 포함, alt 메타데이터 미사용)
  B. image_plus_metadata   : 같은 OCR 결과 + manifest.json 의 alt·page_text_snippet 결합 검사
                             + META-001(alt-이미지 날짜 불일치) 체크

정량 집계 항목 (pilot_summary.md 로 요약):
  - 신한라이프 끝자리 인식: 가로판 202608-119-10 / 세로판 202608-119-9 (한 글자 차이)
  - HTML+투명PNG 구조(samsung_01, kblife_02)의 조건 A 공백(문구 미추출) 현상
  - 흥국 alt 불일치 2건의 META-001 탐지 여부
  - 만료 의심 플래그(heungkuk_01 ~2026.3.18) — STAMP-001 '만료 의심' 판정

실행:  python3 experiments/pilot_20261216/run_pilot.py --images /path/to/adv_ocr_pilot/images
엔진 자동 감지: paddle(저장소 기본) > rapidocr_onnxruntime(한국어 rec 모델) > tesseract.
이 스크립트는 저장소에 커밋되지만, images/ 원본은 비공개 보관 원칙에 따라 커밋하지 않는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                      # 저장소 루트 (experiments/pilot_20261216/ 의 두 단계 위)
sys.path.insert(0, str(ROOT))

from adreview.checks import check_file, load_yaml          # noqa: E402
from adreview.models import AdPage, TextBlock              # noqa: E402

RULES_PATH = ROOT / "config" / "rules.yaml"
TODAY = dt.date(2026, 12, 16)                  # 수집일 기준 (재현성: 기준일 고정)

# ---------------------------------------------------------------- 엔진 감지


def _engine_info() -> dict:
    """설치된 OCR 엔진과 버전을 확인한다. 숨김없이 기록하는 것이 이 실험의 원칙."""
    info = {"selected": None, "candidates": {}}
    # paddle (저장소 기본)
    try:
        import paddleocr  # noqa: F401
        import paddle     # noqa: F401  — paddleocr 패키지만 있고 paddle 네이티브가 깨진 환경(ImportError)을 설치된 것으로 보지 않는다
        info["candidates"]["paddle"] = {"installed": True, "version": _pkg_version("paddleocr")}
        info["selected"] = "paddle"
    except Exception as e:                     # noqa: BLE001
        info["candidates"]["paddle"] = {"installed": False,
                                        "reason": f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"}
    # rapidocr_onnxruntime (이 파일럿 실행 환경에서 사용)
    try:
        import rapidocr_onnxruntime
        v = getattr(rapidocr_onnxruntime, "__version__", _pkg_version("rapidocr-onnxruntime"))
        info["candidates"]["rapidocr_onnxruntime"] = {"installed": True, "version": v}
        if info["selected"] is None:
            info["selected"] = "rapidocr_onnxruntime"
    except Exception:
        info["candidates"]["rapidocr_onnxruntime"] = {"installed": False}
    # tesseract
    try:
        import pytesseract  # noqa: F401
        ver = subprocess.run(["tesseract", "--version"], capture_output=True, text=True, timeout=20).stdout
        info["candidates"]["tesseract"] = {"installed": True, "version": ver.splitlines()[0] if ver else "?"}
        if info["selected"] is None:
            info["selected"] = "tesseract"
    except Exception:
        info["candidates"]["tesseract"] = {"installed": False}
    return info


def _pkg_version(name: str):
    from importlib.metadata import version
    try:
        return version(name)
    except Exception:
        return "?"


class RapidOCREngine:
    """rapidocr_onnxruntime 을 adreview 의 OCREngine 인터페이스로 감싼다.

    한국어 인식 모델: PaddlePaddle 공식 korean_PP-OCRv5_mobile_rec 의 ONNX 변환본
    (HuggingFace PaddlePaddle/korean_PP-OCRv5_mobile_rec_onnx). rapidocr 에 기본으로
    묘인 모델은 중국어(ch_PP-OCRv4)라서 한국어가 깨져 읽힌다 — 실측 확인됨(heungkuk_01 이
    '（）1540' 같은 글자열로 나옴). 그래서 한국어 모델을 반드시 지정하고, 못 찾으면 오류로
    중단한다(조용히 중국어 모델로 돌아가는 것을 막기 위해).

    모델 위치: ADREVIEW_RAPIDOCR_REC_MODEL(onnx) / ADREVIEW_RAPIDOCR_REC_KEYS(사전 txt)
    환경변수, 또는 저장소 config/ocr.json 의 rapidocr.rec_model_path / rec_keys_path.
    """
    name = "rapidocr_onnxruntime"

    DEFAULT_REC_URL = "https://huggingface.co/PaddlePaddle/korean_PP-OCRv5_mobile_rec_onnx/resolve/main/inference.onnx"
    DEFAULT_KEYS_URL = "https://huggingface.co/PaddlePaddle/korean_PP-OCRv5_mobile_rec_onnx/resolve/main/inference.yml"

    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR
        rec_model = os.environ.get("ADREVIEW_RAPIDOCR_REC_MODEL", "")
        rec_keys = os.environ.get("ADREVIEW_RAPIDOCR_REC_KEYS", "")
        if not rec_model or not rec_keys:
            rec_model, rec_keys = self._from_config()
        if not rec_model or not rec_keys:
            rec_model, rec_keys = self._ensure_downloaded()
        self._ocr = RapidOCR(rec_model_path=rec_model, rec_keys_path=rec_keys)
        self.rec_model = rec_model
        self.rec_keys = rec_keys

    @staticmethod
    def _from_config():
        cfg = ROOT / "config" / "ocr.json"
        if cfg.exists():
            try:
                user = json.loads(cfg.read_text(encoding="utf-8")).get("rapidocr") or {}
                return user.get("rec_model_path", ""), user.get("rec_keys_path", "")
            except Exception:                                  # noqa: BLE001
                return "", ""
        return "", ""

    @classmethod
    def _ensure_downloaded(cls):
        """한국어 rec 모델(13MB)을 캐시 폴더에 내려받는다. 네트워크가 없으면 오류로 중단."""
        import urllib.request
        cache = Path(os.environ.get("ADREVIEW_OCR_CACHE", Path.home() / ".cache" / "adv_ocr_ko"))
        cache.mkdir(parents=True, exist_ok=True)
        onnx_path, yml_path = cache / "korean_PP-OCRv5_mobile_rec.onnx", cache / "korean_PP-OCRv5_mobile_rec.yml"
        dict_path = cache / "korean_dict.txt"
        if not (onnx_path.exists() and dict_path.exists()):
            if not onnx_path.exists():
                print(f"[run_pilot] 한국어 OCR 모델 내려받는 중: {cls.DEFAULT_REC_URL}")
                urllib.request.urlretrieve(cls.DEFAULT_REC_URL, onnx_path)
            if not dict_path.exists():
                print(f"[run_pilot] 한국어 사전 내려받는 중: {cls.DEFAULT_KEYS_URL}")
                urllib.request.urlretrieve(cls.DEFAULT_KEYS_URL, yml_path)
                import yaml
                cfg = yaml.safe_load(yml_path.read_text(encoding="utf-8"))
                chars = cfg["PostProcess"]["character_dict"]
                dict_path.write_text("\n".join(chars) + "\n", encoding="utf-8")
        return str(onnx_path), str(dict_path)

    def recognize(self, image_path: str) -> list:
        import cv2
        from adreview.ocr import load_bgr, merge_blocks, sort_reading_order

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
        # 작은 글씨(심의필 각주) 보강: 가로 1200px 미만 이미지는 1.5배 확대본을 한 번 더 인식해 합친다.
        # (shinhan_01 의 심의번호 줄은 원본 해상도 1배에서는 검출이 잘 빠진다.)
        if W < 1200:
            big = cv2.resize(img, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
            groups.append(run(big, 1.5, "rapid-x1.5"))
        return sort_reading_order(merge_blocks(groups) if len(groups) > 1 else groups[0])


def build_engine():
    info = _engine_info()
    sel = info["selected"]
    if sel == "paddle":
        from adreview.ocr import build_engine as _be
        return _be("paddle"), info
    if sel == "rapidocr_onnxruntime":
        return RapidOCREngine(), info
    if sel == "tesseract":
        from adreview.ocr import build_engine as _be
        return _be("tesseract"), info
    raise RuntimeError("설치된 OCR 엔진이 없습니다: " + json.dumps(info["candidates"], ensure_ascii=False))


# ---------------------------------------------------------------- 실행


def sha256(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def ground_truth() -> dict:
    with open(HERE / "ground_truth_labels.json", encoding="utf-8") as f:
        return json.load(f)


def run_condition(engine, manifest: dict, labels: dict, condition: str, rules: dict):
    """한 조건을 12장 전부에 돌린다. 반환: 항목별 판정 목록."""
    metadata = None
    if condition == "B":
        metadata = {it["id"]: {"alt": it.get("alt", ""), "page_text_snippet": it.get("page_text_snippet", "")}
                    for it in manifest["items"]}
    rows = []
    for it in manifest["items"]:
        img_path = Path(images_dir) / Path(it["file"]).name
        row = {"id": it["id"], "insurer": it["insurer"], "file": str(img_path),
               "sha256_match": None, "ocr_text": "", "n_blocks": 0, "findings": []}
        try:
            actual = sha256(str(img_path))
            row["sha256_match"] = (actual == it["sha256"])
            if not row["sha256_match"]:
                row["findings"].append({"rule_id": "INPUT", "severity": "high",
                                        "title": "입력 이미지 SHA-256 불일치 — 재현 실패",
                                        "detail": f"manifest {it['sha256'][:16]}… ≠ 파일 {actual[:16]}…"})
                rows.append(row)
                continue
            blocks = engine.recognize(str(img_path))
            page = AdPage(file=it["id"] + Path(it["file"]).suffix, label="image",
                          images={"main": str(img_path)}, blocks=blocks)
            for b in blocks:
                b.image = "main"
            row["ocr_text"] = "\n".join(b.text for b in blocks)
            row["n_blocks"] = len(blocks)
            res = check_file([page], rules, {}, today=TODAY, alt_metadata=metadata)
            row["findings"] = [f.to_dict() for f in res.findings]
        except Exception as e:                                    # noqa: BLE001
            row["findings"].append({"rule_id": "ERROR", "severity": "high",
                                    "title": f"처리 오류: {type(e).__name__}", "detail": str(e)})
        rows.append(row)
    return rows


# ---------------------------------------------------------------- 집계


_STAMP_NUM = re.compile(r"\d{2,4}\s*-\s*[A-Z]{0,3}\d{0,3}\s*-\s*\d{3,}|\d{6}-\d{3}-\d{1,3}")


def aggregate(condA, condB, manifest, labels):
    def by_id(rows):
        return {r["id"]: r for r in rows}

    A, B = by_id(condA), by_id(condB)
    gt = {l["id"]: l for l in labels["labels"]}

    def finds(row, rid=None, status=None, category=None):
        out = []
        for f in row["findings"]:
            if rid and f.get("rule_id") != rid:
                continue
            if status and f.get("status") != status:
                continue
            if category and f.get("category") != category:
                continue
            out.append(f)
        return out

    def recognized_stamp_number(row):
        """OCR 텍스트에서 심의번호로 읽힌 문자열 (신한 끝자리 검증용)."""
        m = _STAMP_NUM.search(row["ocr_text"].replace(" ", ""))
        return m.group(0) if m else None

    metrics = {}
    # 1) 신한 끝자리
    for sid, expect in (("shinhan_01", "202608-119-10"), ("shinhan_02", "202608-119-9")):
        got = recognized_stamp_number(A[sid])
        metrics.setdefault("shinhan_last_digit", {})[sid] = {
            "expected": expect, "ocr_match": got == expect.replace(" ", "") if got else False,
            "ocr_read": got}
    # 2) HTML+투명PNG 조건 A 공백
    html_overlay = [i for i, l in gt.items() if l["text_location"] == "html_overlay_transparent_png"]
    metrics["html_overlay_condition_A"] = {}
    for sid in html_overlay:
        phrases = gt[sid].get("expected_ocr_keyphrases", [])
        ocr = A[sid]["ocr_text"]
        hit = [p for p in phrases if p.replace(" ", "") in ocr.replace(" ", "")]
        metrics["html_overlay_condition_A"][sid] = {"expected_keyphrases": phrases,
                                                    "recognized": hit,
                                                    "n_ocr_blocks": A[sid]["n_blocks"]}
    # 3) 흥국 alt 불일치 (조건 B 에서만 META-001 이 돈다)
    metrics["heungkuk_alt_mismatch"] = {}
    for sid in ("heungkuk_01", "heungkuk_02"):
        f_a = finds(A[sid], rid="META-001")
        f_b = finds(B[sid], rid="META-001")
        metrics["heungkuk_alt_mismatch"][sid] = {
            "ground_truth_alt_mismatch": gt[sid]["alt_mismatch"],
            "detected_in_condition_A": bool(f_a),
            "detected_in_condition_B": bool(f_b)}
    # 4) 만료 의심 플래그
    metrics["expiry_suspected_flag"] = {}
    for sid in ("heungkuk_01", "samsung_02", "shinhan_01", "shinhan_02"):
        stamp = [f for f in finds(A[sid], rid="STAMP-001")]
        metrics["expiry_suspected_flag"][sid] = {
            "ground_truth_expiry_suspected": gt[sid]["expiry_suspected"],
            "stamp_findings": [{"title": f["title"], "severity": f["severity"], "status": f["status"]} for f in stamp]}
    # 5) 조건별 판정 개요
    def overview(rows):
        n_review = sum(1 for r in rows for f in r["findings"] if f.get("status") == "review")
        n_ok = sum(1 for r in rows for f in r["findings"] if f.get("status") == "ok")
        by_rule = {}
        for r in rows:
            for f in r["findings"]:
                if f.get("rule_id") in ("INPUT", "ERROR"):
                    continue
                by_rule.setdefault(f["rule_id"], {"review": 0, "ok": 0})
                by_rule[f["rule_id"]]["review" if f.get("status") == "review" else "ok"] += 1
        return {"n_items": len(rows), "n_findings": sum(len(r["findings"]) for r in rows),
                "n_review": n_review, "n_ok": n_ok, "by_rule": by_rule}

    return {"condition_A_image_only": overview(condA), "condition_B_image_plus_metadata": overview(condB),
            "metrics": metrics}


def main():
    global images_dir
    ap = argparse.ArgumentParser(description="adv_ocr 파일럿 실측 (조건 A/B)")
    ap.add_argument("--images", default=os.environ.get("PILOT_IMAGES_DIR", "/workspace/adv_ocr_pilot/images"))
    ap.add_argument("--out", default=str(HERE))
    args = ap.parse_args()
    images_dir = args.images
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    manifest = json.load(open(HERE / "manifest.json", encoding="utf-8"))
    labels = ground_truth()
    rules = load_yaml(str(RULES_PATH))
    engine, eng_info = build_engine()

    condA = run_condition(engine, manifest, labels, "A", rules)
    condB = run_condition(engine, manifest, labels, "B", rules)
    agg = aggregate(condA, condB, manifest, labels)

    started = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    results = {
        "experiment": "adv_ocr_pilot_20261216",
        "engine": {"name": eng_info["selected"], "candidates": eng_info["candidates"],
                   "rapidocr_rec_model": getattr(engine, "rec_model", None)},
        "rules_version": hashlib.sha256(RULES_PATH.read_bytes()).hexdigest()[:12],
        "today_fixed": TODAY.isoformat(),
        "conditions": {"A": "image_only (STAMP-001 포함, alt 미사용)",
                       "B": "image_plus_metadata (alt·page_text 결합 + META-001)"},
        "condition_A": condA,
        "condition_B": condB,
        "aggregate": agg,
    }
    res_path = out / "pilot_results.json"
    res_path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")

    # 산출물 해시와 실행 메타데이터
    finished = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    git_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT), capture_output=True, text=True).stdout.strip()
    meta = {
        "run_started_at_kst": started.isoformat(timespec="seconds"),
        "run_finished_at_kst": finished.isoformat(timespec="seconds"),
        "git_head": git_head,
        "git_dirty": bool(subprocess.run(["git", "status", "--porcelain"], cwd=str(ROOT),
                                         capture_output=True, text=True).stdout.strip()),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "engine": results["engine"],
        "rules_version_sha12": results["rules_version"],
        "input_images_sha256_matched": all(r["sha256_match"] for r in condA),
        "input_images_count": len(condA),
        "output_files": {},
        "environment_notes": [
            "이 실행 환경은 Linux(해외 IP)이며 paddlepaddle/paddleocr/pytesseract가 설치되어 있지 않다.",
            "따라서 저장소 기본 엔진(paddle) 대신 rapidocr_onnxruntime 1.4.4 (PP-OCRv4 det ONNX + "
            "PaddlePaddle 공식 korean_PP-OCRv5_mobile_rec ONNX 변환 모델)로 실행했다.",
            "Windows 폐쇄망 환경(저장소 run.bat 대상)에서는 paddle 엔진이 기본이며, 같은 방식(--images 경로)으로 재실행하면 "
            "run_metadata.json 의 engine 항목이 달라진다 — 엔진별 결과는 비교 대상이 아니라 별도 실측으로 기록한다.",
        ],
    }
    for name in ("pilot_results.json", "pilot_summary.md", "run_metadata.json"):
        p = out / name
        if p.exists() and name != "run_metadata.json":
            meta["output_files"][name] = sha256(str(p))
    # pilot_summary.md 는 이 실행 직후 별도 작성되므로, 있으면 여기서 함께 기록한다.
    (out / "run_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"완료: {res_path}")
    print(json.dumps(agg["condition_A_image_only"], ensure_ascii=False)[:400])
    print(json.dumps(agg["condition_B_image_plus_metadata"], ensure_ascii=False)[:400])
    print(json.dumps(agg["metrics"], ensure_ascii=False, indent=1)[:1600])


if __name__ == "__main__":
    main()
