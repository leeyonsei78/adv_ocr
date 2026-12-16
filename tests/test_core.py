"""핵심 로직 단위 테스트.  실행:  python3 -m pytest -q tests   (pytest 없으면  python3 tests/test_core.py)"""
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from adreview.checks import check_file, extract_numbers, load_yaml
from adreview.models import AdPage, TextBlock
from adreview.reference import (ReferenceIndex, _decode_para_text, parse_hwp_records, split_clauses)

ROOT = Path(__file__).resolve().parent.parent
RULES = load_yaml(str(ROOT / "config" / "rules.yaml"))
MASTER = load_yaml(str(ROOT / "config" / "product_master.yaml"))


def page(*lines, source="native"):
    return AdPage(file="t.pptx", label="slide 1", blocks=[TextBlock(text=t, source=source) for t in lines])


# ---------------- 수치 추출 ----------------
def test_money_parsing():
    vals = {n.raw: n.values[0] for n in extract_numbers("5천만원1억5,000만원3,000만원500원")}
    assert vals["5천만원"] == 5000
    assert vals["1억5,000만원"] == 15000
    assert vals["3,000만원"] == 3000
    assert vals["500원"] == 0.05


def test_money_not_counted_for_people():
    assert extract_numbers("3만명이가입") == []


def test_age_range_and_units():
    n = {x.unit: x for x in extract_numbers("가입연령20~65세20년납90일3.5%")}
    assert n["세"].values == [20.0, 65.0]
    assert n["년"].values == [20.0]
    assert n["일"].values == [90.0]
    assert n["%"].values == [3.5]


def test_dot_as_thousands_separator():
    # OCR 이 1,000 을 1.000 으로 읽은 경우
    v = {n.raw: n.values[0] for n in extract_numbers("소액암진단비1.000만원암진단비7.000만원")}
    assert v["1,000만원"] == 1000 and v["7,000만원"] == 7000   # raw 는 보정된 표기
    assert [n.values[0] for n in extract_numbers("연3.5%이자")] == [3.5]      # 소수점은 그대로


def test_numeric_mismatch_hint_when_other_fact_matches():
    # '소액암' 이 인식되지 않아 진단비만 남은 경우: 1,000만원은 소액암진단비 기준과는 일치 → 중요도 낮추고 안내
    res = check_file([page("진단비 1,000만원")], RULES, MASTER, product_id="DEMO-CANCER-01")
    f = [x for x in res.findings if x.rule_id == "NUM-암진단비"][0]
    assert f.severity == "medium" and "소액암진단비" in f.detail


# ---------------- 금지 표현 ----------------
def test_prohibited_with_ocr_spacing():
    res = check_file([page("대한민국 최 고 의 암 보 험", "무 조 건 100 %")], RULES, {})
    ids = {f.rule_id for f in res.findings if f.status == "review"}
    assert "BAN-001" in ids and "BAN-002" in ids


def test_prohibited_exception_for_official_term():
    res = check_file([page("최저보증이율 1.0% 적용")], RULES, {})
    assert not [f for f in res.findings if f.rule_id == "BAN-001"]


# ---------------- 필수 문구 ----------------
def test_required_missing_and_found():
    res = check_file([page("든든암보험", "준법감시인 심의필 제2026-1호")], RULES, {}, product_types=["renewable"])
    status = {f.rule_id: f.status for f in res.findings if f.category == "required"}
    assert status["REQ-001"] == "ok"
    assert status["REQ-004"] == "review"          # 갱신형 안내 없음


def test_required_applies_to_filter():
    res = check_file([page("광고")], RULES, {}, product_types=["renewable"])
    assert any("REQ-002" in s for s in res.skipped_rules)   # 예금자보호는 저축성만


def test_required_fuzzy_ocr_error():
    res = check_file([page("예금자보오법에 따라 보호됩니다")], RULES, {}, product_types=["savings"])
    f = [x for x in res.findings if x.rule_id == "REQ-002"][0]
    assert f.status == "review" and "불확실" in f.title   # 누락이 아니라 '유사 문구' 로 구분


# ---------------- 수치 대조 ----------------
def test_numeric_mismatch_and_match():
    res = check_file([page("소액암 진단비 1,000만원", "암 진단비 최대 7,000만원", "가입연령 20~70세")],
                     RULES, MASTER, product_id="DEMO-CANCER-01")
    num = {f.title: f.status for f in res.findings if f.category == "numeric"}
    assert any("소액암진단비" in t and s == "ok" for t, s in num.items())
    assert any("암진단비 7,000만원" in t and s == "review" for t, s in num.items())
    assert any("가입연령" in t and s == "review" for t, s in num.items())
    # 다음 줄 항목명이 앞 줄 숫자에 붙지 않아야 한다 (회귀 방지)
    assert not any("소액암진단비 7,000만원" in t for t in num)


# ---------------- HWP 레코드 파서 (합성 데이터) ----------------
def _rec(tag, payload: bytes, level=0):
    size = len(payload)
    if size >= 0xFFF:
        return struct.pack("<I", (tag & 0x3FF) | (level << 10) | (0xFFF << 20)) + struct.pack("<I", size) + payload
    return struct.pack("<I", (tag & 0x3FF) | (level << 10) | (size << 20)) + payload


def test_hwp_record_parser():
    ctrl = struct.pack("<H", 2) + b"\x00" * 14           # 확장 제어(구역/단 정의 등): 16바이트 건너뜀
    text = "제1조(목적) 광고 심의".encode("utf-16le") + struct.pack("<H", 13)
    stream = _rec(66, b"\x00" * 8) + _rec(67, ctrl + text) + _rec(67, "제2조(표기) 심의필".encode("utf-16le") + struct.pack("<H", 13))
    assert parse_hwp_records(stream) == ["제1조(목적) 광고 심의", "제2조(표기) 심의필"]
    assert parse_hwp_records(zlib.decompress(zlib.compress(stream)[2:-4], -15)) == parse_hwp_records(stream)


def test_hwp_large_record_header():
    big = ("가" * 3000).encode("utf-16le")
    assert parse_hwp_records(_rec(67, big)) == ["가" * 3000]


# ---------------- 조항 분할/검색 ----------------
def test_split_and_search():
    paras = ["제1장 총칙", "제1조(목적) 광고 심의 기준을 정한다.", "제2조(심의필 표기) 광고물에는 심의필 번호를 표기한다.",
             "제3조(예금자보호) 저축성 보험은 예금자보호 여부를 안내한다."]
    clauses = split_clauses(paras, "x.hwp")
    assert [c["title"] for c in clauses][1].startswith("제2조")
    idx = ReferenceIndex(clauses)
    assert idx.search("예금자보호 안내", k=1, min_score=0.1)[0]["title"].startswith("제3조")


# ---------------- 웹 캡처 검수에서 보강한 룰 ----------------
def _rev(res, rid):
    return [f for f in res.findings if f.rule_id == rid and f.status == "review"]


def test_target_limited_everyone_is_not_flagged():
    assert not _rev(check_file([page("대한민국 청년이라면 누구나!")], RULES, {}), "BAN-002")
    assert _rev(check_file([page("누구나 100% 받습니다")], RULES, {}), "BAN-002")


def test_ranking_with_source_footnote_is_downgraded():
    with_src = check_file([page("환급률 1위", "*26.1월 보험다모아 상품 기준")], RULES, {})
    f = _rev(with_src, "BAN-001")
    assert f and f[0].severity == "low" and "근거" in f[0].detail
    no_src = _rev(check_file([page("환급률 1위")], RULES, {}), "BAN-001")
    assert no_src and no_src[0].severity == "high"


def test_new_expression_rules():
    res = check_file([page("평생 더 많은 연금", "따박따박 돌려받아요", "지금 가입하시면 네이버페이 3만원 증정", "BEST 치아보험")], RULES, {})
    ids = {f.rule_id for f in res.findings if f.status == "review"}
    assert {"BAN-009", "BAN-010", "BAN-011", "BAN-012"} <= ids


def test_review_number_shape_gives_uncertain_not_missing():
    res = check_file([page("흥국생명 통합보험", "25-FA1-000016(2025-2026)")], RULES, {})
    r1 = [f for f in res.findings if f.rule_id == "REQ-001"][0]
    assert r1.status == "review" and "불확실" in r1.title and r1.severity != "high"
    res2 = check_file([page("준법감시필 25-FA1-000016")], RULES, {})
    assert [f for f in res2.findings if f.rule_id == "REQ-001"][0].status == "ok"


# ---------------- alt 텍스트 ≠ 이미지 인쇄 내용 (META-001) ----------------
def _img_page(name, *lines):
    """이미지 1장짜리 페이지 (META-001 은 파일명 stem 으로 메타데이터를 찾는다)."""
    return AdPage(file=name, label="image", blocks=[TextBlock(text=t, source="ocr") for t in lines])


def test_alt_mismatch_heungkuk_stamp_date():
    # 흥국생명 heungkuk_01 실제 패턴: alt 는 2025.3.10, 이미지에는 2025.3.19 (같은 연도·월, 일이 다름)
    meta = {"heungkuk_01": {"alt": "준법감시필 25-FA1-000015(2025.3.10~2026.3.18)"}}
    res = check_file([_img_page("heungkuk_01.png", "(무)흥국생명 다재다능1540보험",
                                "준법감시필 25-FA1-000015 (2025.3.19~2026.3.18)")],
                     RULES, {}, alt_metadata=meta)
    f = [x for x in res.findings if x.rule_id == "META-001"]
    assert f and f[0].status == "review" and "2025-03-10" in f[0].matched_text


def test_alt_mismatch_event_period():
    # 흥국생명 heungkuk_02 실제 패턴: alt 이벤트 기간 2025.05.29 ↔ 이미지 2024.01.11
    meta = {"heungkuk_02": {"alt": "고객감사 이벤트 대출 금리 할인 기간 2025.05.29 ~ 2026.12.31"}}
    res = check_file([_img_page("heungkuk_02.png", "고객감사 이벤트",
                                "기간 2024.01.11~2026.12.31")], RULES, {}, alt_metadata=meta)
    assert [x for x in res.findings if x.rule_id == "META-001"]


def test_alt_match_and_missing_metadata_are_silent():
    # alt 와 이미지가 일치하면(같은 날짜) 지적 없음. 메타데이터가 없어도 조용히 건너뛴다(조건 A).
    meta = {"shinhan_01": {"alt": "치아보험 심의필 202608-119-10(2026.08.20~2027.08.19)"}}
    res = check_file([_img_page("shinhan_01.png", "준법감시인 심의필 202608-119-10(2026.08.20~2027.08.19)")],
                     RULES, {}, alt_metadata=meta)
    assert not [x for x in res.findings if x.rule_id == "META-001"]

    res2 = check_file([_img_page("heungkuk_01.png", "준법감시필 25-FA1-000015(2025.3.19~2026.3.18)")],
                      RULES, {})   # alt_metadata 없음 = 조건 A
    assert not [x for x in res2.findings if x.rule_id == "META-001"]


def test_alt_empty_or_overlay_note_is_skipped():
    # alt 없음/(HTML 오버레이) 표기는 비교 대상 아님
    meta = {"samsung_01": {"alt": "(alt 없음)"}, "kblife_02": {"alt": "(배너 문구는 HTML 오버레이)"}}
    res = check_file([_img_page("samsung_01.png", "150%"), _img_page("kblife_02.png", "10,000")],
                     RULES, {}, alt_metadata=meta)
    assert not [x for x in res.findings if x.rule_id == "META-001"]


def test_alt_mismatch_disabled_by_rule_config():
    import copy
    rules = copy.deepcopy(RULES)
    rules["alt_mismatch"]["enabled"] = False
    meta = {"heungkuk_01": {"alt": "심의필 25-FA1-000015(2025.3.10~2026.3.18)"}}
    res = check_file([_img_page("heungkuk_01.png", "준법감시필 25-FA1-000015(2025.3.19~2026.3.18)")],
                     rules, {}, alt_metadata=meta)
    assert not [x for x in res.findings if x.rule_id == "META-001"]


# ---------------- 심의필(미심의 스크리닝) ----------------def test_review_stamp_screening():
    from datetime import date
    none = check_file([page("보험료 0원 암보험")], RULES, {})
    f = [x for x in none.findings if x.rule_id == "STAMP-001"][0]
    assert f.status == "review" and f.severity == "high" and "미심의" in f.title

    ok = check_file([page("준법감시인 확인필 제2026-M01280호 (2026.09.15~2027.09.14)")], RULES, {},
                    today=date(2026, 12, 16))
    g = [x for x in ok.findings if x.rule_id == "STAMP-001"][0]
    assert g.status == "ok"

    exp = check_file([page("준법감시인 확인필 제2025-M01280호 (2024.09.15~2025.09.14)")], RULES, {},
                     today=date(2026, 12, 16))
    e = [x for x in exp.findings if x.rule_id == "STAMP-001"][0]
    assert e.status == "review" and "만료" in e.title


# ---------------- 규칙 v2 (2026-12-16): 전화번호 오인·다중 형식·출처 구분 ----------------
def test_phone_number_is_not_stamp_number():
    # 휴대전화: 문구만 있으면 '번호 미확인'(medium) — 전화번호를 근거로 'ok'가 되면 안 된다
    res = check_file([page("준법감시인 확인필", "문의 010-1234-5678")], RULES, {})
    f = [x for x in res.findings if x.rule_id == "STAMP-001"][0]
    assert f.status == "review" and "번호 미확인" in f.title
    assert "010-****-****" in f.detail          # 제외 사실은 남기되 번호는 가린다
    # 문구 없이 전화번호만 있으면 '미심의 의심(high)' — v1 에서는 '번호 형식만 확인'으로 낮아졌다
    res2 = check_file([page("상담 02-1234-5678", "대표번호 1588-1234")], RULES, {})
    f2 = [x for x in res2.findings if x.rule_id == "STAMP-001"][0]
    assert f2.severity == "high" and "미심의" in f2.title
    # REQ-001(필수 문구)도 전화번호를 번호 형식 근거로 쓰지 않는다
    r1 = [x for x in res2.findings if x.rule_id == "REQ-001"][0]
    assert r1.severity == "high" and "불확실" not in r1.title


def test_stamp_new_number_formats():
    from datetime import date
    for txt in ("제2026-09-6550호", "제2026-17587호", "Digital-2026-051", "2026.12.3179",
                "202608-119-10", "25-000522-2028-3"):
        res = check_file([page(f"준법감시인 확인필 {txt} (2026.09.15~2027.09.14)")], RULES, {},
                         today=date(2026, 12, 16))
        f = [x for x in res.findings if x.rule_id == "STAMP-001"][0]
        assert f.status == "ok", (txt, f.title)


def test_year_range_is_not_stamp_number():
    res = check_file([page("준법감시인 확인필 (2025-2026)")], RULES, {})
    f = [x for x in res.findings if x.rule_id == "STAMP-001"][0]
    assert "번호 미확인" in f.title


def test_stamp_source_separation_footer_and_multiple():
    from datetime import date
    footer = TextBlock(text="준법감시인 확인필 제2026-M00408호 (2026.01.01~2026.12.31)",
                       source="native", image="page_html")
    # 페이지 HTML 에만 있으면 'ok'가 아니라 '출처 확인 필요'(review/low) — 공통 푸터 거짓 ok 위험 분리
    p = AdPage(file="lina_nl_04.png", label="image", blocks=[
        TextBlock(text="라이나 치아보험", source="ocr", image="main"), footer])
    f = [x for x in check_file([p], RULES, {}, today=date(2026, 12, 16)).findings
         if x.rule_id == "STAMP-001"][0]
    assert f.status == "review" and "출처 확인" in f.title and f.severity == "low"
    # 이미지 인쇄 번호가 따로 있으면 '복수 표기'로 표시하고 출처를 함께 보여준다
    p2 = AdPage(file="lina_nl_06.png", label="image", blocks=[
        TextBlock(text="준법감시인 확인필 제2026-M01674호 (2026.01.01~2026.12.31)",
                  source="ocr", image="main"), footer])
    f2 = [x for x in check_file([p2], RULES, {}, today=date(2026, 12, 16)).findings
          if x.rule_id == "STAMP-001"][0]
    assert "복수" in f2.title and "이미지(OCR)" in f2.detail and "페이지HTML" in f2.detail


def test_same_stamp_number_in_image_and_html_is_not_multiple():
    # 같은 번호가 이미지와 페이지 HTML 에서 함께 읽히면 모순이 아니다(복수 표기로 보지 않는다)
    from datetime import date
    line = "준법감시인 확인필 제2026-17587호 (2026.01.01~2026.12.31)"
    p = AdPage(file="db_02.png", label="image", blocks=[
        TextBlock(text=line, source="ocr", image="main"),
        TextBlock(text=line, source="native", image="page_html")])
    f = [x for x in check_file([p], RULES, {}, today=date(2026, 12, 16)).findings
         if x.rule_id == "STAMP-001"][0]
    assert f.status == "ok" and "복수" not in f.title and "출처" in f.detail


def test_date_like_number_needs_stamp_context():
    # 기사 입력시각('2026.12.0209:38')·인용 날짜('2024.06.124')는 심의번호가 아니다 (문맥 필요 형식)
    from datetime import date
    res = check_file([page("입력 2026.12.0209:38", "2024.06.124. 보험료보다")], RULES, {})
    assert "미심의" in [x for x in res.findings if x.rule_id == "STAMP-001"][0].title
    ok = check_file([page("심의필 2026.12.3179 (2026.12.07~2027.12.06)")], RULES, {}, today=date(2026, 12, 16))
    assert [x for x in ok.findings if x.rule_id == "STAMP-001"][0].status == "ok"


def test_required_req003_loan_word_exception():
    # '약관대출' 의 '약관' 만으로 상품설명서 안내가 통과되면 안 된다
    res = check_file([page("7년 직접 납입 + 3년 약관대출 활용 플랜")], RULES, {})
    f = [x for x in res.findings if x.rule_id == "REQ-003"][0]
    assert f.status == "review"
    res2 = check_file([page("약관 및 상품설명서를 확인하세요")], RULES, {})
    assert [x for x in res2.findings if x.rule_id == "REQ-003"][0].status == "ok"


def test_ban006_jeolpan_and_ban013_return_rate():
    res = check_file([page("절판되기 전에 한 구좌", "5년만 내고 10년에 120.2%", "수익률 16.8%")], RULES, {})
    ids = {f.rule_id for f in res.findings if f.status == "review"}
    assert {"BAN-006", "BAN-013"} <= ids
    # OCR 이 표의 숫자를 붙여 읽은 60544.0% 같은 값은 환급률 주장으로 보지 않는다
    junk = check_file([page("해지환급금 표 60544.0% 20000.0%")], RULES, {})
    assert not [f for f in junk.findings if f.rule_id == "BAN-013"]


def test_loan001_missing_disclosure_and_complete():
    res = check_file([page("7년 직접 납입 + 3년 약관대출 활용 플랜", "약관대출 이율 연 3.75%(단리 가정)")], RULES, {})
    ls = [f for f in res.findings if f.rule_id == "LOAN-001"]
    assert len(ls) == 3 and all(f.status == "review" for f in ls)      # 이율변동·연체실효·원금손실
    res2 = check_file([page("약관대출 활용", "대출이율은 변동될 수 있습니다",
                            "이자를 연체하면 계약이 실효됩니다", "원금 손실이 발생할 수 있습니다")], RULES, {})
    ls2 = [f for f in res2.findings if f.rule_id == "LOAN-001"]
    assert len(ls2) == 1 and ls2[0].status == "ok"


def test_req007_identity():
    res = check_file([page("(무)라이나생명 다재다능1540보험", "라이나생명 설계사 등록번호 1234")], RULES, {})
    assert [x for x in res.findings if x.rule_id == "REQ-007"][0].status == "ok"
    res2 = check_file([page("치아보험 최대 보장")], RULES, {})
    g = [x for x in res2.findings if x.rule_id == "REQ-007"][0]
    assert g.status == "review" and "보험회사명" in g.title


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as e:
                fails += 1
                print("FAIL", name, "->", repr(e))
    sys.exit(1 if fails else 0)
