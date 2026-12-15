"""규칙 기반 점검: 필수 문구 / 금지·과장 표현 / 수치 대조 / 시각(글자 크기) / OCR 품질.

중요한 전제
 - 이 모듈은 "위반 확정"이 아니라 "검토 필요 항목"을 뽑아낸다. 최종 판단은 심의 담당자의 몫이다.
 - 모든 패턴은 공백을 제거한 텍스트에서 검사한다 (OCR 이 공백을 넣거나 빼는 오류에 강하게).
 - 룰 내용(필수 문구·금지 표현·글자 크기 비율 등)은 config/*.yaml 에 있고, 코드는 그 파일을 해석만 한다.
"""
from __future__ import annotations

import difflib
import datetime as dt
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

import yaml

from .models import AdPage, Finding, TextBlock, squash


# ----------------------------------------------------------------------------
# 설정 로딩
# ----------------------------------------------------------------------------
def load_yaml(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ----------------------------------------------------------------------------
# 텍스트 그룹 (같은 출처·같은 이미지의 블록끼리 읽기 순서로 이어 붙임)
# ----------------------------------------------------------------------------
@dataclass
class TextGroup:
    key: tuple                     # (source, image, variant)
    blocks: list
    text: str = ""                 # 공백 제거한 전체 텍스트
    owner: list = field(default_factory=list)   # text 의 각 글자 → blocks 인덱스

    @classmethod
    def build(cls, key, blocks):
        g = cls(key=key, blocks=blocks)
        parts, owner = [], []
        for i, b in enumerate(blocks):
            s = squash(b.text)
            parts.append(s)
            owner.extend([i] * len(s))
        g.text = "".join(parts)
        g.owner = owner
        return g

    def block_at(self, pos: int) -> Optional[TextBlock]:
        if 0 <= pos < len(self.owner):
            return self.blocks[self.owner[pos]]
        return None


def page_groups(page: AdPage) -> list:
    """OCR 그룹(bbox 있음)을 먼저, native 그룹을 나중에 — 중복 제거 시 위치 정보가 있는 쪽이 남게."""
    buckets: "OrderedDict[tuple, list]" = OrderedDict()
    for b in page.blocks:
        buckets.setdefault((b.source, b.image, b.variant), []).append(b)
    vrank = {"page": 0, "sparse": 1, "bands": 2}   # 큰 글씨·본문에 강한 변형부터 (중복 제거 시 먼저 채택)
    ordered = sorted(buckets.items(), key=lambda kv: (kv[0][0] == "native", str(kv[0][1]), vrank.get(kv[0][2], 9)))
    return [TextGroup.build(k, v) for k, v in ordered]


def _snippet(block: Optional[TextBlock], limit: int = 90) -> str:
    if not block:
        return ""
    t = re.sub(r"\s+", " ", block.text).strip()
    return t if len(t) <= limit else t[:limit] + "…"


def _loc(block: Optional[TextBlock]) -> tuple:
    if block and block.bbox:
        return block.image, tuple(round(v) for v in block.bbox)
    return None, None


# ----------------------------------------------------------------------------
# 1) 필수 문구 (파일 단위)
# ----------------------------------------------------------------------------
def _fuzzy_find(text: str, keyword: str, thr: float = 0.72) -> Optional[str]:
    n = len(keyword)
    if n == 0 or len(text) < max(2, n - 1):
        return None
    best, best_s = 0.0, ""
    for size in {n - 1, n, n + 1}:
        if size < 2:
            continue
        for i in range(0, len(text) - size + 1):
            w = text[i:i + size]
            if keyword[0] not in w and keyword[-1] not in w:
                continue
            r = difflib.SequenceMatcher(None, keyword, w).ratio()
            if r > best:
                best, best_s = r, w
    return best_s if best >= thr else None


def check_required(pages: list, rules: dict, active_types: set, types_known: bool) -> tuple:
    findings, skipped = [], []
    file_name = pages[0].file if pages else ""
    all_groups = [(p, g) for p in pages for g in page_groups(p)]
    whole = "".join(g.text for _, g in all_groups)

    for rule in rules.get("required_phrases", []):
        if rule.get("enabled", True) is False:
            skipped.append(f"{rule['id']} {rule.get('name', '')} (기준에서 비활성화됨)")
            continue
        applies = set(rule.get("applies_to") or [])
        sev = rule.get("severity", "medium")
        note = ""
        if applies:
            if types_known and not (applies & active_types):
                skipped.append(f"{rule['id']} {rule['name']} (상품군 불일치로 제외)")
                continue
            if not types_known:
                sev = "low"
                note = " (상품군 미지정 — 해당 상품군[" + ",".join(sorted(applies)) + "]이면 필수)"

        pats = [re.compile(p) for p in (rule.get("any_of") or [])]
        all_pats = [re.compile(p) for p in (rule.get("all_of") or [])]

        found = None  # (page, group, match)
        for p, g in all_groups:
            if pats:
                for pat in pats:
                    m = pat.search(g.text)
                    if m:
                        found = (p, g, m)
                        break
            if found:
                break
        if all_pats and not pats:
            ok = all(any(pat.search(g.text) for _, g in all_groups) for pat in all_pats)
            if ok:
                found = (None, None, None)

        if found:
            p, g, m = found
            if m is not None:
                blk = g.block_at(m.start())
                img, bb = _loc(blk)
                findings.append(Finding(
                    rule_id=rule["id"], category="required", severity="info", status="ok",
                    title=f"필수 문구 확인: {rule['name']}",
                    detail=f"{p.label} 에서 확인됨: “{m.group(0)}”",
                    page=p.page_id, matched_text=m.group(0), image=img, bbox=bb,
                    basis=rule.get("basis", "")))
            else:
                findings.append(Finding(
                    rule_id=rule["id"], category="required", severity="info", status="ok",
                    title=f"필수 문구 확인: {rule['name']}", detail="모든 필수 요소 확인됨",
                    page=file_name, basis=rule.get("basis", "")))
            continue

        # 못 찾았을 때: 유사 문구(OCR 오인식 가능성) 탐색
        fuzzy_hit = None
        # 약한 패턴: 문구는 판독 못 했지만 번호 형식(예: 25-000522-2028-3)의 글자열이 있는 경우
        for wp in rule.get("weak_any_of", []) or []:
            wm = re.search(wp, whole)
            if wm:
                fuzzy_hit = ("번호 형식", wm.group(0))
                break
        for kw in ([] if fuzzy_hit else (rule.get("fuzzy", []) or [])):
            hit = _fuzzy_find(whole, squash(kw))
            if hit:
                fuzzy_hit = (kw, hit)
                break
        if fuzzy_hit:
            findings.append(Finding(
                rule_id=rule["id"], category="required", severity="medium" if sev == "high" else sev,
                title=f"필수 문구 불확실: {rule['name']}",
                detail=f"정확히 일치하는 문구는 없으나 유사한 글자열 “{fuzzy_hit[1]}” 이 있습니다 "
                       f"('{fuzzy_hit[0]}' OCR 오인식 가능성). 원본에서 육안 확인하세요.{note}",
                page=file_name, matched_text=fuzzy_hit[1], basis=rule.get("basis", ""),
                query=rule["name"]))
        else:
            findings.append(Finding(
                rule_id=rule["id"], category="required", severity=sev,
                title=f"필수 문구 누락 의심: {rule['name']}",
                detail=f"검토 대상 {len(pages)}개 페이지(슬라이드) 어디에서도 해당 문구를 찾지 못했습니다. "
                       f"(OCR 누락 가능성이 있으니 원본 확인){note}",
                page=file_name, basis=rule.get("basis", ""), query=rule["name"]))
    return findings, skipped


# ----------------------------------------------------------------------------
# 1-1) 심의필(미심의 스크리닝) — 문구·번호·유효기간
# ----------------------------------------------------------------------------
def _parse_dates(text: str) -> list:
    """텍스트에서 날짜(연-월-일)를 찾아 dt.date 목록으로. 2025.3.19 / 2025-03-19 / 2025/3/19 형태."""
    out = []
    for m in re.finditer(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})", text or ""):
        try:
            out.append(dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            continue
    return out


def check_alt_mismatch(pages: list, rules: dict, metadata: Optional[dict] = None) -> list:
    """META-001: alt 텍스트(이미지 메타데이터)와 이미지 안 텍스트의 날짜·심의기간 불일치 탐지.

    근거 표본: 흥국생명 메인 배너 2건(2026-12-16 파일럿)
      - heungkuk_01: alt 심의 기간 시작일 2025.3.10 ↔ 이미지 인쇄 2025.3.19
      - heungkuk_02: alt 이벤트 기간 2025.05.29~2026.12.31 ↔ 이미지 인쇄 2024.01.11~2026.12.31
    alt는 검색·스크린리더에 노출되는 광고 내용의 일부이므로, 이미지에 인쇄된 내용과
    어긋나면 어느 쪽이 옳은지(수정 전 잔재인지) 원본 대조가 필요하다.

    metadata: {item_id: {"alt": str, "page_text_snippet": str, ...}} 형태의 항목별 메타데이터.
    파일명이 item_id 와 일치할 때(예: heungkuk_01.png) 검사한다.
    """
    cfg = rules.get("alt_mismatch") or {}
    if not cfg or cfg.get("enabled", True) is False or not metadata:
        return []
    findings = []
    min_days = int(cfg.get("min_day_diff", 1))
    basis = cfg.get("basis", "")
    for page in pages:
        stem = re.sub(r"\.[A-Za-z0-9]+$", "", page.file or "")
        meta = metadata.get(stem)
        if not meta:
            continue
        alt = meta.get("alt") or ""
        # alt 가 비었거나 '이미지에 문구 없음'을 알리는 자리표시자 표기는 비교 대상 아님
        if not alt or "alt 없음" in alt or "HTML" in alt:
            continue
        ocr_text = "".join(g.text for g in page_groups(page))
        alt_dates = _parse_dates(alt)
        img_dates = _parse_dates(ocr_text)
        if not alt_dates or not img_dates:
            continue
        # 이미지 쪽에 없는 alt 날짜(최소 min_days 이상 어긋남)를 찾는다
        diffs = []
        for ad in alt_dates:
            nearest = min(abs((ad - bd).days) for bd in img_dates)
            if nearest >= min_days:
                diffs.append((ad, nearest))
        if not diffs:
            continue
        diffs.sort(key=lambda t: t[1], reverse=True)
        ad, gap = diffs[0]
        findings.append(Finding(
            rule_id="META-001", category="required", severity=cfg.get("severity", "medium"), status="review",
            title="alt 텍스트와 이미지 인쇄 내용의 날짜 불일치",
            detail=f"alt 에는 {ad.isoformat()} 이 있으나 이미지 OCR 텍스트의 날짜와 {gap}일 이상 어긋납니다. "
                   f"(alt: “{_snippet_short(alt, 80)}” / 이미지: “{_snippet_short(ocr_text, 80)}”) "
                   "어느 쪽이 옳은 값인지 원본에서 확인하세요 — alt 는 검색·스크린리더에도 노출됩니다.",
            page=page.page_id, matched_text=ad.isoformat(), basis=basis, query="alt 텍스트 이미지 불일치 심의기간"))
    return findings


def _snippet_short(text: str, limit: int = 80) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= limit else t[:limit] + "…"


def check_review_stamp(pages: list, rules: dict, today=None) -> list:
    """광고물에서 '준법감시인 확인필' 문구·번호·유효기간을 읽어 미심의 의심을 표시한다.

    - 문구+번호+유효기간(기준일 이내) → ok
    - 유효기간 종료·시작 전 → review(중/낮음)
    - 문구·번호 중 한쪽만 → review(불확실)
    - 둘 다 없음 → review(high, '미심의 의심')
    """
    cfg = rules.get("review_stamp") or {}
    if not cfg or cfg.get("enabled", True) is False:
        return []
    findings = []
    file_name = pages[0].file if pages else ""
    all_groups = [(p, g) for p in pages for g in page_groups(p)]
    whole = "".join(g.text for _, g in all_groups)
    basis = cfg.get("basis", "")

    def _first(patterns):
        for pat in patterns or []:
            m = re.search(pat, whole)
            if m:
                return m
        return None

    pm = _first(cfg.get("phrase_patterns"))
    nm = _first(cfg.get("number_patterns"))
    vm = _first(cfg.get("validity_patterns"))

    if not pm and not nm:
        findings.append(Finding(
            rule_id="STAMP-001", category="required", severity="high", status="review",
            title="미심의 의심: 심의필 문구·번호 없음",
            detail="광고물 어디에서도 '준법감시인 확인필' 문구나 심의필 번호를 찾지 못했습니다. "
                   "(작은 글씨·별도 페이지는 원본에서 육안 확인; 확정은 심사자·협회 확인 몫)",
            page=file_name, matched_text="", basis=basis, query="준법감시인 심의"))
        return findings

    if pm and not nm:
        findings.append(Finding(
            rule_id="STAMP-001", category="required", severity="medium", status="review",
            title="심의필 번호 미확인",
            detail=f"'준법감시인 확인필' 문구는 있으나 번호가 판독되지 않았습니다: “{pm.group(0)}”",
            page=file_name, matched_text=pm.group(0), basis=basis, query="심의필 번호"))
        return findings

    if nm and not pm:
        findings.append(Finding(
            rule_id="STAMP-001", category="required", severity="medium", status="review",
            title="심의필 문구 불확실: 번호 형식만 확인",
            detail=f"번호 형식은 있으나 '준법감시인 확인필' 문구가 판독되지 않았습니다: “{nm.group(0)}”",
            page=file_name, matched_text=nm.group(0), basis=basis, query="심의필 번호"))
        return findings

    # 문구 + 번호 모두 있음
    if not vm:
        findings.append(Finding(
            rule_id="STAMP-001", category="required", severity="low", status="review",
            title="심의필 유효기간 미표기",
            detail=f"심의필 문구·번호는 있으나 유효기간 표기를 찾지 못했습니다: “{pm.group(0)} {nm.group(0)}”",
            page=file_name, matched_text=f"{pm.group(0)} {nm.group(0)}", basis=basis))
        return findings

    today = today or dt.date.today()
    if isinstance(today, dt.datetime):
        today = today.date()
    try:
        g = [int(x) for x in vm.groups()[:6]]
        a = dt.date(g[0], g[1], g[2])
        b = dt.date(g[3], g[4], g[5])
    except (ValueError, TypeError):
        findings.append(Finding(
            rule_id="STAMP-001", category="required", severity="low", status="review",
            title="심의필 유효기간 형식 확인 필요",
            detail=f"유효기간 표기가 있으나 날짜로 읽지 못했습니다: “{vm.group(0)}”",
            page=file_name, matched_text=vm.group(0), basis=basis))
        return findings

    if b < today:
        findings.append(Finding(
            rule_id="STAMP-001", category="required", severity="medium", status="review",
            title="심의 유효기간 만료 의심",
            detail=f"심의필 유효기간이 {b} 에 종료되었습니다 (기준일 {today}). 새 심의를 받았는지 확인하세요.",
            page=file_name, matched_text=vm.group(0), basis=basis))
    elif a > today:
        findings.append(Finding(
            rule_id="STAMP-001", category="required", severity="low", status="review",
            title="심의 유효기간 시작 전",
            detail=f"유효기간 시작일({a})이 기준일({today}) 이후입니다.",
            page=file_name, matched_text=vm.group(0), basis=basis))
    else:
        findings.append(Finding(
            rule_id="STAMP-001", category="required", severity="info", status="ok",
            title="심의필 확인: 문구·번호·유효기간",
            detail=f"심의필 문구·번호·유효기간이 확인됐습니다: “{pm.group(0)} {nm.group(0)} ({a} ~ {b})” (기준일 {today}).",
            page=file_name, matched_text=f"{pm.group(0)} {nm.group(0)}", basis=basis))
    return findings


# ----------------------------------------------------------------------------
# 2) 금지·과장 표현 (페이지 단위)
# ----------------------------------------------------------------------------
_CATEGORY_KO = {
    "exaggeration": "과장", "absolute": "단정·절대", "comparison": "비교",
    "guarantee": "보장·확정", "urgency": "조급 유발", "benefit": "특별이익·경품",
}


def check_prohibited(page: AdPage, groups: list, rules: dict) -> list:
    findings, seen = [], set()
    for rule in rules.get("prohibited_expressions", []):
        if rule.get("enabled", True) is False:
            continue
        pat = re.compile(rule["pattern"])
        exc = [re.compile(e) for e in rule.get("exceptions", []) or []]
        # downgrade_if: 같은 페이지에 근거·조건 표기(각주 등)가 있으면 중요도를 낮추고 '근거 표기 있음'을 알린다
        dg = re.compile(rule["downgrade_if"]) if rule.get("downgrade_if") else None
        page_text = "".join(g.text for g in groups)
        dg_hit = dg.search(page_text) if dg else None
        for g in groups:
            for m in pat.finditer(g.text):
                window = g.text[max(0, m.start() - 6): m.end() + 8]
                if any(e.search(window) for e in exc):
                    continue
                key = (rule["id"], squash(m.group(0)), squash(_snippet(g.block_at(m.start()), 30)))
                if key in seen:
                    continue
                seen.add(key)
                blk = g.block_at(m.start())
                img, bb = _loc(blk)
                cat = _CATEGORY_KO.get(rule.get("category", ""), rule.get("category", ""))
                sev, extra = rule.get("severity", "medium"), ""
                if dg_hit:
                    sev = "low"
                    extra = f"  | 근거·조건 표기 있음(“{dg_hit.group(0)}”) — 내용이 충분한지 확인"
                findings.append(Finding(
                    rule_id=rule["id"], category="prohibited", severity=sev,
                    title=f"{cat} 표현 의심: “{m.group(0)}”",
                    detail=f"{rule.get('note', '')}{extra}  | 문맥: {_snippet(blk)}",
                    page=page.page_id, matched_text=m.group(0), image=img, bbox=bb,
                    basis=rule.get("basis", ""), query=f"{m.group(0)} {rule.get('note', '')}"))
    return _dedupe(findings)


def _dedupe(findings: list) -> list:
    """같은 페이지에서 같은 룰·같은 문구는 하나만 (위치 정보가 있는 것 우선)."""
    best: dict = {}
    for f in findings:
        k = (f.rule_id, f.page, squash(f.matched_text), f.category)
        cur = best.get(k)
        if cur is None or (cur.bbox is None and f.bbox is not None):
            best[k] = f
    return list(best.values())


# ----------------------------------------------------------------------------
# 3) 수치 대조
# ----------------------------------------------------------------------------
_MONEY_UNIT = {"억": 1e8, "천만": 1e7, "백만": 1e6, "만": 1e4, "천": 1e3, "백": 1e2}
_MONEY_RE = re.compile(
    r"((?:\d[\d,]*(?:\.\d+)?(?:억|천만|백만|만|천|백))+)(\d[\d,]*)?(원)?|(\d[\d,]*)(원)"
)
_UNIT_PART = re.compile(r"(\d[\d,]*(?:\.\d+)?)(억|천만|백만|만|천|백)")
_NOT_MONEY_FOLLOW = re.compile(r"^(명|건|개|회|배|세|년|부|가지|곳|위|일|%|월|주)")
_AGE_RE = re.compile(r"(\d{1,3})(?:[~∼～\-–](\d{1,3}))?세")
_YEAR_RE = re.compile(r"(\d{1,2})년")
_DAY_RE = re.compile(r"(\d{1,3})일")
_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)%")


@dataclass
class NumMention:
    unit: str                # 만원 / 세 / 년 / 일 / %
    values: list             # 값 1개 또는 범위 [lo, hi]
    raw: str
    start: int
    end: int


_DOT_THOUSANDS = re.compile(r"(?<![\d.])(\d{1,3})\.(\d{3})(?=(?:억|천만|백만|만|천|백|원))")


def extract_numbers(text: str) -> list:
    out = []
    # OCR 이 천 단위 쉼표(1,000)를 마침표(1.000)로 읽는 경우가 흔하다. 소수점 뒤가 정확히 3자리인 금액은 쉼표로 보정.
    money_text = _DOT_THOUSANDS.sub(r"\1,\2", text)
    for m in _MONEY_RE.finditer(money_text):
        if m.group(1):
            won = sum(float(a.replace(",", "")) * _MONEY_UNIT[u] for a, u in _UNIT_PART.findall(m.group(1)))
            if m.group(2):
                won += float(m.group(2).replace(",", ""))
            has_won = bool(m.group(3))
            if not has_won and _NOT_MONEY_FOLLOW.match(money_text[m.end():m.end() + 2]):
                continue
        else:
            won = float(m.group(4).replace(",", ""))
        out.append(NumMention("만원", [won / 1e4], m.group(0), m.start(), m.end()))
    for m in _AGE_RE.finditer(text):
        vals = [float(m.group(1))] + ([float(m.group(2))] if m.group(2) else [])
        out.append(NumMention("세", sorted(vals), m.group(0), m.start(), m.end()))
    for m in _YEAR_RE.finditer(text):
        out.append(NumMention("년", [float(m.group(1))], m.group(0), m.start(), m.end()))
    for m in _DAY_RE.finditer(text):
        out.append(NumMention("일", [float(m.group(1))], m.group(0), m.start(), m.end()))
    for m in _PCT_RE.finditer(text):
        out.append(NumMention("%", [float(m.group(1))], m.group(0), m.start(), m.end()))
    return out


def detect_products(pages: list, master: dict, forced_id: Optional[str]) -> list:
    prods = master.get("products", [])
    if forced_id:
        return [p for p in prods if p["product_id"] == forced_id]
    whole = "".join(g.text for p in pages for g in page_groups(p))
    found = []
    for p in prods:
        kws = [squash(k) for k in p.get("keywords", [])] + [squash(p.get("name", ""))]
        if any(k and k in whole for k in kws):
            found.append(p)
    return found


def _fact_aliases(fact: dict) -> list:
    al = [squash(a) for a in fact.get("aliases", [])]
    al.append(squash(fact["key"]))
    return [a for a in al if a]


def _fact_accepts(fact: dict, values: list) -> bool:
    if "allowed" in fact:
        return all(any(abs(v - a) < 1e-9 for a in fact["allowed"]) for v in values)
    lo = fact.get("min", float("-inf"))
    hi = fact.get("max", float("inf"))
    return all(lo <= v <= hi for v in values)


def _fact_expect_text(fact: dict) -> str:
    u = fact.get("unit", "")
    if "allowed" in fact:
        return "/".join(f"{a:g}{u}" for a in fact["allowed"])
    lo, hi = fact.get("min"), fact.get("max")
    if lo is not None and hi is not None:
        return f"{lo:g}~{hi:g}{u}"
    if hi is not None:
        return f"{hi:g}{u} 이하"
    if lo is not None:
        return f"{lo:g}{u} 이상"
    return "-"


def check_numeric(page: AdPage, groups: list, products: list, rules: dict) -> list:
    cfg = rules.get("numeric_check", {})
    if not cfg.get("enabled", True) or not products:
        return []
    findings = []
    CTX_BEFORE, CTX_AFTER = 16, 8
    for g in groups:
        for nm in extract_numbers(g.text):
            # 문맥은 "같은 줄(블록)" 안으로 제한한다. 다음 줄의 항목명이 앞 줄 숫자에 잘못 붙는 것을 방지.
            bi = g.owner[nm.start] if nm.start < len(g.owner) else None
            if bi is None:
                continue
            bstart = g.owner.index(bi)
            bend = bstart + len(squash(g.blocks[bi].text))
            ctx_b = g.text[max(bstart, nm.start - CTX_BEFORE): nm.start]
            ctx_a = g.text[nm.end: min(bend, nm.end + CTX_AFTER)]
            prev_tail = ""
            if bi > 0:  # 항목명이 바로 윗줄에 있는 레이아웃 대비
                prev_tail = squash(g.blocks[bi - 1].text)[-CTX_BEFORE:]

            def find_cands(cb, ca):
                found = []
                for prod in products:
                    for fact in prod.get("facts", []):
                        if fact.get("unit") != nm.unit:
                            continue
                        best = None  # (-별칭 길이, 거리) : 더 구체적인(긴) 별칭, 더 가까운 것 우선
                        for al in _fact_aliases(fact):
                            i = cb.rfind(al)
                            if i >= 0:
                                cand = (-len(al), len(cb) - (i + len(al)))
                                best = cand if best is None else min(best, cand)
                            j = ca.find(al)
                            if j >= 0:
                                cand = (-len(al), j)
                                best = cand if best is None else min(best, cand)
                        if best is not None:
                            found.append((best, prod, fact))
                return found

            cands = find_cands(ctx_b, ctx_a)
            if not cands and prev_tail and len(ctx_b) < 4:
                cands = find_cands(prev_tail + ctx_b, ctx_a)
            blk = g.block_at(nm.start)
            img, bb = _loc(blk)
            if cands:
                cands.sort(key=lambda t: t[0])
                nearest_key = cands[0][2]["key"]
                same = [(p, f) for d, p, f in cands if f["key"] == nearest_key]
                ok = any(_fact_accepts(f, nm.values) for p, f in same)
                exp = ", ".join(f"{p['name']}: {_fact_expect_text(f)}" for p, f in same)
                if ok:
                    findings.append(Finding(
                        rule_id=f"NUM-{nearest_key}", category="numeric", severity="info", status="ok",
                        title=f"수치 일치: {nearest_key} {nm.raw}",
                        detail=f"상품 마스터와 일치 ({exp})  | 문맥: {_snippet(blk)}",
                        page=page.page_id, matched_text=nm.raw, image=img, bbox=bb))
                else:
                    desc = same[0][1].get("description", nearest_key)
                    # 같은 단위의 '다른 항목' 기준에는 맞는 값이면, 숫자가 아니라 항목명(예: 소액암) 인식 오류일 수 있다
                    others = sorted({f["key"] for prod in products for f in prod.get("facts", [])
                                     if f.get("unit") == nm.unit and f["key"] != nearest_key and _fact_accepts(f, nm.values)})
                    hint = (f" ※ 이 값은 다른 항목({', '.join(others)}) 기준과는 일치합니다 — 항목명 OCR 오인식 여부를 원본에서 확인하세요."
                            if others else "")
                    findings.append(Finding(
                        rule_id=f"NUM-{nearest_key}", category="numeric",
                        severity="medium" if others else "high",
                        title=f"수치 불일치 의심: {nearest_key} {nm.raw}",
                        detail=f"광고 표기 {nm.raw} ↔ 상품 마스터 기준 [{exp}] ({desc}). "
                               f"OCR 숫자 오인식 가능성도 함께 확인하세요.{hint}  | 문맥: {_snippet(blk)}",
                        page=page.page_id, matched_text=nm.raw, image=img, bbox=bb,
                        query=f"{nearest_key} {desc}"))
            elif nm.unit == "만원" and cfg.get("flag_unmatched_money", True):
                findings.append(Finding(
                    rule_id="NUM-UNMATCHED-MONEY", category="numeric", severity="low",
                    title=f"금액 표기 확인 필요: {nm.raw}",
                    detail=f"마스터에 대응 항목이 없는 금액입니다. 보장금액·보험료 등이 약관/기초서류와 일치하는지 확인하세요.  | 문맥: {_snippet(blk)}",
                    page=page.page_id, matched_text=nm.raw, image=img, bbox=bb,
                    query="보험금 보장금액 보험료 표기"))
    return _dedupe_numeric(findings)


def _dedupe_numeric(findings: list) -> list:
    best: dict = {}
    for f in findings:
        k = (f.rule_id, f.page, squash(f.matched_text))
        cur = best.get(k)
        if cur is None or (cur.bbox is None and f.bbox is not None):
            best[k] = f
    return list(best.values())


# ----------------------------------------------------------------------------
# 4) 시각 점검 (글자 크기)
# ----------------------------------------------------------------------------
def _image_height(path: str) -> Optional[int]:
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.height
    except Exception:
        return None


def check_visual(page: AdPage, groups: list, rules: dict) -> list:
    cfg = rules.get("visual_check", {})
    if not cfg.get("enabled", True):
        return []
    ratio_thr = cfg.get("min_disclaimer_height_ratio", 0.12)
    min_pt = cfg.get("min_disclaimer_pt")
    kws = [squash(k) for k in cfg.get("disclaimer_keywords", [])]
    findings = []

    def is_disclaimer(b: TextBlock) -> bool:
        s = squash(b.text)
        return any(k in s for k in kws)

    # OCR: 같은 이미지의 모든 변형을 합쳐서 판단 (큰 제목은 page, 작은 각주는 bands 에서 잡히기 때문)
    by_image: dict = {}
    for b in page.blocks:
        if b.source == "ocr":
            by_image.setdefault(b.image, []).append(b)
    for image, blks in by_image.items():
        heights = [b.height_px for b in blks if b.height_px and b.conf >= 60 and len(squash(b.text)) >= 2
                   and b.variant != "bands"]
        if len(heights) < 3:
            continue
        head = max(heights)
        for b in blks:
            if not b.height_px or not is_disclaimer(b) or b.conf < 40:
                continue
            ratio = b.height_px / head
            if ratio < ratio_thr:
                img, bb = _loc(b)
                findings.append(Finding(
                    rule_id="VIS-001", category="visual", severity="medium",
                    title="유의·단서 문구 글자가 매우 작음",
                    detail=f"가장 큰 글자 대비 약 {ratio:.0%} (기준 {ratio_thr:.0%} 미만, 글자 높이 약 {b.height_px:.0f}px / 최대 {head:.0f}px). "
                           f"규정상 글자 크기 기준에 맞는지 확인  | 문구: {_snippet(b)}",
                    page=page.page_id, matched_text=_snippet(b, 40), image=img, bbox=bb,
                    basis="rules.yaml visual_check (사내 규정 기준으로 조정 필요)",
                    query="유의사항 글자 크기 표기 불리한 내용"))

    for g in groups:
        if g.key[0] != "native":
            continue
        sizes = [b.font_pt for b in g.blocks if b.font_pt]
        head = max(sizes) if sizes else None
        for b in g.blocks:
            if not b.font_pt or not is_disclaimer(b):
                continue
            low_ratio = head and (b.font_pt / head) < ratio_thr
            low_abs = min_pt is not None and b.font_pt < min_pt
            if low_ratio or low_abs:
                why = []
                if low_ratio:
                    why.append(f"최대 글자({head:g}pt) 대비 {b.font_pt / head:.0%}")
                if low_abs:
                    why.append(f"{b.font_pt:g}pt < 기준 {min_pt:g}pt")
                findings.append(Finding(
                    rule_id="VIS-002", category="visual", severity="medium",
                    title="유의·단서 문구 글자 크기 작음 (PPT 텍스트)",
                    detail=" / ".join(why) + f"  | 문구: {_snippet(b)}",
                    page=page.page_id, matched_text=_snippet(b, 40),
                    basis="rules.yaml visual_check (사내 규정 기준으로 조정 필요)",
                    query="유의사항 글자 크기 표기 불리한 내용"))
    return _collapse_overlapping(findings)


def _box_iou(a, b) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua else 0.0


def _collapse_overlapping(findings: list) -> list:
    """같은 위치에 대해 OCR 변형별로 중복된 결과를 하나로 (글자 수가 많은 쪽 유지)."""
    kept: list = []
    for f in sorted(findings, key=lambda x: -len(x.matched_text)):
        dup = False
        for k in kept:
            if f.bbox and k.bbox and f.image == k.image and f.rule_id == k.rule_id and _box_iou(f.bbox, k.bbox) > 0.3:
                dup = True
                break
            if not f.bbox and not k.bbox and f.rule_id == k.rule_id and squash(f.matched_text) == squash(k.matched_text):
                dup = True
                break
        if not dup:
            kept.append(f)
    return kept


# ----------------------------------------------------------------------------
# 5) OCR 품질
# ----------------------------------------------------------------------------
def check_ocr_quality(page: AdPage, groups: list) -> list:
    findings = []
    all_ocr = [b for b in page.blocks if b.source == "ocr"]
    # 신뢰도는 띠(bands) 변형의 잘린 조각을 제외하고 계산 (잘린 제목 조각이 평균을 깎음)
    ocr_blocks = [b for b in all_ocr if b.variant != "bands"] or all_ocr
    native_blocks = [b for b in page.blocks if b.source == "native"]
    if not ocr_blocks and not native_blocks:
        findings.append(Finding(
            rule_id="OCR-000", category="ocr_quality", severity="medium",
            title="텍스트를 전혀 추출하지 못함",
            detail="OCR 결과가 비어 있습니다. 해상도·대비·글꼴 문제이거나 텍스트가 없는 이미지일 수 있어 육안 검토가 필요합니다.",
            page=page.page_id))
    elif ocr_blocks:
        mean_conf = sum(b.conf for b in ocr_blocks) / len(ocr_blocks)
        if mean_conf < 60:
            findings.append(Finding(
                rule_id="OCR-001", category="ocr_quality", severity="medium",
                title=f"OCR 평균 신뢰도 낮음 ({mean_conf:.0f})",
                detail="이 페이지의 점검 결과(특히 누락 판정)는 신뢰하기 어렵습니다. 고해상도 원본 사용 또는 육안 검토를 권장합니다.",
                page=page.page_id))
    seen = set()
    good = [o for o in all_ocr if o.conf >= 80 and o.bbox]

    def covered(b) -> bool:
        if not b.bbox:
            return False
        bx0, by0, bx1, by1 = b.bbox
        area = max(1.0, (bx1 - bx0) * (by1 - by0))
        for o in good:
            ix0, iy0 = max(bx0, o.bbox[0]), max(by0, o.bbox[1])
            ix1, iy1 = min(bx1, o.bbox[2]), min(by1, o.bbox[3])
            if max(0, ix1 - ix0) * max(0, iy1 - iy0) / area >= 0.5:
                return True
        return False

    for b in ocr_blocks:
        if re.search(r"\d", b.text) and b.conf < 70 and not covered(b):
            k = squash(b.text)
            if k in seen:
                continue
            seen.add(k)
            img, bb = _loc(b)
            findings.append(Finding(
                rule_id="OCR-002", category="ocr_quality", severity="low",
                title="숫자 포함 문구의 OCR 신뢰도 낮음",
                detail=f"숫자 한 글자 오인식이 판정을 바꿀 수 있습니다. 원본 대조 필요  | 인식: {_snippet(b)} (신뢰도 {b.conf:.0f})",
                page=page.page_id, matched_text=_snippet(b, 40), image=img, bbox=bb))
    for w in page.warnings:
        findings.append(Finding(
            rule_id="SYS-WARN", category="ocr_quality", severity="info", status="info",
            title="처리 경고", detail=w, page=page.page_id))
    return findings


# ----------------------------------------------------------------------------
# 파일 단위 실행
# ----------------------------------------------------------------------------
@dataclass
class FileResult:
    file: str
    pages: list
    findings: list
    products: list
    product_types: list
    skipped_rules: list
    checklist: list = field(default_factory=list)
      # 광고심의점검표 판정 (checklist.ChecklistRow)
    feedback: list = field(default_factory=list)       # 준법 의견 반영 내역 [(의견ID, 대상, 내용, 위치)]


def check_file(pages: list, rules: dict, master: dict, ref_index=None,
               product_id: Optional[str] = None, product_types: Optional[list] = None,
               related_k: int = 3, checklist_cfg: Optional[dict] = None, today=None,
               alt_metadata: Optional[dict] = None) -> FileResult:
    products = detect_products(pages, master, product_id)
    types = set(product_types or [])
    for p in products:
        types |= set(p.get("product_type", []))
    types_known = bool(types)

    findings, skipped = check_required(pages, rules, types, types_known)
    findings += check_review_stamp(pages, rules, today)
    findings += check_alt_mismatch(pages, rules, alt_metadata)
    for page in pages:
        groups = page_groups(page)
        findings += check_prohibited(page, groups, rules)
        findings += check_numeric(page, groups, products, rules)
        findings += check_visual(page, groups, rules)
        findings += check_ocr_quality(page, groups)

    if not products and master.get("products"):
        findings.append(Finding(
            rule_id="SYS-PRODUCT", category="numeric", severity="info", status="info",
            title="상품 식별 실패 — 수치 대조 생략",
            detail="광고 문구에서 상품 마스터의 키워드를 찾지 못했습니다. --product <product_id> 로 상품을 지정하세요.",
            page=pages[0].file if pages else ""))

    if ref_index is not None:
        for f in findings:
            if f.status == "review" and f.category in ("required", "prohibited", "numeric", "visual"):
                q = f.query or f"{f.matched_text} {f.title}"
                f.related = ref_index.search(q, k=related_k, min_score=3.0)

    findings.sort(key=lambda f: (f.status != "review", ["high", "medium", "low", "info"].index(f.severity)
                                 if f.severity in ("high", "medium", "low", "info") else 9))
    from .feedback import apply_to_findings, apply_to_checklist
    fb_log = apply_to_findings(findings, pages, rules)
    rows = []
    if checklist_cfg:
        from .checklist import evaluate_checklist
        rows = evaluate_checklist(checklist_cfg, pages, findings, skipped, types, types_known, products, today)
        fb_log += apply_to_checklist(rows, pages, rules)
    return FileResult(file=pages[0].file if pages else "", pages=pages, findings=findings,
                      products=[p["product_id"] for p in products], product_types=sorted(types),
                      skipped_rules=skipped, checklist=rows, feedback=fb_log)
