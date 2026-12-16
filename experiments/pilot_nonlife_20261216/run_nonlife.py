# -*- coding: utf-8 -*-
"""비생명(손해보험) 19건 실측 — 라이나생명 10 + 라이나손해보험 3 + DB손해보험 3 + KB손해보험 2 + 삼성화재 1.

`experiments/pilot_20261216/run_pilot.py`(생명보험 12건 파일럿)와 같은 `adreview` 규칙 파이프라인을
쓰되, 이번 표본이 던지는 전처리 문제를 조건으로 분리해 실측한다.

전처리 변형 (입력은 항상 같은 원본 이미지, 바꾸는 것은 'OCR에 넣는 방식'뿐):
  whole : 이미지 전체를 한 번에 인식 (파일럿과 같은 방식)
  tiles : 세로 타일 분할(높이 1200px, 100px 겹침, 원본 배율) — 세로 초장형(2250x7257)의
          하단 심의필이 통짜 인식에서 잘리는지 보기 위한 조건
  arc   : 하단 띠를 좁은 세로 조각(폭 120px·간격 80px, 4배 확대)으로 잘라 인식 —
          원호(곡선)를 따라 인쇄된 심의필(db_02·db_03)을 편평한 조각으로 읽는 조건.
          기본값은 원호 표본 2건 + 오탐 대조군 2건에만 적용한다(--arc-ids).

판정 조건:
  A      : whole OCR 텍스트만 (이미지 단독, alt·HTML 미사용)
  A_full : whole+tiles(+arc) 합집합 — '이미지 단독'의 최선
  B      : A_full + 페이지 HTML 텍스트(alt·page_text_snippet·푸터 심의필) 결합
           → 파일럿의 조건 B(alt 메타데이터 결합)를 'HTML 텍스트 결합'까지 넓힌 판.
           브라우저 화면에서 텍스트를 뽑는 검수 도구에 해당한다.

부가 계측:
  - 심의번호 문자열 추출(규칙과 별개): OCR이 번호를 읽었는지 / 규칙이 그 번호를 파싱했는지 분리 기록
  - 한 페이지 심의필 2개 공존(lina_nl_06 이미지 2026-M01674 vs 페이지 푸터 2026-M00408)에서
    STAMP-001이 어느 것을 보고 무엇을 놓치는지

실행:
  python3 experiments/pilot_nonlife_20261216/run_nonlife.py \
      --images /path/to/adv_ocr_pilot_nonlife/images --out experiments/pilot_nonlife_20261216

엔진: 기본 rapidocr_onnxruntime + PaddlePaddle korean_PP-OCRv5_mobile_rec ONNX (파일럿 12건과 동일).
      --engine paddle|tesseract 로 저장소 기본 엔진 실행도 가능하며, 그 결과는 같은 표에 섞지 않는다.
실행 구조: 항목마다 자식 프로세스를 새로 띄운다. 2250x7257 같은 초장형 이미지를 연속 처리하면
      프로세스 메모리가 누적되어 4GB 환경에서 강제 종료되는 일이 실측으로 확인됐기 때문이다
      (항목별 프로세스 = 최대 메모리가 '가장 큰 이미지 1장'으로 고정).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import multiprocessing as mp
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                      # 저장소 루트
sys.path.insert(0, str(ROOT))

from adreview.checks import check_file, load_yaml          # noqa: E402
from adreview.models import AdPage, TextBlock              # noqa: E402
from adreview.ocr import load_bgr, merge_blocks, sort_reading_order   # noqa: E402

RULES_PATH = ROOT / "config" / "rules.yaml"
TODAY = dt.date(2026, 12, 16)                  # 수집일 고정 (재현성: 기준일)

# ---- 전처리 변형 파라미터 (run_metadata.json 에 그대로 기록한다)
TILE_H = 1200
TILE_OVERLAP = 100

ARC_BAND_RATIO = 0.30          # 이미지 하단에서 이 비율만큼을 '심의필 띠'로 본다
ARC_BAND_MAX = 250             # 띠 최대 높이(px)
ARC_CELL_W = 120               # 조각 폭(원본 px) — 120px을 넘기면 원호 곡률로 글자가 기울어 인식률이 떨어진다(실측)
ARC_STRIDE = 80                # 조각 간격(원본 px) — 폭의 2/3(겹침 40px)로 경계에서 잘린 글자를 건진다
ARC_ROW_H = 165                # 조각 높이(원본 px)
ARC_SCALE = 4.0                # 조각 확대 배율(작은 심의필 글씨)
ARC_EMPTY_STD = 8.0            # 그레이스케일 표준편차가 이보다 작은 조각은 빈 배경으로 보고 인식 생략

# arc 변형은 목적이 '원호를 따라 인쇄된 심의필'이므로 모든 배너에 돌리지 않는다.
# 기본값: 원호 표본 2건(DB손보) + 오탐 대조군(수평 심의필 1건, 텍스트 없는 일러스트 1건).
DEFAULT_ARC_IDS = "db_02,db_03,kb_01,sf_01"

# ---- 심의번호 문자열 패턴 (config/rules.yaml 과 별개로 '무엇이 읽혔는지'만 본다)
STAMP_NUMBER_PATTERNS = [
    r"제?\d{4}-[A-Z]\d{3,5}호?",              # 2026-M01674 (라이나생명)
    r"제?\d{4}-\d{4,5}호",                     # 제2026-17587호 (DB손해보험)
    r"Digital-\d{4}-\d{3}",                    # Digital-2026-051 (라이나손해보험)
    r"\d{6}-\d{3}-\d{1,3}",                    # 202608-119-10 (신한라이프 계열)
]


# ---------------------------------------------------------------- 엔진

def _pkg_version(name: str) -> str:
    from importlib.metadata import version
    try:
        return version(name)
    except Exception:                                          # noqa: BLE001
        return "?"


def engine_info() -> dict:
    """설치된 OCR 엔진과 버전. 숨김없이 기록하는 것이 이 실험의 원칙."""
    info = {"candidates": {}, "selected": None}
    try:
        import paddleocr  # noqa: F401
        info["candidates"]["paddle"] = {"installed": True, "version": _pkg_version("paddleocr"),
                                        "paddlepaddle": _pkg_version("paddlepaddle")}
    except Exception:                                          # noqa: BLE001
        info["candidates"]["paddle"] = {"installed": False}
    try:
        import rapidocr_onnxruntime  # noqa: F401
        info["candidates"]["rapidocr_onnxruntime"] = {
            "installed": True, "version": _pkg_version("rapidocr-onnxruntime"),
            "onnxruntime": _pkg_version("onnxruntime")}
    except Exception:                                          # noqa: BLE001
        info["candidates"]["rapidocr_onnxruntime"] = {"installed": False}
    try:
        import pytesseract  # noqa: F401
        ver = subprocess.run(["tesseract", "--version"], capture_output=True, text=True, timeout=20).stdout
        info["candidates"]["tesseract"] = {"installed": True,
                                           "version": ver.splitlines()[0] if ver else "?"}
    except Exception:                                          # noqa: BLE001
        info["candidates"]["tesseract"] = {"installed": False}
    return info


class RapidOCREngine:
    """rapidocr_onnxruntime 을 adreview 의 OCREngine 인터페이스로 감싼다.

    파일럿(experiments/pilot_20261216/run_pilot.py)의 같은 이름 클래스와 같은 코드다 —
    두 패키지의 결과를 같은 엔진 조건에서 비교하려고 일부러 복제했다(차이를 만들지 않는다).
    한국어 인식 모델(korean_PP-OCRv5_mobile_rec ONNX)을 반드시 지정하고, 못 찾으면 오류로 중단한다
    (rapidocr 기본 모델은 중국어라 한국어가 깨진다 — 파일럿에서 실측 확인).
    """
    name = "rapidocr_onnxruntime"

    DEFAULT_REC_URL = ("https://huggingface.co/PaddlePaddle/korean_PP-OCRv5_mobile_rec_onnx/"
                       "resolve/main/inference.onnx")
    DEFAULT_KEYS_URL = ("https://huggingface.co/PaddlePaddle/korean_PP-OCRv5_mobile_rec_onnx/"
                        "resolve/main/inference.yml")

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
        """한국어 rec 모델(13MB)을 캐시에 내려받는다. 네트워크가 없으면 오류로 중단."""
        import urllib.request
        cache = Path(os.environ.get("ADREVIEW_OCR_CACHE", Path.home() / ".cache" / "adv_ocr_ko"))
        cache.mkdir(parents=True, exist_ok=True)
        onnx_path = cache / "korean_PP-OCRv5_mobile_rec.onnx"
        yml_path = cache / "korean_PP-OCRv5_mobile_rec.yml"
        dict_path = cache / "korean_dict.txt"
        if not (onnx_path.exists() and dict_path.exists()):
            if not onnx_path.exists():
                print(f"[run_nonlife] 한국어 OCR 모델 내려받는 중: {cls.DEFAULT_REC_URL}", flush=True)
                urllib.request.urlretrieve(cls.DEFAULT_REC_URL, onnx_path)
            if not dict_path.exists():
                print(f"[run_nonlife] 한국어 사전 내려받는 중: {cls.DEFAULT_KEYS_URL}", flush=True)
                urllib.request.urlretrieve(cls.DEFAULT_KEYS_URL, yml_path)
                import yaml
                cfg = yaml.safe_load(yml_path.read_text(encoding="utf-8"))
                chars = cfg["PostProcess"]["character_dict"]
                dict_path.write_text("\n".join(chars) + "\n", encoding="utf-8")
        return str(onnx_path), str(dict_path)

    def recognize(self, image_path: str, small_text_boost: bool = True) -> list:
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
        # 작은 글씨 보강: 가로 1200px 미만은 1.5배 확대본을 한 번 더 (파일럿과 같은 설정).
        # 조각(tile/arc) 인식에서는 끈다 — 조각은 이미 확대·분할되어 있고, 셀마다 2차 패스를 하면
        # 실행 시간이 배로 늘어난다(small_text_boost=False).
        if small_text_boost and W < 1200:
            big = cv2.resize(img, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
            groups.append(run(big, 1.5, "rapid-x1.5"))
        return sort_reading_order(merge_blocks(groups) if len(groups) > 1 else groups[0])


def build_engine(engine: str):
    if engine == "rapidocr_onnxruntime":
        return RapidOCREngine()
    from adreview.ocr import build_engine as _be
    return _be(engine)


# ---------------------------------------------------------------- 전처리 변형

def _rebase(blocks, offset=(0.0, 0.0), scale=1.0, variant="whole"):
    """조각 인식 결과의 bbox 를 원본 좌표계로 되돌린다."""
    out = []
    for b in blocks:
        if not b.bbox:
            continue
        x0, y0, x1, y1 = b.bbox
        out.append(TextBlock(text=b.text,
                             bbox=(x0 / scale + offset[0], y0 / scale + offset[1],
                                   x1 / scale + offset[0], y1 / scale + offset[1]),
                             conf=b.conf, source="ocr", image="main",
                             height_px=(b.height_px if b.height_px else (y1 - y0)) / scale,
                             variant=variant))
    return out


def _crop_recognize(engine, mat, offset, scale, variant, tmpdir: Path, tag: str):
    p = tmpdir / f"{tag}.png"
    cv2.imwrite(str(p), mat)
    try:
        blocks = engine.recognize(str(p), small_text_boost=False)   # 조각에는 2차 확대 패스 생략
    except TypeError:                                               # 다른 엔진(paddle/tesseract)은 인자 1개
        blocks = engine.recognize(str(p))
    return _rebase(blocks, offset, scale, variant)


def variant_whole(engine, img, tmpdir: Path) -> list:
    p = tmpdir / "whole.png"
    cv2.imwrite(str(p), img)
    return _rebase(engine.recognize(str(p)), variant="whole")


def variant_tiles(engine, img, tmpdir: Path):
    """세로 타일 분할 — 겹침 100px 로 경계에서 잘린 줄을 다음 타일이 다시 잡게 한다.

    짧은 이미지(높이 ≤ TILE_H*1.2)에는 적용하지 않는다 — None 을 돌려 '미적용'으로 기록된다.
    """
    H, W = img.shape[:2]
    if H <= TILE_H * 1.2:
        return None
    blocks, y, i = [], 0, 0
    while y < H:
        y1 = min(H, y + TILE_H)
        blocks += _crop_recognize(engine, img[y:y1, :], (0, y), 1.0, "tile", tmpdir, f"tile_{i}")
        if y1 >= H:
            break
        y += TILE_H - TILE_OVERLAP
        i += 1
    return blocks


def variant_arc(engine, img, tmpdir: Path) -> list:
    """하단 띠를 좁은 세로 조각으로 잘라 확대 — 원호를 따라 인쇄된 심의필용."""
    H, W = img.shape[:2]
    band_h = min(int(H * ARC_BAND_RATIO), ARC_BAND_MAX)
    if band_h < 60:
        return []
    blocks, n, y = [], 0, H - band_h
    while y < H:
        y1 = min(H, y + ARC_ROW_H)
        x = 0
        while x < W:
            x1 = min(W, x + ARC_CELL_W)
            cell = img[y:y1, x:x1]
            # 빈 배경 조각은 인식하지 않는다(결정적 규칙: 그레이스케일 표준편차 < ARC_EMPTY_STD)
            if float(cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY).std()) >= ARC_EMPTY_STD:
                big = cv2.resize(cell, None, fx=ARC_SCALE, fy=ARC_SCALE, interpolation=cv2.INTER_CUBIC)
                blocks += [b for b in _crop_recognize(engine, big, (x, y), ARC_SCALE, "arc",
                                                      tmpdir, f"arc_{n}") if len(b.text.strip()) >= 2]
                n += 1
            if x1 >= W:
                break
            x += ARC_STRIDE
        if y1 >= H:
            break
        y += ARC_ROW_H
    return blocks


VARIANT_FUNCS = {"whole": variant_whole, "tiles": variant_tiles, "arc": variant_arc}


# ---------------------------------------------------------------- 텍스트·번호 계측

def blocks_text(blocks) -> str:
    return "\n".join(b.text for b in blocks)


def core_number(s: str) -> str:
    """심의번호 비교용 정규화 — 앞의 '제', 뒤의 '호', 공백·밑줄을 뺀다."""
    t = re.sub(r"[\s_]+", "", s or "")
    t = re.sub(r"^제", "", t)
    return re.sub(r"호$", "", t)


def stamp_numbers(text: str) -> list:
    """규칙과 무관하게 '읽힌' 심의번호 문자열을 모두 뽑는다(정규화 기준 중복 제거, 등장 순)."""
    flat = re.sub(r"[\s_]+", "", text or "")
    found, seen = [], set()
    for pat in STAMP_NUMBER_PATTERNS:
        for m in re.finditer(pat, flat):
            s = m.group(0)
            k = core_number(s)
            if k not in seen:
                seen.add(k)
                found.append(s)
    return found


def stamp_phrases(text: str) -> list:
    flat = re.sub(r"\s+", "", text or "")
    return [kw for kw in ("준법감시인확인필", "준법감시인심의필", "준법감시필", "심의필") if kw in flat]


def rule_numbers_matched(text: str, rules: dict) -> list:
    """config/rules.yaml 의 number_patterns 로 실제 파싱되는 번호만 (규칙 커버리지 확인용)."""
    flat = re.sub(r"\s+", "", text or "")
    out = []
    for pat in (rules.get("review_stamp") or {}).get("number_patterns") or []:
        for m in re.finditer(pat, flat):
            if m.group(0) not in out:
                out.append(m.group(0))
    return out


def doc_text_for(rec: dict, label: dict) -> tuple:
    """조건 B 에서 결합할 페이지 HTML 텍스트와 그 출처 목록."""
    parts, sources = [], []
    alt = (rec.get("alt") or "").strip()
    if alt and "alt 없음" not in alt:
        parts.append(alt)
        sources.append("alt")
    page = (rec.get("page_text_snippet") or "").strip()
    if page:
        parts.append(page)
        sources.append("page_text_snippet")
    html = (label.get("page_html_text") or "").strip()
    if html:
        parts.append(html)
        sources.append("page_html_text")
    st = label.get("stamp_in_page_html") or {}
    if st.get("number"):
        num = st["number"]
        # 실제 HTML 표기에 맞춰 '제 … 호'를 붙인다(Digital-2026-051 같은 형식은 그대로).
        shown = f"제{num}호" if re.fullmatch(r"\d{4}-\d{3,5}", num) else num
        parts.append(f"{st.get('phrase', '')} {shown}({st.get('validity', '')}) — {st.get('source', '')}")
        sources.append("page_html_stamp")
    return "\n".join(parts), sources


# ---------------------------------------------------------------- 판정

def run_check(blocks, file_name: str, rules: dict, metadata=None):
    page = AdPage(file=file_name, label="image", images={"main": "images"}, blocks=list(blocks))
    for b in blocks:
        b.image = b.image or "main"
    res = check_file([page], rules, {}, today=TODAY, alt_metadata=metadata)
    return [f.to_dict() for f in res.findings]


def stamp_findings(findings) -> list:
    return [{"title": f["title"], "severity": f["severity"], "status": f["status"],
             "matched_text": f.get("matched_text", ""), "detail": f["detail"][:240]}
            for f in findings if f["rule_id"] == "STAMP-001"]


def overview(findings) -> dict:
    by_status = {"review": 0, "ok": 0, "info": 0}
    by_rule = {}
    for f in findings:
        if f["rule_id"] in ("INPUT", "ERROR"):
            continue
        by_status[f["status"]] = by_status.get(f["status"], 0) + 1
        by_rule.setdefault(f["rule_id"], {"review": 0, "ok": 0})
        by_rule[f["rule_id"]]["review" if f["status"] == "review" else "ok"] += 1
    return {"n_findings": len(findings), "by_status": by_status, "by_rule": by_rule}


# ---------------------------------------------------------------- 항목 처리

def process_item(engine, item: dict, label: dict, images_dir: Path, variants: list, rules: dict) -> dict:
    """한 항목을 지정한 전처리 변형으로 돌리고 조건 A/A_full/B 판정까지 만든다."""
    img_path = images_dir / Path(item["file"]).name
    row = {"id": item["id"], "insurer": item["insurer"], "segment": item["segment"],
           "file": str(img_path), "sha256_match": None,
           "text_location": label["text_location"],
           "variants_applied": list(variants),
           "ground_truth": {"stamp_in_image": label.get("stamp_in_image"),
                            "stamp_in_page_html": label.get("stamp_in_page_html"),
                            "expected_stamp_number": label.get("expected_stamp_number"),
                            "expected_keyphrases": label.get("expected_ocr_keyphrases") or []},
           "variants": {}}
    actual = sha256(img_path)
    row["sha256_match"] = (actual == item["sha256"])
    if not row["sha256_match"]:
        row["error"] = f"입력 SHA-256 불일치: manifest {item['sha256'][:16]}… ≠ 파일 {actual[:16]}…"
        return row

    img = load_bgr(str(img_path))
    row["size"] = [int(img.shape[1]), int(img.shape[0])]
    tmpdir = Path(tempfile.mkdtemp(prefix=f"nonlife_{item['id']}_"))
    try:
        all_blocks = []
        for v in variants:
            vdir = tmpdir / v
            vdir.mkdir(exist_ok=True)
            blocks = VARIANT_FUNCS[v](engine, img, vdir)
            if blocks is None:                     # 이 항목에는 의미가 없어 적용하지 않은 변형
                row["variants"][v] = {"skipped": True,
                                      "reason": f"이미지 높이 {img.shape[0]}px ≤ {int(TILE_H * 1.2)}px — 분할 무의미"}
                continue
            all_blocks += blocks
            txt = blocks_text(blocks)
            row["variants"][v] = {
                "n_blocks": len(blocks),
                "chars": len(txt),
                "stamp_phrases": stamp_phrases(txt),
                "stamp_numbers": stamp_numbers(txt),
                "ocr_text": txt,
                "findings": run_check(blocks, item["id"] + ".png", rules),
            }
        # A_full: 변형 합집합 (겹치는 박스는 한쪽만)
        merged = sort_reading_order(merge_blocks([all_blocks])) if all_blocks else []
        merged_text = blocks_text(merged)
        merged = [TextBlock(text=b.text, bbox=b.bbox, conf=b.conf, source="ocr", image="main",
                            height_px=b.height_px, variant="merged") for b in merged]
        doc_text, doc_sources = doc_text_for(item, label)
        native_blocks = [TextBlock(text=line, bbox=None, conf=100.0, source="native",
                                   image="page_html", variant="html")
                         for line in doc_text.splitlines() if line.strip()]
        meta = {item["id"]: {"alt": item.get("alt", ""),
                             "page_text_snippet": item.get("page_text_snippet", "")}}

        row["condition_A"] = {
            "n_blocks": (row["variants"].get("whole") or {}).get("n_blocks", 0),
            "stamp_phrases": (row["variants"].get("whole") or {}).get("stamp_phrases", []),
            "stamp_numbers": (row["variants"].get("whole") or {}).get("stamp_numbers", []),
            "findings": (row["variants"].get("whole") or {}).get("findings", []),
        }
        row["condition_A_full"] = {
            "n_blocks": len(merged),
            "stamp_phrases": stamp_phrases(merged_text),
            "stamp_numbers": stamp_numbers(merged_text),
            "rule_numbers_matched": rule_numbers_matched(merged_text, rules),
            "findings": run_check(merged, item["id"] + ".png", rules),
        }
        b_text = merged_text + "\n" + doc_text
        row["condition_B"] = {
            "doc_sources": doc_sources,
            "doc_chars": len(doc_text),
            "stamp_phrases": stamp_phrases(b_text),
            "stamp_numbers": stamp_numbers(b_text),
            "rule_numbers_matched": rule_numbers_matched(b_text, rules),
            "findings": run_check(merged + native_blocks, item["id"] + ".png", rules, metadata=meta),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
        del img
    return row


def sha256(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _item_worker(item, label, images_dir, variants, engine_name, conn):
    """항목 1건을 자식 프로세스에서 처리해 부모로 보낸다."""
    try:
        rules = load_yaml(str(RULES_PATH))
        engine = build_engine(engine_name)
        row = process_item(engine, item, label, Path(images_dir), variants, rules)
        row["engine_rec_model"] = getattr(engine, "rec_model", None)
        conn.send(("ok", row))
    except BaseException as e:                                 # noqa: BLE001
        conn.send(("error", f"{type(e).__name__}: {e}"))
    finally:
        conn.close()


def process_items(items, labels, images_dir, variants, engine_name, arc_ids=(), jobs=2,
                  timeout_s=1800) -> list:
    """항목들을 각각 별도 프로세스에서 처리한다(메모리 상한 고정 + 소수 병렬).

    자식 프로세스가 예고 없이 종료(OOM 등)해도 그 항목만 error 로 기록하고 계속 진행한다.
    반환 순서는 입력 순서와 같다.
    """
    ctx = mp.get_context("spawn")
    results, pending, running = {}, list(items), {}
    while pending or running:
        while pending and len(running) < max(1, jobs):
            it = pending.pop(0)
            vs = list(variants) + (["arc"] if it["id"] in arc_ids and "arc" not in variants else [])
            parent_conn, child_conn = ctx.Pipe(duplex=False)
            p = ctx.Process(target=_item_worker,
                            args=(it, labels[it["id"]], str(images_dir), vs, engine_name, child_conn))
            p.start()
            child_conn.close()
            running[it["id"]] = {"process": p, "conn": parent_conn, "item": it,
                                 "started": time.time(), "deadline": time.time() + timeout_s}
        time.sleep(0.2)
        for rid in list(running):
            r = running[rid]
            payload = None
            try:
                if r["conn"].poll(0):
                    payload = r["conn"].recv()
            except EOFError:
                payload = None
            if payload is None and r["process"].is_alive() and time.time() <= r["deadline"]:
                continue
            if payload is None and r["process"].is_alive():
                r["process"].terminate()
            r["process"].join(timeout=30)
            r["conn"].close()
            it = r["item"]
            base = {"id": rid, "insurer": it["insurer"], "segment": it["segment"],
                    "file": str(Path(images_dir) / Path(it["file"]).name),
                    "sha256_match": None, "variants": {}}
            if payload is None:
                results[rid] = dict(base, error=f"자식 프로세스 종료(exitcode={r['process'].exitcode}) — 결과 없음")
            elif payload[0] != "ok":
                results[rid] = dict(base, error=payload[1])
            else:
                results[rid] = payload[1]
            row = results[rid]
            print(f"[{len(results):2d}/{len(items)}] {rid:12s} {time.time() - r['started']:5.1f}s "
                  f"A={row.get('condition_A', {}).get('stamp_numbers')} "
                  f"A_full={row.get('condition_A_full', {}).get('stamp_numbers')} "
                  f"B={row.get('condition_B', {}).get('stamp_numbers')}"
                  + (f"  ERROR {row['error']}" if row.get("error") else ""), flush=True)
            del running[rid]
    return [results[it["id"]] for it in items]


# ---------------------------------------------------------------- 집계·출력

def build_metrics(rows, table):
    def by_id(rid):
        return next((r for r in rows if r["id"] == rid), None)

    def nums(rid, cond):
        row = by_id(rid)
        if row is None:
            return None
        if cond in ("A", "A_full", "B"):
            return row.get("condition_" + cond, {}).get("stamp_numbers") or []
        return (row.get("variants", {}).get(cond) or {}).get("stamp_numbers") or []

    def stamp(rid, cond):
        row = by_id(rid)
        if row is None:
            return None
        f = (row.get("condition_" + cond, {}).get("findings") if cond in ("A", "A_full", "B")
             else (row.get("variants", {}).get(cond) or {}).get("findings")) or []
        s = stamp_findings(f)
        return s[0] if s else None

    def brief(rid, cond):
        st = stamp(rid, cond) or {}
        return {"title": st.get("title"), "severity": st.get("severity"), "status": st.get("status"),
                "matched_text": st.get("matched_text")} if st else None

    return {
        "lina_nl_06_tall_tile": {
            "size": (by_id("lina_nl_06") or {}).get("size"),
            "whole_numbers": nums("lina_nl_06", "whole"),
            "tiles_numbers": nums("lina_nl_06", "tiles"),
            "whole_stamp": brief("lina_nl_06", "whole"),
            "tiles_stamp": brief("lina_nl_06", "tiles"),
            "whole_ocr_chars": ((by_id("lina_nl_06") or {}).get("variants", {}).get("whole") or {}).get("chars"),
            "tiles_ocr_chars": ((by_id("lina_nl_06") or {}).get("variants", {}).get("tiles") or {}).get("chars"),
        },
        "db_curved_stamp": {rid: {
            "whole_numbers": nums(rid, "whole"),
            "arc_numbers": nums(rid, "arc"),
            "whole_stamp": brief(rid, "whole"),
            "arc_stamp": brief(rid, "arc"),
            "arc_blocks": ((by_id(rid) or {}).get("variants", {}).get("arc") or {}).get("n_blocks"),
        } for rid in ("db_02", "db_03")},
        "html_only_stamp": {rid: {
            "text_location": (by_id(rid) or {}).get("text_location"),
            "A_numbers": nums(rid, "A"),
            "A_full_numbers": nums(rid, "A_full"),
            "B_numbers": nums(rid, "B"),
            "A_stamp": brief(rid, "A"),
            "A_full_stamp": brief(rid, "A_full"),
            "B_stamp": brief(rid, "B"),
        } for rid in ("lina_pc_01", "kb_01", "kb_02")},
        "two_stamps_one_page": {
            "id": "lina_nl_06",
            "image_stamp": "2026-M01674",
            "page_html_stamp": "2026-M00408",
            "A_full_numbers": nums("lina_nl_06", "A_full"),
            "B_numbers": nums("lina_nl_06", "B"),
            "B_stamp_finding": stamp("lina_nl_06", "B"),
        },
        # OCR 은 번호를 읽었는데 config/rules.yaml 의 number_patterns 가 그 형식을 파싱하지 못한 항목
        "rule_parse_gap": [
            {"id": t["id"], "numbers_read": t["B_numbers"],
             "rule_numbers_matched": t["rule_numbers_matched_B"] or [],
             "B_stamp": t["B_stamp"]}
            for t in table
            if t["B_numbers"] and not (t["rule_numbers_matched_B"] or [])
        ],
        "detection_by_condition": {
            "n_with_gt_stamp": sum(1 for t in table if t["gt_stamp_number"]),
            "A_whole": sum(1 for t in table if t["A_detected"]),
            "A_full": sum(1 for t in table if t["A_full_detected"]),
            "B": sum(1 for t in table if t["B_detected"]),
        },
    }


def main():
    ap = argparse.ArgumentParser(description="adv_ocr 비생명(손해보험) 19건 실측")
    ap.add_argument("--images", default=os.environ.get("NONLIFE_IMAGES_DIR", str(HERE / "images")))
    ap.add_argument("--out", default=str(HERE))
    ap.add_argument("--engine", default="rapidocr_onnxruntime",
                    choices=["rapidocr_onnxruntime", "paddle", "tesseract", "auto"])
    ap.add_argument("--variants", default="whole,tiles")
    ap.add_argument("--arc-ids", default=DEFAULT_ARC_IDS,
                    help="arc(곡선 심의필) 전처리를 적용할 항목 id 목록 (쉼표)")
    ap.add_argument("--jobs", type=int, default=2,
                    help="동시에 돌릴 항목 수(기본 2). 항목당 프로세스를 새로 띄워 메모리 상한을 고정한다.")
    ap.add_argument("--only", default="", help="지정한 id 만 실행(쉼표) — 부분 점검용")
    args = ap.parse_args()

    images_dir = Path(args.images)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    variants = [v.strip() for v in args.variants.split(",") if v.strip() in VARIANT_FUNCS]
    arc_ids = {s.strip() for s in args.arc_ids.split(",") if s.strip()}

    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    labels = {l["id"]: l for l in
              json.loads((HERE / "ground_truth_labels.json").read_text(encoding="utf-8"))["labels"]}
    rules = load_yaml(str(RULES_PATH))

    info = engine_info()
    engine_name = args.engine
    if engine_name == "auto":
        if not any(c.get("installed") for c in info["candidates"].values()):
            raise RuntimeError("설치된 OCR 엔진이 없습니다: " + json.dumps(info["candidates"], ensure_ascii=False))
        engine_name = next(c for c in ("rapidocr_onnxruntime", "paddle", "tesseract")
                           if info["candidates"].get(c, {}).get("installed"))
    info["selected"] = engine_name
    started = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))

    rows = process_items(manifest["items"] if not args.only else
                         [it for it in manifest["items"] if it["id"] in {s.strip() for s in args.only.split(",")}],
                         labels, images_dir, variants, engine_name,
                         arc_ids=arc_ids, jobs=max(1, args.jobs))

    def cond_nums(row, cond):
        if cond in ("A", "A_full", "B"):
            return row.get("condition_" + cond, {}).get("stamp_numbers") or []
        return (row.get("variants", {}).get(cond) or {}).get("stamp_numbers") or []

    def cond_stamp(row, cond):
        f = (row.get("condition_" + cond, {}).get("findings") if cond in ("A", "A_full", "B")
             else (row.get("variants", {}).get(cond) or {}).get("findings")) or []
        s = stamp_findings(f)
        return s[0] if s else None

    def hits(text, phrases):
        flat = re.sub(r"\s+", "", text or "")
        return sum(1 for p in phrases if re.sub(r"\s+", "", p) in flat)

    table = []
    for row in rows:
        phrases = row.get("ground_truth", {}).get("expected_keyphrases") or []
        whole_txt = (row.get("variants", {}).get("whole") or {}).get("ocr_text", "")
        tile_txt = (row.get("variants", {}).get("tiles") or {}).get("ocr_text", "")
        arc_txt = (row.get("variants", {}).get("arc") or {}).get("ocr_text", "")
        gt = row.get("ground_truth", {}).get("expected_stamp_number")
        a_nums, af_nums, b_nums = cond_nums(row, "A"), cond_nums(row, "A_full"), cond_nums(row, "B")
        table.append({
            "id": row["id"], "insurer": row["insurer"],
            "text_location": row.get("text_location"), "size": row.get("size"),
            "variants_applied": row.get("variants_applied"),
            "gt_stamp_number": gt,
            "whole_numbers": cond_nums(row, "whole"),
            "tiles_numbers": cond_nums(row, "tiles"),
            "arc_numbers": cond_nums(row, "arc"),
            "A_numbers": a_nums, "A_full_numbers": af_nums, "B_numbers": b_nums,
            "whole_stamp": (cond_stamp(row, "whole") or {}).get("title"),
            "tiles_stamp": (cond_stamp(row, "tiles") or {}).get("title"),
            "arc_stamp": (cond_stamp(row, "arc") or {}).get("title"),
            "A_stamp": (cond_stamp(row, "A") or {}).get("title"),
            "A_full_stamp": (cond_stamp(row, "A_full") or {}).get("title"),
            "B_stamp": (cond_stamp(row, "B") or {}).get("title"),
            "A_detected": bool(gt and core_number(gt) in [core_number(n) for n in a_nums]),
            "A_full_detected": bool(gt and core_number(gt) in [core_number(n) for n in af_nums]),
            "B_detected": bool(gt and core_number(gt) in [core_number(n) for n in b_nums]),
            "keyphrase_hits": {
                "whole": f"{hits(whole_txt, phrases)}/{len(phrases)}",
                "tiles": f"{hits(tile_txt, phrases)}/{len(phrases)}" if tile_txt else "미적용",
                "arc": f"{hits(arc_txt, phrases)}/{len(phrases)}" if arc_txt else "미적용",
            },
            "rule_numbers_matched_A_full": row.get("condition_A_full", {}).get("rule_numbers_matched"),
            "rule_numbers_matched_B": row.get("condition_B", {}).get("rule_numbers_matched"),
            "error": row.get("error"),
        })

    cond_overview = {}
    for cond in ["whole", "tiles", "arc"]:
        cond_overview[cond] = overview([x for row in rows
                                        for x in ((row.get("variants", {}).get(cond) or {}).get("findings") or [])])
    for cond in ["A", "A_full", "B"]:
        cond_overview[cond] = overview([x for row in rows
                                        for x in (row.get("condition_" + cond, {}).get("findings") or [])])

    metrics = build_metrics(rows, table)

    finished = dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))
    results = {
        "experiment": "adv_ocr_pilot_nonlife_20261216",
        "dataset": "라이나생명 10 + 라이나손해보험 3 + DB손해보험 3 + KB손해보험 2 + 삼성화재 1 = 19건",
        "engine": {"name": engine_name, "candidates": info["candidates"],
                   "rapidocr_rec_model": next((r.get("engine_rec_model") for r in rows
                                               if r.get("engine_rec_model")), None)},
        "rules_version": hashlib.sha256(RULES_PATH.read_bytes()).hexdigest()[:12],
        "today_fixed": TODAY.isoformat(),
        "preprocessing_variants": {
            "whole": "전체 이미지 1회 인식 (파일럿과 동일)",
            "tiles": f"세로 타일 높이 {TILE_H}px, 겹침 {TILE_OVERLAP}px, 원본 배율",
            "arc": (f"하단 {ARC_BAND_RATIO:.0%}(최대 {ARC_BAND_MAX}px) 띠를 폭 {ARC_CELL_W}px·간격 "
                    f"{ARC_STRIDE}px·높이 {ARC_ROW_H}px 조각으로 잘라 {ARC_SCALE:g}배 확대"
                    f"(빈 조각 std<{ARC_EMPTY_STD} 생략), 적용 항목: {sorted(arc_ids)}"),
        },
        "conditions": {
            "A": "whole OCR 단독 (이미지 단독·파일럿과 같은 방식)",
            "A_full": "이미지 단독 최선 (whole+tiles(+arc) 합집합, alt·HTML 미사용)",
            "B": "A_full + 페이지 HTML 텍스트(alt·page_text_snippet·푸터 심의필) 결합",
        },
        "items": rows,
        "table": table,
        "condition_overview": cond_overview,
        "metrics": metrics,
    }
    res_path = out / "pilot_results.json"
    res_path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")

    git_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT),
                              capture_output=True, text=True).stdout.strip()
    meta = {
        "run_started_at_kst": started.isoformat(timespec="seconds"),
        "run_finished_at_kst": finished.isoformat(timespec="seconds"),
        "duration_seconds": round((finished - started).total_seconds(), 1),
        "git_head": git_head,
        "git_dirty": bool(subprocess.run(["git", "status", "--porcelain"], cwd=str(ROOT),
                                         capture_output=True, text=True).stdout.strip()),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "engine": results["engine"],
        "rules_version_sha12": results["rules_version"],
        "preprocessing_variants": results["preprocessing_variants"],
        "execution": f"항목당 자식 프로세스(spawn), 동시 {max(1, args.jobs)}개 — 메모리 상한을 이미지 1장으로 고정",
        "input_images_dir": str(images_dir),
        "input_images_sha256_matched": all(r.get("sha256_match") for r in rows),
        "input_images_count": len(rows),
        "output_files": {},
        "environment_notes": [
            "이 실행 환경은 Linux(해외 IP)이다. OCR 은 rapidocr_onnxruntime + PaddlePaddle 공식 "
            "korean_PP-OCRv5_mobile_rec ONNX 모델로 돌렸다 — 파일럿 12건(pilot_20261216)과 같은 엔진·같은 모델이다.",
            "저장소 기본 엔진은 PaddleOCR(paddlepaddle+paddleocr; Dockerfile·scripts/run_docker.sh 가 설치)이다. "
            "같은 스크립트에 --engine paddle 로 재실행하면 engine 항목이 달라지므로, 엔진별 결과는 같은 표에 섞지 말고 별도 실측으로 기록한다.",
            "기준일은 수집일 2026-12-16 으로 고정했다(today 고정 — 심의 유효기간 판정 재현용).",
            "곡선(원호) 심의필·타일 분할은 별도 OCR 모델이 아니라 '같은 엔진에 넣는 이미지 조각'만 바꾼 조건이다.",
            "조각(tile/arc) 인식에서는 엔진의 1.5배 보조 패스를 끄고(조각 자체를 확대·분할), arc 는 빈 조각(std<8)을 건너뛴다 — 조각별 설정은 preprocessing_variants 에 기록.",
            "2250x7257 초장형을 포함한 여러 장을 한 프로세스에서 연속 처리하면 메모리가 누적되어 4GB 환경에서 강제 종료되므로, 항목마다 자식 프로세스를 새로 띄운다.",
        ],
    }
    summary_path = out / "pilot_summary.md"
    if summary_path.exists():
        meta["output_files"]["pilot_summary.md"] = sha256(str(summary_path))
    meta["output_files"]["pilot_results.json"] = sha256(str(res_path))
    (out / "run_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n완료:", res_path)
    print("심의번호 검출(gt 5건 기준) — A:", metrics["detection_by_condition"]["A_whole"],
          "/ A_full:", metrics["detection_by_condition"]["A_full"],
          "/ B:", metrics["detection_by_condition"]["B"])


if __name__ == "__main__":
    main()
