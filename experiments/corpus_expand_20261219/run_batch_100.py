# -*- coding: utf-8 -*-
"""corpus_expand_20261219 — 새 표본 100건 일괄 검수 배치 (군 A official 50 + 군 B sns_ga 50).

집 PC(C:\\work\\open_adv_ocr)에서 PaddleOCR(기본)로 두 군을 `adreview.runner.run_check` 로
일괄 검수하고, 논문용 비교 요약(`out/summary_100.json`, `out/summary_100.md`)을 만든다.

  python experiments\\corpus_expand_20261219\\run_batch_100.py
  python experiments\\corpus_expand_20261219\\run_batch_100.py --engine tesseract
  python experiments\\corpus_expand_20261219\\run_batch_100.py --limit 3      # 스모크(군별 3건씩)

출력 (기본 `experiments/corpus_expand_20261219/out/`, .gitignore 제외 대상)
  out/official/{report.html, result.json, result.xlsx, criteria.json, images/}   ← 군 A
  out/sns_ga/  {report.html, result.json, result.xlsx, criteria.json, images/}   ← 군 B
  out/summary_100.json   기계용 집계(군별 건수·판정 분포·규칙 빈도·비교표)
  out/summary_100.md     논문용 요약 표
  (경로는 저장소 기준 상대 경로 `experiments/corpus_expand_20261219/out/...`)

설계 메모
  - 한 군을 `--chunk-size`(기본 25)건씩 나눠 **청크마다 새 하위 파이썬 프로세스**에서 run_check 로
    처리한다. OCR 모델은 이미지 50장을 한 프로세스에서 연속 처리하면 메모리가 누적되어 4GB 환경에서
    OS 가 프로세스를 강제 종료(kill)하는 일이 실측됐다(이 저장소의 pilot_nonlife 도 같은 이유로
    항목당 자식 프로세스를 쓴다). 청크 단위 프로세스로 메모리를 비우고, 한 청크가 죽어도 다른 청크와
    다른 군, 요약은 남는다.
  - 청크 결과(result.json)는 부모가 합쳐 군 단위 `out/<group>/{result.json, report.html, result.xlsx,
    criteria.json, images/}` 로 다시 쓴다(adreview.report 함수를 그대로 사용).
  - run_check 는 파일별 `extract_any`(OCR) 예외를 안에서 잡아 `errors` 에 넣고 계속 진행하므로,
    한 이미지에서 OCR/디코딩이 실패해도 그 청크의 나머지는 그대로 처리된다.
  - 청크 하위 프로세스가 비정상 종료(예외·OOM kill·시간 초과)하면 그 청크의 파일만 파일별 하위
    프로세스로 분리 재시도해 성공분을 모으고, 실패한 파일은 errors 에 남긴다.
  - 요약에는 규칙 ID·건수만 기록하고 OCR 원문/매칭 문구는 저장하지 않는다(전화번호 등 개인정보 보호).
    원문·매칭 문구가 필요한 상세는 같은 실행이 만든 `out/<group>/result.json`·`report.html` 을 본다.
  - 이미지 형식: adreview.extract.IMAGE_EXTS 에 .gif 가 포함되어 있고(첫 프레임을 PIL 로 읽음)
    이 배치의 meritz_14.gif 도 그대로 처리된다 — 별도 변환 없음.

엔진
  paddle    : 기본. 저장소 기본 엔진(PaddleOCR PP-OCRv5, models/ 폴더 또는 --ocr-opts).
  tesseract : 폴백. pytesseract + tesseract 바이너리(kor) 필요.
  rapidocr  : 이 서버(Linux, libgomp 없음·pytesseract 없음)의 스모크 테스트용.
              `verify_rule_v2_offline.py` 와 같은 rapidocr_onnxruntime + 로컬 한국어 모델
              (~/.cache/adv_ocr_ko/korean_PP-OCRv5_mobile_rec.onnx)을 쓴다. 논문 수치용은 paddle 로 돌린다.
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
import time
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent                 # experiments/corpus_expand_20261219
ROOT = HERE.parents[1]                                 # 저장소 루트
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif"}
GROUPS = [
    ("official", "군 A — 보험사 공식 배너/카드"),
    ("sns_ga", "군 B — SNS·GA(네이버 블로그) 광고"),
]
STATUS_ORDER = ("review", "ok", "info")
STATUS_KO = {"review": "검토 필요", "ok": "확인됨", "info": "참고"}
SEVERITY_ORDER = ("high", "medium", "low")
SEVERITY_KO = {"high": "높음", "medium": "중간", "low": "낮음"}
MARK_ORDER = ("○", "×", "△", "?", "-")
MARK_KO = {"○": "적합", "×": "부적합", "△": "미흡", "?": "담당자 확인", "-": "해당 없음"}


# ----------------------------------------------------------------------------
# OCR 엔진
# ----------------------------------------------------------------------------
class RapidOCREngine:
    """이 서버 스모크 테스트용 — verify_rule_v2_offline.py 와 같은 rapidocr + 로컬 한국어 모델."""

    name = "rapidocr_onnxruntime"

    def __init__(self):
        from rapidocr_onnxruntime import RapidOCR
        cache = Path(os.environ.get("ADREVIEW_OCR_CACHE", Path.home() / ".cache" / "adv_ocr_ko"))
        rec = cache / "korean_PP-OCRv5_mobile_rec.onnx"
        keys = cache / "korean_dict.txt"
        if not (rec.exists() and keys.exists()):
            raise FileNotFoundError(
                f"한국어 OCR 모델이 없습니다: {cache} (rapidocr 는 스모크 테스트용이며, "
                "논문 수치용은 --engine paddle 로 실행하세요)")
        self._ocr = RapidOCR(rec_model_path=str(rec), rec_keys_path=str(keys))

    def recognize(self, image_path: str) -> list:
        import cv2

        from adreview.models import TextBlock
        from adreview.ocr import load_bgr, merge_blocks, sort_reading_order

        img = load_bgr(image_path)
        _h, w = img.shape[:2]

        def run(mat, scale, variant):
            res, _ = self._ocr(mat)
            out = []
            for item in (res or []):
                box, text, conf = item[0], str(item[1]), float(item[2])
                xs, ys = [p[0] for p in box], [p[1] for p in box]
                x0, x1 = min(xs) / scale, max(xs) / scale
                y0, y1 = min(ys) / scale, max(ys) / scale
                if not text.strip():
                    continue
                out.append(TextBlock(text=text, bbox=(x0, y0, x1, y1), conf=conf * 100,
                                     source="ocr", height_px=(y1 - y0), variant=variant))
            return out

        groups = [run(img, 1.0, "rapid")]
        if w < 1200:
            groups.append(run(cv2.resize(img, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC),
                              1.5, "rapid-x1.5"))
        return sort_reading_order(merge_blocks(groups) if len(groups) > 1 else groups[0])


def build_ocr_engine(name: str, ocr_opts: str):
    opts = json.loads(ocr_opts) if ocr_opts else {}
    if name == "rapidocr":
        return RapidOCREngine()
    from adreview.ocr import build_engine as _build
    return _build(name, opts)


def _engine_hint(name: str) -> str:
    return {
        "tesseract": "pip install pytesseract 및 tesseract 바이너리(+kor traineddata) 설치가 필요합니다.",
        "paddle": "pip install paddlepaddle paddleocr 및 모델 파일 반입(저장소 models/ 또는 --ocr-opts)이 필요합니다.",
    }.get(name, "")


# ----------------------------------------------------------------------------
# 파일 목록·청크 나누기·결과 읽기
# ----------------------------------------------------------------------------
def list_group_images(group_dir: Path) -> list:
    if not group_dir.exists():
        return []
    files = [p for p in group_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
    return sorted(files, key=lambda p: p.name.lower())


def _selected_files(group_dir: Path, limit: int) -> tuple:
    all_files = list_group_images(group_dir)
    files = all_files[:limit] if limit else all_files
    return files, len(all_files)


def _chunk_slices(files: list, chunk_size: int) -> list:
    if not chunk_size or chunk_size <= 0:
        return [list(files)] if files else []
    return [files[i:i + chunk_size] for i in range(0, len(files), chunk_size)]


def _read_result(path: Path) -> list:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return []
    return data if isinstance(data, list) else []


def _write_meta(path: Path, meta: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_meta(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        return {}


def _dirs(args) -> dict:
    return {"official": Path(args.official_dir), "sns_ga": Path(args.sns_dir)}


# ----------------------------------------------------------------------------
# 한 청크를 이 프로세스 안에서 run_check 로 실행 (하위 프로세스 안 + 단위 테스트에서 사용)
# ----------------------------------------------------------------------------
def run_group_inproc(engine, files: list, group_out: Path, args, today, log) -> dict:
    """한 파일 묶음(청크)을 run_check 로 일괄 실행. 묶음 전체가 예외로 멈추면 파일별 분리 실행으로 재시도한다."""
    from adreview.runner import run_check

    group_out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if not files:
        return {"mode": "empty", "ok": False, "entries": [], "errors": ["이미지 파일이 없습니다."],
                "duration_s": 0.0, "result_path": ""}
    try:
        r = run_check([str(f) for f in files], str(group_out), engine, args.rules, args.master,
                      args.checklist, today=today, log=log)
        entries = _read_result(group_out / "result.json")
        return {"mode": "group", "ok": bool(r.get("ok")), "entries": entries,
                "errors": list(r.get("errors") or []),
                "duration_s": round(time.time() - t0, 1),
                "result_path": str(group_out / "result.json") if entries else ""}
    except Exception as e:                                  # noqa: BLE001
        log(f"[경고] 묶음 일괄 실행 중 예외: {type(e).__name__}: {e} — 파일별 분리 실행으로 재시도합니다.")

    entries, errors = [], []
    iso_root = group_out / "_isolated"
    for i, f in enumerate(files, 1):
        d = iso_root / f.stem
        ok = False
        try:
            r = run_check([str(f)], str(d), engine, args.rules, args.master, args.checklist,
                          today=today, log=lambda *_: None)
            part = _read_result(d / "result.json")
            if r.get("ok") and part:
                entries.extend(part)
                ok = True
            errors.extend(r.get("errors") or [])
            if not r.get("ok") and not r.get("errors"):
                errors.append(f"{f.name}: 처리 결과 없음")
        except Exception as e2:                             # noqa: BLE001
            errors.append(f"{f.name}: {type(e2).__name__}: {e2}")
        log(f"  [분리 {i}/{len(files)}] {f.name} → {'ok' if ok else '실패'}")
    if entries:
        (group_out / "result.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    return {"mode": "isolated", "ok": bool(entries), "entries": entries, "errors": errors,
            "duration_s": round(time.time() - t0, 1),
            "result_path": str(group_out / "result.json") if entries else ""}


# ----------------------------------------------------------------------------
# 하위 프로세스 진입점
# ----------------------------------------------------------------------------
def _build_engine_or_meta(args) -> tuple:
    """엔진을 만든다. 실패하면 (None, meta_dict) 을 돌려준다."""
    try:
        return build_ocr_engine(args.engine, args.ocr_opts), None
    except ImportError as e:
        msg = f"OCR 엔진 '{args.engine}' 초기화 실패(ImportError): {e} — {_engine_hint(args.engine)}"
    except Exception as e:                                  # noqa: BLE001
        msg = f"OCR 엔진 '{args.engine}' 초기화 실패({type(e).__name__}): {e}"
    return None, {"ok": False, "engine_error": True, "mode": "error", "duration_s": 0.0, "errors": [msg]}


def run_internal_chunk(key: str, index: int, args, today, out_dir: Path) -> int:
    """하위 프로세스 진입점: 한 군의 index번째 청크를 run_check 로 실행하고 out/<group>/_chunks/chunk_XX 에 쓴다."""
    files_all, _n = _selected_files(_dirs(args)[key], args.limit)
    chunks = _chunk_slices(files_all, args.chunk_size)
    chunk_dir = out_dir / key / "_chunks" / f"chunk_{index:02d}"
    chunk_dir.mkdir(parents=True, exist_ok=True)
    meta_path = chunk_dir / "_chunk_meta.json"
    files = chunks[index - 1] if 1 <= index <= len(chunks) else []

    def log(msg: str) -> None:
        print(msg, flush=True)

    engine, err_meta = _build_engine_or_meta(args)
    if err_meta is not None:
        _write_meta(meta_path, err_meta)
        print(f"[오류] {err_meta['errors'][0]}", flush=True)
        return 2

    gres = run_group_inproc(engine, files, chunk_dir, args, today, log)
    meta = {"ok": bool(gres["ok"]), "mode": gres["mode"], "errors": list(gres["errors"]),
            "duration_s": gres["duration_s"], "engine": getattr(engine, "name", args.engine),
            "chunk_index": index, "n_files": len(files)}
    _write_meta(meta_path, meta)
    return 0 if gres["ok"] else 1


def run_internal_item(file_path: str, args, today, out_dir: Path) -> int:
    """하위 프로세스 진입점(분리 재시도): 이미지 1장만 run_check 로 처리해 out_dir 에 결과를 쓴다."""
    from adreview.runner import run_check

    engine, err_meta = _build_engine_or_meta(args)
    if err_meta is not None:
        print(f"[오류] {err_meta['errors'][0]}", flush=True)
        return 2
    try:
        r = run_check([str(file_path)], str(out_dir), engine, args.rules, args.master, args.checklist,
                      today=today, log=lambda *_: None)
        return 0 if r.get("ok") else 1
    except Exception as e:                                  # noqa: BLE001
        print(f"[오류] {Path(file_path).name}: {type(e).__name__}: {e}", flush=True)
        return 1


# ----------------------------------------------------------------------------
# 부모 프로세스: 청크 하위 프로세스 오케스트레이션 + 청크 결과 합치기
# ----------------------------------------------------------------------------
def _child_common_args(args, today) -> list:
    common = ["--out", str(args.out), "--official-dir", str(args.official_dir), "--sns-dir", str(args.sns_dir),
              "--rules", str(args.rules), "--master", str(args.master), "--checklist", str(args.checklist),
              "--engine", args.engine, "--limit", str(args.limit), "--today", str(today),
              "--chunk-size", str(args.chunk_size)]
    if args.ocr_opts:
        common += ["--ocr-opts", args.ocr_opts]
    if getattr(args, "group_timeout", 0):
        common += ["--group-timeout", str(args.group_timeout)]
    return common


def _isolate_items_subprocess(key: str, files: list, args, today, out_dir: Path, log) -> tuple:
    """청크 하위 프로세스가 비정상 종료했을 때: 그 청크의 파일마다 새 하위 프로세스를 띄워 성공분만 모은다."""
    iso_root = out_dir / key / "_isolated"
    entries, errors = [], []
    for i, f in enumerate(files, 1):
        d = iso_root / f.stem
        cmd = [sys.executable, str(Path(__file__).resolve()), "--internal-item", str(f),
               "--item-out", str(d)] + _child_common_args(args, today)
        t0 = time.time()
        try:
            rc = subprocess.run(cmd, timeout=args.group_timeout or None).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
        part = _read_result(d / "result.json")
        if rc == 0 and part:
            entries.extend(part)
            log(f"  [분리 {i}/{len(files)}] {f.name} → ok ({time.time() - t0:.1f}s)")
        else:
            errors.append(f"{f.name}: 파일별 분리 실행 실패(exit={rc})")
            log(f"  [분리 {i}/{len(files)}] {f.name} → 실패(exit={rc})")
    return entries, errors


def _reconstruct_results(entries: list, image_paths: dict, group_dir: Path) -> list:
    """result.json 항목(dict)을 adreview.checks.FileResult 로 되살려 report 함수에 넘긴다(청크 합치기용)."""
    from adreview.checks import FileResult
    from adreview.checklist import ChecklistRow
    from adreview.models import AdPage, Finding, TextBlock

    out = []
    for e in entries:
        pages = []
        for pd in e.get("pages") or []:
            pid = pd.get("page") or ""
            if " / " in pid:
                f_name, label = pid.rsplit(" / ", 1)
            else:
                f_name, label = (e.get("file") or ""), pid
            blocks = []
            for b in pd.get("blocks") or []:
                bd = dict(b)
                if isinstance(bd.get("bbox"), list):
                    bd["bbox"] = tuple(bd["bbox"])
                blocks.append(TextBlock(**bd))
            img = image_paths.get(f_name) or image_paths.get(e.get("file")) or (group_dir / f_name)
            pages.append(AdPage(file=f_name, label=label, images={"main": str(img)}, blocks=blocks,
                                warnings=list(pd.get("warnings") or [])))
        findings = []
        for fd in e.get("findings") or []:
            d = dict(fd)
            if isinstance(d.get("bbox"), list):
                d["bbox"] = tuple(d["bbox"])
            findings.append(Finding(**d))
        rows = [ChecklistRow(**cd) for cd in (e.get("checklist") or [])]
        out.append(FileResult(file=e.get("file") or "", pages=pages, findings=findings,
                              products=list(e.get("products") or []),
                              product_types=list(e.get("product_types") or []),
                              skipped_rules=list(e.get("skipped_rules") or []),
                              checklist=rows,
                              feedback=[tuple(x) for x in (e.get("feedback") or [])]))
    return out


def write_merged_group_outputs(entries: list, files: list, group_out: Path, args) -> dict:
    """청크별 결과를 합쳐 군 단위 report.html / result.json / result.xlsx / criteria.json/images 를 쓴다."""
    from adreview.checks import load_yaml
    from adreview.criteria import describe
    from adreview.report import annotate_images, write_html, write_json, write_xlsx

    group_out.mkdir(parents=True, exist_ok=True)
    image_paths = {f.name: f for f in files}
    results = _reconstruct_results(entries, image_paths, group_out)
    maps = {}
    for r in results:
        maps.update(annotate_images(r, str(group_out / "images")))
    rules = load_yaml(args.rules)
    master = load_yaml(args.master) if args.master and os.path.exists(args.master) else {}
    cl_cfg = load_yaml(args.checklist) if args.checklist and os.path.exists(args.checklist) else None
    crit = describe(rules, cl_cfg or {}, master,
                    {"rules": args.rules, "checklist": args.checklist, "master": args.master})
    paths = {"html": write_html(results, str(group_out), maps, criteria=crit),
             "json": write_json(results, str(group_out), criteria=crit),
             "xlsx": write_xlsx(results, str(group_out), criteria=crit)}
    return paths


def run_group_chunked(key: str, args, today, out_dir: Path, log) -> dict:
    """한 군을 청크 하위 프로세스들로 처리하고, 청크 결과를 합쳐 군 단위 출력물을 만든다."""
    group_out = out_dir / key
    group_out.mkdir(parents=True, exist_ok=True)
    files_all, n_avail = _selected_files(_dirs(args)[key], args.limit)
    files_chunks = _chunk_slices(files_all, args.chunk_size)
    if not files_all:
        return {"mode": "empty", "ok": False, "entries": [], "errors": ["이미지 파일이 없습니다."],
                "duration_s": 0.0, "result_path": "", "engine": None}

    all_entries, errors, modes = [], [], []
    engine_name, t0 = None, time.time()
    for ci, chunk in enumerate(files_chunks, 1):
        chunk_dir = group_out / "_chunks" / f"chunk_{ci:02d}"
        chunk_dir.mkdir(parents=True, exist_ok=True)
        meta_path = chunk_dir / "_chunk_meta.json"
        if meta_path.exists():
            meta_path.unlink()
        log(f"--- 청크 {ci}/{len(files_chunks)} ({len(chunk)}건: {chunk[0].name} … {chunk[-1].name}) ---")
        cmd = ([sys.executable, str(Path(__file__).resolve()), "--internal-chunk", key,
                "--chunk-index", str(ci)] + _child_common_args(args, today))
        ct0 = time.time()
        try:
            rc = subprocess.run(cmd, timeout=args.group_timeout or None).returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
        meta = _read_meta(meta_path)
        if meta.get("engine_error"):
            return {"mode": "error", "ok": False, "entries": [], "errors": list(meta.get("errors") or []),
                    "duration_s": round(time.time() - ct0, 1), "result_path": "", "engine": None,
                    "engine_error": True}
        if meta.get("engine"):
            engine_name = meta["engine"]
        if rc == 0 and meta.get("ok"):
            part = _read_result(chunk_dir / "result.json")
            all_entries.extend(part)
            errors.extend(meta.get("errors") or [])
            modes.append(meta.get("mode", "group"))
            log(f"  → 청크 {ci} 완료: {len(part)}/{len(chunk)}건 · {meta.get('duration_s', round(time.time() - ct0, 1))}s")
            continue

        # 청크 하위 프로세스 비정상 종료 → 이 청크의 파일만 분리 재시도
        why = meta.get("errors") or [f"청크 {ci} 하위 프로세스 비정상 종료(exit={rc}) — 메모리 부족(OOM) kill 가능"]
        log(f"[경고] 청크 {ci} 실패(exit={rc}): {'; '.join(map(str, why))[:300]} → 파일별 분리 재시도")
        entries, iso_errors = _isolate_items_subprocess(key, chunk, args, today, out_dir, log)
        all_entries.extend(entries)
        errors.extend(why + iso_errors)
        modes.append("isolated-subprocess")

    paths = {}
    if all_entries:
        paths = write_merged_group_outputs(all_entries, files_all, group_out, args)
    mode = "chunked:" + ("+".join(sorted(set(modes))) if modes else "empty")
    chunk_meta = out_dir / key / "_chunks" / "chunks.json"
    _write_meta(chunk_meta, {"chunk_size": args.chunk_size, "chunks": len(files_chunks),
                             "modes": modes, "engine": engine_name})
    return {"mode": mode, "ok": bool(all_entries), "entries": all_entries, "errors": errors,
            "duration_s": round(time.time() - t0, 1),
            "result_path": paths.get("json", ""), "engine": engine_name, "paths": paths,
            "n_chunks": len(files_chunks)}


# ----------------------------------------------------------------------------
# 규칙 이름표 (요약에 규칙 ID·이름만 남기기 위함 — 매칭 문구·OCR 원문은 저장하지 않음)
# ----------------------------------------------------------------------------
def load_rule_names(rules_path: Path) -> dict:
    from adreview.checks import load_yaml

    rules = load_yaml(str(rules_path))
    names: dict = {}
    for r in rules.get("required_phrases") or []:
        names[r["id"]] = f"필수 문구: {r.get('name', r['id'])}"
    for r in rules.get("prohibited_expressions") or []:
        note = (r.get("note") or "").split(" - ")[0].strip()
        names[r["id"]] = f"금지·주의 표현: {note or r['id']}"
    for r in rules.get("conditional_checks") or []:
        names[r.get("id", "")] = f"조건부 고지: {r.get('name', r.get('id', ''))}"
    rr = rules.get("return_rate_claim") or {}
    if rr.get("rule_id"):
        names[rr["rule_id"]] = "금지·주의 표현: 환급률·수익률 수치 강조"
    ic = rules.get("identity_check") or {}
    if ic.get("rule_id"):
        names[ic["rule_id"]] = f"필수 문구: {ic.get('name', '보험회사·상품명·모집인 표기')}"
    names.setdefault("STAMP-001", "심의필(준법감시인 확인필) 문구·번호·유효기간")
    names.setdefault("META-001", "alt 텍스트와 이미지 인쇄 날짜 불일치")
    names.setdefault("VIS-001", "유의·단서 문구 글자 크기 작음")
    names.setdefault("OCR-000", "OCR 텍스트를 전혀 추출하지 못함")
    names.setdefault("OCR-001", "OCR 평균 신뢰도 낮음")
    names.setdefault("OCR-002", "숫자 포함 문구 OCR 신뢰도 낮음")
    names.setdefault("SYS-WARN", "처리 경고")
    names.setdefault("SYS-PRODUCT", "상품 식별 실패 — 수치 대조 생략")
    return names


# ----------------------------------------------------------------------------
# 집계
# ----------------------------------------------------------------------------
def _pct(n: int, d: int) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def _rule_sort_key(rid: str):
    m = re.match(r"([A-Z]+)-(\d+)", rid or "")
    return (m.group(1), int(m.group(2)), "") if m else (rid or "", 0, "")


def compute_group_stats(entries: list, files: list, errors: list, rule_names: dict,
                        duration_s: float, mode: str) -> dict:
    n_selected, n_processed = len(files), len(entries)
    status_cnt, sev_cnt, cat_cnt, marks = Counter(), Counter(), Counter(), Counter()
    rule_review_files = defaultdict(set)
    rule_review_cnt = Counter()
    rule_ok_files = defaultdict(set)
    rule_ok_cnt = Counter()
    rule_cat: dict = {}
    ocr_text_files = zero_text_files = 0
    blocks_sum = chars_sum = 0
    conf_sum, conf_n = 0.0, 0
    review_any = high_any = 0

    for e in entries:
        fname = e.get("file") or ""
        blocks = [b for p in (e.get("pages") or []) for b in (p.get("blocks") or [])]
        ocr_texts = [(b.get("text") or "").strip() for b in blocks if (b.get("source") or "ocr") == "ocr"]
        ocr_texts = [t for t in ocr_texts if t]
        blocks_sum += len(ocr_texts)
        chars_sum += sum(len(t) for t in ocr_texts)
        if ocr_texts:
            ocr_text_files += 1
        else:
            zero_text_files += 1
        for b in blocks:
            if (b.get("source") or "ocr") == "ocr" and (b.get("text") or "").strip() and b.get("conf") is not None:
                conf_sum += float(b["conf"])
                conf_n += 1

        fs = e.get("findings") or []
        rev = [f for f in fs if f.get("status") == "review"]
        if rev:
            review_any += 1
        if any(f.get("severity") == "high" for f in rev):
            high_any += 1
        for f in fs:
            st = f.get("status") or "?"
            rid = f.get("rule_id") or "?"
            status_cnt[st] += 1
            if st == "review":
                sev_cnt[f.get("severity") or "?"] += 1
                cat_cnt[f.get("category") or "?"] += 1
                rule_review_files[rid].add(fname)
                rule_review_cnt[rid] += 1
                rule_cat.setdefault(rid, f.get("category") or "")
            elif st == "ok":
                rule_ok_files[rid].add(fname)
                rule_ok_cnt[rid] += 1
        for row in e.get("checklist") or []:
            marks[row.get("mark") or "?"] += 1

    rules_review = []
    for rid in sorted(rule_review_files, key=lambda r: (-len(rule_review_files[r]), -rule_review_cnt[r], r)):
        n_f = len(rule_review_files[rid])
        rules_review.append({
            "rule_id": rid,
            "name": rule_names.get(rid, rid),
            "category": rule_cat.get(rid, ""),
            "files": n_f,
            "findings": rule_review_cnt[rid],
            "pct": _pct(n_f, n_processed),
            "ok_files": len(rule_ok_files.get(rid, set())),
        })

    findings_status = {k: status_cnt.get(k, 0) for k in STATUS_ORDER}
    for k, v in status_cnt.items():
        if k not in findings_status:
            findings_status[k] = v
    return {
        "n_selected": n_selected,
        "n_processed": n_processed,
        "n_failed": max(0, n_selected - n_processed),
        "ocr_text_extracted": ocr_text_files,
        "ocr_text_zero": zero_text_files,
        "ocr_text_extracted_pct": _pct(ocr_text_files, n_processed),
        "ocr_blocks_total": blocks_sum,
        "ocr_blocks_mean": round(blocks_sum / n_processed, 1) if n_processed else 0.0,
        "ocr_chars_mean": round(chars_sum / n_processed, 1) if n_processed else 0.0,
        "ocr_conf_mean": round(conf_sum / conf_n, 1) if conf_n else None,
        "findings_total": sum(status_cnt.values()),
        "findings_status": findings_status,
        "review_by_severity": {k: sev_cnt.get(k, 0) for k in SEVERITY_ORDER},
        "review_by_category": dict(sorted(cat_cnt.items())),
        "files_with_review": review_any,
        "files_with_high_review": high_any,
        "checklist_marks": {k: marks.get(k, 0) for k in MARK_ORDER},
        "checklist_rows_total": sum(marks.values()),
        "top_rules": rules_review[:5],
        "rules_review": rules_review,
        "errors": list(errors),
        "duration_s": duration_s,
        "mode": mode,
    }


def build_comparison(g_a: dict, g_b: dict) -> dict:
    comb: dict = {}
    for key, g in (("official", g_a), ("sns_ga", g_b)):
        for r in g["rules_review"]:
            c = comb.setdefault(r["rule_id"], {
                "rule_id": r["rule_id"], "name": r["name"], "category": r["category"],
                "official_files": 0, "sns_ga_files": 0, "files_total": 0, "findings_total": 0})
            c[f"{key}_files"] = r["files"]
            c["findings_total"] += r["findings"]
    for c in comb.values():
        c["files_total"] = c["official_files"] + c["sns_ga_files"]
    top5 = sorted(comb.values(), key=lambda c: (-c["files_total"], -c["findings_total"], c["rule_id"]))[:5]
    top5 = [dict(c, rank=i) for i, c in enumerate(top5, 1)]

    def rows_for(cat: str) -> list:
        ids = set()
        for g in (g_a, g_b):
            for r in g["rules_review"]:
                if r["category"] == cat:
                    ids.add(r["rule_id"])
        out = []
        for rid in sorted(ids, key=_rule_sort_key):
            ra = next((r for r in g_a["rules_review"] if r["rule_id"] == rid), None) or {}
            rb = next((r for r in g_b["rules_review"] if r["rule_id"] == rid), None) or {}
            af, bf = ra.get("files", 0), rb.get("files", 0)
            ap, bp = _pct(af, g_a["n_processed"]), _pct(bf, g_b["n_processed"])
            out.append({
                "rule_id": rid,
                "name": ra.get("name") or rb.get("name") or rid,
                "official_files": af, "official_pct": ap,
                "official_ok_files": ra.get("ok_files", 0),
                "sns_ga_files": bf, "sns_ga_pct": bp,
                "sns_ga_ok_files": rb.get("ok_files", 0),
                "diff_pct": round(bp - ap, 1),
            })
        return out

    return {
        "top5_rules": top5,
        "required_phrase_missing": rows_for("required"),
        "prohibited_expression": rows_for("prohibited"),
    }


# ----------------------------------------------------------------------------
# 요약(md)
# ----------------------------------------------------------------------------
def _md_table(headers: list, rows: list) -> list:
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return out


def render_markdown(summary: dict) -> str:
    g_a, g_b = summary["groups"]["official"], summary["groups"]["sns_ga"]
    cmp_ = summary["comparison"]
    L: list = []
    L.append("# corpus_expand_20261219 — 새 표본 100건 일괄 검수 요약 (규칙 기반 OCR 1차 점검)")
    L.append("")
    L.append(f"- 생성 시각: {summary['generated_at']}")
    L.append(f"- OCR 엔진: `{summary['engine']['selected']}`"
             + (f" (ocr_opts={summary['engine']['ocr_opts']})" if summary["engine"].get("ocr_opts") else ""))
    L.append(f"- 적용 기준: rules.yaml sha256 앞 12자리 `{summary['rules_sha256_12']}` · "
             f"기준일(today) {summary['today']}")
    L.append(f"- 실행 범위: 군별 limit={summary['limit'] or '전체(0)'} · "
             f"official {g_a['n_selected']}/{g_a['n_available']}건, sns_ga {g_b['n_selected']}/{g_b['n_available']}건 · "
             f"청크 크기 {summary.get('chunk_size') or '한 번에'}")
    if summary.get("git_head"):
        L.append(f"- 실행 커밋: `{summary['git_head']}`")
    L.append("- 단위: 군 A = 보험사 공식 배너/카드(`official/`), 군 B = SNS·GA 네이버 블로그 광고(`sns_ga/`).")
    L.append("- **주의**: 아래 '검토 필요(review)'는 규칙 기반 1차 점검의 후보이며 위반 확정이 아니다. "
             "OCR 누락·오인식으로 인한 오탐이 있을 수 있다. '파일 수'는 해당 규칙이 그 광고물에서 1건 이상 "
             "review 로 걸린 파일 수, '%'는 처리된 파일 수 기준이다.")
    L.append("")

    # 1) 처리·OCR
    L.append("## 1) 군별 건수 · OCR 텍스트 추출")
    L.append("")
    rows = []
    for key, g in (("official", g_a), ("sns_ga", g_b)):
        rows.append([g["label"], g["n_selected"], g["n_processed"], g["n_failed"],
                     f"{g['ocr_text_extracted']} ({g['ocr_text_extracted_pct']}%)", g["ocr_text_zero"],
                     g["ocr_blocks_mean"], g["ocr_chars_mean"],
                     g["ocr_conf_mean"] if g["ocr_conf_mean"] is not None else "-", g["duration_s"]])
    L += _md_table(["군", "이미지(선택)", "처리", "실패", "OCR 텍스트 추출", "무텍스트", "평균 OCR 블록",
                    "평균 문자 수", "평균 신뢰도", "시간(s)"], rows)
    L.append("")
    L.append("## 2) 판정 분포 — `runner.py` 가 내는 상태값")
    L.append("")
    L.append("### 2-1) findings 상태 (`status`: review=검토 필요 / ok=확인됨 / info=참고)")
    L.append("")
    rows = []
    for st in STATUS_ORDER:
        rows.append([f"{STATUS_KO[st]} (`{st}`)",
                     g_a["findings_status"].get(st, 0) + g_b["findings_status"].get(st, 0),
                     g_a["findings_status"].get(st, 0), g_b["findings_status"].get(st, 0)])
    rows.append(["합계", g_a["findings_total"] + g_b["findings_total"], g_a["findings_total"], g_b["findings_total"]])
    L += _md_table(["상태", "전체", "군 A official", "군 B sns_ga"], rows)
    L.append("")
    L.append("### 2-2) 검토 필요(review) 심각도")
    L.append("")
    rows = []
    for sv in SEVERITY_ORDER:
        rows.append([SEVERITY_KO[sv], g_a["review_by_severity"].get(sv, 0) + g_b["review_by_severity"].get(sv, 0),
                     g_a["review_by_severity"].get(sv, 0), g_b["review_by_severity"].get(sv, 0)])
    rows.append(["검토 필요 1건 이상인 파일", g_a["files_with_review"] + g_b["files_with_review"],
                 f"{g_a['files_with_review']} / {g_a['n_processed']}", f"{g_b['files_with_review']} / {g_b['n_processed']}"])
    rows.append(["높음(high) 검토 필요 파일", g_a["files_with_high_review"] + g_b["files_with_high_review"],
                 f"{g_a['files_with_high_review']} / {g_a['n_processed']}", f"{g_b['files_with_high_review']} / {g_b['n_processed']}"])
    L += _md_table(["구분", "전체", "군 A official", "군 B sns_ga"], rows)
    L.append("")
    L.append("### 2-3) 광고심의점검표 자동 판정 분포 (`checklist` 마크, 항목×처리 건수)")
    L.append("")
    rows = []
    for mk in MARK_ORDER:
        ko = MARK_KO[mk]
        rows.append([f"{mk} {ko}", g_a["checklist_marks"].get(mk, 0) + g_b["checklist_marks"].get(mk, 0),
                     g_a["checklist_marks"].get(mk, 0), g_b["checklist_marks"].get(mk, 0)])
    rows.append(["합계(점검표 행)", g_a["checklist_rows_total"] + g_b["checklist_rows_total"],
                 g_a["checklist_rows_total"], g_b["checklist_rows_total"]])
    L += _md_table(["판정", "전체", "군 A official", "군 B sns_ga"], rows)
    L.append("")

    # 3) TOP5
    L.append("## 3) 주요 위반(검토 필요) 규칙 TOP 5")
    L.append("")
    L.append("전체(두 군 합산) 파일 수 기준. 규칙 이름은 `config/rules.yaml` 의 이름표.")
    L.append("")
    rows = []
    for c in cmp_["top5_rules"]:
        rows.append([c["rank"], c["rule_id"], c["name"], c["files_total"], c["official_files"], c["sns_ga_files"],
                     c["findings_total"]])
    if not rows:
        rows = [["-", "-", "검토 필요 항목 없음", 0, 0, 0, 0]]
    L += _md_table(["순위", "규칙", "내용", "전체 파일", "군 A", "군 B", "건수(findings)"], rows)
    L.append("")
    L.append("### 군별 TOP 5")
    L.append("")
    rows = []
    ta, tb = g_a["top_rules"], g_b["top_rules"]
    for i in range(max(len(ta), len(tb), 1)):
        a = ta[i] if i < len(ta) else None
        b = tb[i] if i < len(tb) else None
        rows.append([i + 1,
                     f"{a['rule_id']} — {a['name']} ({a['files']}건, {a['pct']}%)" if a else "-",
                     f"{b['rule_id']} — {b['name']} ({b['files']}건, {b['pct']}%)" if b else "-"])
    L += _md_table(["순위", "군 A official", "군 B sns_ga"], rows)
    L.append("")

    # 4) 필수 문구
    L.append("## 4) 필수 문구 누락·불확실 빈도 비교 (status=review)")
    L.append("")
    L.append("'검토 필요 파일'은 해당 필수 문구가 누락 의심 또는 불확실(유사 문구만 있음)로 걸린 파일 수, "
             "'확인(ok) 파일'은 정확히 확인된 파일 수다.")
    L.append("")
    rows = []
    for r in cmp_["required_phrase_missing"]:
        rows.append([r["rule_id"], r["name"],
                     f"{r['official_files']} ({r['official_pct']}%)", r["official_ok_files"],
                     f"{r['sns_ga_files']} ({r['sns_ga_pct']}%)", r["sns_ga_ok_files"],
                     f"{r['diff_pct']:+.1f}%p"])
    if not rows:
        rows = [["-", "검토 필요 항목 없음", "0", 0, "0", 0, "0"]]
    L += _md_table(["규칙", "내용", "군 A review 파일 (%)", "군 A ok 파일",
                    "군 B review 파일 (%)", "군 B ok 파일", "차이 (B−A)"], rows)
    L.append("")

    # 5) 금지표현
    L.append("## 5) 금지·주의 표현 검출 빈도 비교 (status=review)")
    L.append("")
    rows = []
    for r in cmp_["prohibited_expression"]:
        rows.append([r["rule_id"], r["name"],
                     f"{r['official_files']} ({r['official_pct']}%)",
                     f"{r['sns_ga_files']} ({r['sns_ga_pct']}%)",
                     f"{r['diff_pct']:+.1f}%p"])
    if not rows:
        rows = [["-", "검토 필요 항목 없음", "0", "0", "0"]]
    L += _md_table(["규칙", "내용", "군 A 검출 파일 (%)", "군 B 검출 파일 (%)", "차이 (B−A)"], rows)
    L.append("")

    # 6) 오류
    L.append("## 6) 처리 실패·오류")
    L.append("")
    errs = []
    for key in ("official", "sns_ga"):
        for e in summary["groups"][key]["errors"]:
            errs.append(f"- [{key}] {e}")
    L += errs if errs else ["- (없음)"]
    L.append("")
    L.append("---")
    L.append("원본 상세 리포트: `out/official/report.html`, `out/sns_ga/report.html` · "
             "기계용 집계: `out/summary_100.json`")
    L.append("")
    return "\n".join(L)


# ----------------------------------------------------------------------------
# 메인
# ----------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="run_batch_100.py",
        description="corpus_expand_20261219 100건(official 50 + sns_ga 50) 일괄 검수 — "
                    "군별 adreview.runner.run_check 실행 후 논문용 비교 요약 생성")
    ap.add_argument("--engine", default="paddle", choices=["paddle", "tesseract", "rapidocr"],
                    help="OCR 엔진 (기본: paddle. 폴백: tesseract. rapidocr 는 이 서버 스모크 테스트용)")
    ap.add_argument("--limit", type=int, default=0,
                    help="군별로 파일명 순 앞 N건만 처리(스모크 테스트용). 0(기본)=전체")
    ap.add_argument("--out", default=str(HERE / "out"), help="출력 폴더 (기본: experiments/corpus_expand_20261219/out)")
    ap.add_argument("--official-dir", default=str(HERE / "official"), help="군 A 이미지 폴더")
    ap.add_argument("--sns-dir", default=str(HERE / "sns_ga"), help="군 B 이미지 폴더")
    ap.add_argument("--rules", default=str(ROOT / "config" / "rules.yaml"))
    ap.add_argument("--master", default=str(ROOT / "config" / "product_master.yaml"))
    ap.add_argument("--checklist", default=str(ROOT / "config" / "checklist.yaml"))
    ap.add_argument("--ocr-opts", default="", help='엔진 옵션 JSON (adreview CLI 와 동일). 예: {"det_model_dir": "..."}')
    ap.add_argument("--today", default="", help="심의 유효기간 판정 기준일 YYYY-MM-DD (기본: 오늘)")
    ap.add_argument("--chunk-size", type=int, default=25,
                    help="한 하위 프로세스가 처리할 이미지 수(기본 25 — 50건이면 군당 2청크). 0=한 번에")
    ap.add_argument("--group-timeout", type=int, default=3600,
                    help="청크(또는 분리 재시도 1건) 하위 프로세스 제한 시간(초, 기본 3600). 0=무제한")
    ap.add_argument("--internal-group", choices=[g[0] for g in GROUPS], default=None, help=argparse.SUPPRESS)
    ap.add_argument("--internal-chunk", choices=[g[0] for g in GROUPS], default=None, help=argparse.SUPPRESS)
    ap.add_argument("--chunk-index", type=int, default=1, help=argparse.SUPPRESS)
    ap.add_argument("--internal-item", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--item-out", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if args.limit < 0:
        ap.error("--limit 은 0 이상이어야 합니다.")
    if args.chunk_size < 0:
        ap.error("--chunk-size 는 0 이상이어야 합니다.")
    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    # --- 하위 프로세스 진입점 ---
    if getattr(args, "internal_chunk", None):
        return run_internal_chunk(args.internal_chunk, args.chunk_index, args, today, out_dir)
    if getattr(args, "internal_group", None):
        # (참고용 진입점) 청크 구분 없이 한 군 전체를 이 프로세스에서 실행
        files, _n = _selected_files(_dirs(args)[args.internal_group], args.limit)
        return _run_group_whole(args.internal_group, files, args, today, out_dir)
    if getattr(args, "internal_item", None):
        return run_internal_item(args.internal_item, args, today, Path(args.item_out) if args.item_out else out_dir)

    rules_path = Path(args.rules)
    rule_names = load_rule_names(rules_path)
    rules_sha = hashlib.sha256(rules_path.read_bytes()).hexdigest()[:12]

    def log(msg: str) -> None:
        print(msg, flush=True)

    log(f"[run_batch_100] 엔진={args.engine} · 기준일={today} · limit={args.limit or '전체'} · "
        f"청크={args.chunk_size or '한 번에'} · out={out_dir}")
    dirs = _dirs(args)
    started = time.time()
    group_stats: dict = {}
    engine_name = args.engine
    for key, label in GROUPS:
        files, n_avail = _selected_files(dirs[key], args.limit)
        log(f"\n=== [{label}] {len(files)}/{n_avail}건 → {out_dir / key} ===")
        gres = run_group_chunked(key, args, today, out_dir, log)
        if gres.get("engine_error"):
            log(f"[오류] {gres['errors'][0] if gres['errors'] else 'OCR 엔진 오류'}")
            return 2
        if gres.get("engine"):
            engine_name = gres["engine"]
        group_stats[key] = compute_group_stats(gres["entries"], files, gres["errors"], rule_names,
                                               gres["duration_s"], gres["mode"])
        group_stats[key].update({"label": label, "n_available": n_avail})
        log(f"  → 처리 {group_stats[key]['n_processed']}/{len(files)} · 실패 {len(gres['errors'])} · "
            f"검토 필요 파일 {group_stats[key]['files_with_review']} · {gres['duration_s']}s")

    g_a, g_b = group_stats["official"], group_stats["sns_ga"]
    try:
        git_head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT),
                                  capture_output=True, text=True, timeout=15).stdout.strip() or None
    except Exception:                                       # noqa: BLE001
        git_head = None
    summary = {
        "experiment": "corpus_expand_20261219_batch_100",
        "description": "보험 광고 새 표본 100건(군 A official 50 + 군 B sns_ga 50) 규칙 기반 OCR 1차 점검 집계",
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "engine": {"selected": engine_name, "option": args.engine, "ocr_opts": args.ocr_opts or None},
        "rules_path": str(rules_path.relative_to(ROOT)) if rules_path.is_relative_to(ROOT) else str(rules_path),
        "rules_sha256_12": rules_sha,
        "today": str(today),
        "limit": args.limit,
        "chunk_size": args.chunk_size,
        "elapsed_s": round(time.time() - started, 1),
        "git_head": git_head,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "groups": {"official": g_a, "sns_ga": g_b},
        "comparison": build_comparison(g_a, g_b),
        "notes": [
            "status 값: review(검토 필요) / ok(확인됨) / info(참고) — adreview.runner.run_check 결과 그대로",
            "checklist 마크: ○ 적합 / × 부적합 / △ 미흡 / ? 담당자 확인 / - 해당 없음 (항목×처리 건수)",
            "'검토 필요'는 규칙 기반 1차 점검의 후보이며 위반 확정이 아니다. OCR 누락·오인식 오탐이 있을 수 있다.",
            "파일 수 = 해당 규칙이 review 로 1건 이상 걸린 광고물 수. % = 처리된 파일 수 기준.",
            "요약에는 규칙 ID·건수만 기록하고 OCR 원문·매칭 문구는 저장하지 않는다(전화번호 등 개인정보 보호).",
        ],
    }

    summary_json = out_dir / "summary_100.json"
    summary_md = out_dir / "summary_100.md"
    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    summary_md.write_text(render_markdown(summary), encoding="utf-8")

    log(f"\n[완료] 요약: {summary_json}\n        {summary_md}")
    for key in ("official", "sns_ga"):
        g = group_stats[key]
        log(f"  {key:9s} 처리 {g['n_processed']}/{g['n_selected']} · OCR 텍스트 {g['ocr_text_extracted']} · "
            f"review {g['findings_status'].get('review', 0)} · ok {g['findings_status'].get('ok', 0)} · "
            f"info {g['findings_status'].get('info', 0)} · 실패 {g['n_failed']}")
    if g_a["n_failed"] or g_b["n_failed"] or g_a["errors"] or g_b["errors"]:
        log("  [주의] 처리 실패·오류가 있습니다 — summary_100.md 6항과 group result 를 확인하세요.")
        return 1
    return 0


def _run_group_whole(key: str, files: list, args, today, out_dir: Path) -> int:
    """(`--internal-group` 진입점) 한 군 전체를 이 프로세스에서 실행. 메타는 out/<group>/_run_meta.json."""
    group_out = out_dir / key
    group_out.mkdir(parents=True, exist_ok=True)
    meta_path = group_out / "_run_meta.json"

    def log(msg: str) -> None:
        print(msg, flush=True)

    engine, err_meta = _build_engine_or_meta(args)
    if err_meta is not None:
        _write_meta(meta_path, err_meta)
        print(f"[오류] {err_meta['errors'][0]}", flush=True)
        return 2
    gres = run_group_inproc(engine, files, group_out, args, today, log)
    meta = {"ok": bool(gres["ok"]), "mode": gres["mode"], "errors": list(gres["errors"]),
            "duration_s": gres["duration_s"], "engine": getattr(engine, "name", args.engine)}
    _write_meta(meta_path, meta)
    return 0 if gres["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
