"""corpus_expand_20261219/run_batch_100.py 집계·요약·분리 재시도 단위 테스트 (OCR 엔진 불필요).

실행:  python3 -m pytest -q tests/test_batch_100.py
"""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_SCRIPT = ROOT / "experiments" / "corpus_expand_20261219" / "run_batch_100.py"
_spec = importlib.util.spec_from_file_location("run_batch_100", _SCRIPT)
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)


def _finding(rid, status, severity="medium", category="required"):
    return {"rule_id": rid, "status": status, "severity": severity, "category": category,
            "title": rid, "matched_text": "", "detail": ""}


def _entry(name, blocks, findings, marks):
    return {
        "file": name,
        "findings": findings,
        "pages": [{"page": f"{name} / image", "warnings": [],
                   "blocks": [{"text": t, "source": "ocr", "conf": c} for t, c in blocks]}],
        "checklist": [{"mark": m} for m in marks],
    }


def _sample_entries():
    a = [
        _entry("a.png", [("심의필 2026-M01", 95.0), ("최고 보장", 90.0)],
               [_finding("REQ-001", "review", "high"), _finding("BAN-001", "review", "medium", "prohibited"),
                _finding("REQ-001", "ok", "info"), _finding("REQ-003", "ok", "info")], ["○", "×"]),
        _entry("b.png", [],
               [_finding("REQ-001", "review", "high"), _finding("BAN-002", "review", "high", "prohibited")],
               ["×", "×"]),
    ]
    b = [
        _entry("c.png", [("무조건 지급", 80.0)],
               [_finding("REQ-001", "review", "high"), _finding("BAN-001", "review", "medium", "prohibited"),
                _finding("BAN-002", "review", "high", "prohibited")], ["○", "×", "?"]),
    ]
    return a, b


def test_group_stats_counts():
    a, b = _sample_entries()
    names = rb.load_rule_names(ROOT / "config" / "rules.yaml")
    ga = rb.compute_group_stats(a, ["a.png", "b.png", "missing.png"], ["missing.png: bad image"], names, 1.0, "group")
    gb = rb.compute_group_stats(b, ["c.png"], [], names, 0.5, "group")

    assert ga["n_selected"] == 3 and ga["n_processed"] == 2 and ga["n_failed"] == 1
    assert ga["ocr_text_extracted"] == 1 and ga["ocr_text_zero"] == 1
    assert ga["findings_status"] == {"review": 4, "ok": 2, "info": 0}
    assert ga["findings_total"] == 6
    assert ga["review_by_severity"] == {"high": 3, "medium": 1, "low": 0}
    assert ga["files_with_review"] == 2 and ga["files_with_high_review"] == 2
    assert ga["checklist_marks"] == {"○": 1, "×": 3, "△": 0, "?": 0, "-": 0}
    # REQ-001 은 파일 2개에서 review, 나머지 규칙은 1개
    assert ga["top_rules"][0]["rule_id"] == "REQ-001" and ga["top_rules"][0]["files"] == 2
    req001 = next(r for r in ga["rules_review"] if r["rule_id"] == "REQ-001")
    assert req001["name"].startswith("필수 문구") and req001["pct"] == 100.0
    assert req001["ok_files"] == 1
    assert {r["rule_id"] for r in ga["rules_review"]} == {"REQ-001", "BAN-001", "BAN-002"}
    assert gb["ocr_conf_mean"] == 80.0 and gb["ocr_text_extracted"] == 1
    assert ga["errors"] == ["missing.png: bad image"]


def test_comparison_and_markdown():
    a, b = _sample_entries()
    names = rb.load_rule_names(ROOT / "config" / "rules.yaml")
    ga = rb.compute_group_stats(a, ["a.png", "b.png"], [], names, 1.0, "group")
    gb = rb.compute_group_stats(b, ["c.png"], [], names, 0.5, "group")
    cmp_ = rb.build_comparison(ga, gb)

    top = {c["rule_id"]: c for c in cmp_["top5_rules"]}
    assert {"REQ-001", "BAN-001", "BAN-002"} <= set(top)
    assert top["REQ-001"]["files_total"] == 3 and top["REQ-001"]["official_files"] == 2
    req = {r["rule_id"]: r for r in cmp_["required_phrase_missing"]}
    assert set(req) == {"REQ-001"} and req["REQ-001"]["official_pct"] == 100.0 and req["REQ-001"]["sns_ga_pct"] == 100.0
    ban = {r["rule_id"]: r for r in cmp_["prohibited_expression"]}
    assert set(ban) == {"BAN-001", "BAN-002"}
    assert ban["BAN-001"]["diff_pct"] == 50.0           # B 100% − A 50%

    summary = {
        "generated_at": "2026-12-19T00:00:00+09:00",
        "engine": {"selected": "paddle", "ocr_opts": None},
        "rules_sha256_12": "b126a60ce67a", "today": "2026-12-19", "limit": 0, "git_head": "abc1234",
        "groups": {
            "official": dict(ga, label="군 A — 보험사 공식 배너/카드", n_available=50),
            "sns_ga": dict(gb, label="군 B — SNS·GA(네이버 블로그) 광고", n_available=50),
        },
        "comparison": cmp_,
    }
    md = rb.render_markdown(summary)
    for needle in ("## 1) 군별 건수", "## 2) 판정 분포", "## 3) 주요 위반", "## 4) 필수 문구",
                   "## 5) 금지·주의 표현", "## 6) 처리 실패", "REQ-001", "BAN-002", "검토 필요"):
        assert needle in md
    # 요약 문서에는 OCR 원문·매칭 문구를 싣지 않는다
    assert "심의필 2026-M01" not in md and "무조건 지급" not in md


def test_run_group_fallback_isolates_when_group_crashes(tmp_path, monkeypatch):
    import adreview.runner as runner

    calls = []

    def fake_run_check(files, out_dir, engine, *a, **k):
        calls.append(len(files))
        if len(files) > 1:
            raise RuntimeError("simulated group crash")
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "result.json").write_text(
            json.dumps([{"file": Path(files[0]).name, "findings": [], "pages": [], "checklist": []}],
                       ensure_ascii=False), encoding="utf-8")
        return {"ok": True, "paths": {}, "n_review": {}, "errors": []}

    monkeypatch.setattr(runner, "run_check", fake_run_check)
    f1, f2 = tmp_path / "x1.png", tmp_path / "x2.png"
    f1.write_bytes(b"")
    f2.write_bytes(b"")
    args = SimpleNamespace(rules="r", master="m", checklist="c")
    out = tmp_path / "out"
    res = rb.run_group_inproc(object(), [f1, f2], out, args, None, lambda *_: None)

    assert calls == [2, 1, 1]
    assert res["mode"] == "isolated" and res["ok"] and len(res["entries"]) == 2
    assert [e["file"] for e in res["entries"]] == ["x1.png", "x2.png"]
    assert isinstance(json.loads((out / "result.json").read_text(encoding="utf-8")), list)


def test_chunked_group_isolates_crashed_chunk(tmp_path, monkeypatch):
    """청크 2 하위 프로세스가 kill(exit 137)돼도 청크 1 결과는 남고, 청크 2 파일은 분리 재시도로 건진다."""
    import subprocess as sp

    official = tmp_path / "official"
    official.mkdir()
    for name in ("a1.png", "a2.png", "a3.png"):
        (official / name).write_bytes(b"not-a-real-png")
    out_dir = tmp_path / "out"

    def entry(name):
        return {"file": name, "products": [], "product_types": [], "skipped_rules": [], "checklist": [],
                "feedback": [], "findings": [],
                "pages": [{"page": f"{name} / image", "warnings": [], "blocks": []}]}

    def fake_run(cmd, timeout=None):
        if "--internal-chunk" in cmd:
            key = cmd[cmd.index("--internal-chunk") + 1]
            idx = int(cmd[cmd.index("--chunk-index") + 1])
            out = Path(cmd[cmd.index("--out") + 1]) / key
            cd = out / "_chunks" / f"chunk_{idx:02d}"
            cd.mkdir(parents=True, exist_ok=True)
            if idx == 2:
                return SimpleNamespace(returncode=137)          # OOM kill — 메타·결과 없음
            (cd / "_chunk_meta.json").write_text(json.dumps(
                {"ok": True, "mode": "group", "errors": [], "duration_s": 0.1, "engine": "fake"}), encoding="utf-8")
            (cd / "result.json").write_text(json.dumps([entry("a1.png"), entry("a2.png")]), encoding="utf-8")
            return SimpleNamespace(returncode=0)
        if "--internal-item" in cmd:
            item = cmd[cmd.index("--internal-item") + 1]
            d = Path(cmd[cmd.index("--item-out") + 1])
            d.mkdir(parents=True, exist_ok=True)
            (d / "result.json").write_text(json.dumps([entry(Path(item).name)]), encoding="utf-8")
            return SimpleNamespace(returncode=0)
        raise AssertionError(f"unexpected cmd: {cmd}")

    monkeypatch.setattr(rb.subprocess, "run", fake_run)
    args = SimpleNamespace(official_dir=str(official), sns_dir=str(tmp_path / "sns"), limit=0, chunk_size=2,
                           engine="paddle", ocr_opts="", rules=str(ROOT / "config" / "rules.yaml"),
                           master=str(ROOT / "config" / "product_master.yaml"),
                           checklist=str(ROOT / "config" / "checklist.yaml"),
                           group_timeout=0, out=str(out_dir))
    res = rb.run_group_chunked("official", args, None, out_dir, lambda *_: None)

    assert res["ok"] and len(res["entries"]) == 3
    assert "isolated-subprocess" in res["mode"]
    assert any("청크 2" in e for e in res["errors"])
    merged = json.loads((out_dir / "official" / "result.json").read_text(encoding="utf-8"))
    assert [e["file"] for e in merged] == ["a1.png", "a2.png", "a3.png"]
    assert (out_dir / "official" / "report.html").exists()
    assert (out_dir / "official" / "result.xlsx").exists()


def test_internal_group_engine_failure_writes_meta(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise ImportError("libgomp.so.1: cannot open shared object file")

    monkeypatch.setattr(rb, "build_ocr_engine", boom)
    args = SimpleNamespace(official_dir=str(tmp_path / "official"), sns_dir=str(tmp_path / "sns"),
                           limit=0, engine="paddle", ocr_opts="", rules="r", master="m", checklist="c")
    rc = rb._run_group_whole("official", [], args, None, tmp_path / "out")
    assert rc == 2
    meta = json.loads((tmp_path / "out" / "official" / "_run_meta.json").read_text(encoding="utf-8"))
    assert meta["engine_error"] is True and meta["ok"] is False
    assert "libgomp" in meta["errors"][0]
