# -*- coding: utf-8 -*-
"""군 B — SNS·블로그·GA 공개 보험 광고 이미지 수집기 (2026-12-19).

- 공개 페이지만 읽는다(로그인·개인정보 입력·결제 없음).
- 네이버 블로그 검색으로 보험 키워드(암·실손·치아·운전자·종신·연금 등) 결과를 모아,
  각 블로그 글(m.blog.naver.com 모바일 문서) 본문 이미지 중 광고 카드뉴스로 쓰이는
  큰 이미지(가로 300px 이상, 세로 200px 이상)를 원본에 가까운 크기(?type=w1600)로 내려받는다.
- 기존 49건(adv_ocr_pilot 12 + adv_ocr_pilot_nonlife 19 + adv_ocr_illegal_pilot 18)과
  URL·SHA-256이 겹치지 않는 것만 새로 담는다.
- 이미지 원본은 experiments/corpus_expand_20261219/sns_ga/ 에 로컬 저장만 하고
  커밋하지 않는다(.gitignore). 메타데이터(출처 URL·해시·해상도)만 커밋한다.
- 글 제목·본문 발췌에 들어갈 수 있는 전화번호는 마스킹한다.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
IMGDIR = HERE / "sns_ga"
IMGDIR.mkdir(parents=True, exist_ok=True)

UUID = Path(os.environ.get("ADV_EXCLUSIONS", HERE / "existing_49_exclusions.json"))

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
KST = timezone(timedelta(hours=9))

KEYWORDS = [
    "암보험", "실손보험", "치아보험", "운전자보험", "종신보험",
    "연금보험", "간병인보험", "어린이보험", "유병자보험", "태아보험",
]
TARGET_IMAGES = 50
PER_KEYWORD_CAP = 10      # 키워드별 상한 — 한 키워드에 쏠리지 않게 고르게 담는다
MIN_W, MIN_H = 300, 200

PHONE = re.compile(r"(?<![\d-])(?:0\d{1,2}[-.]\d{3,4}[-.]\d{4}|01\d{8,9})(?!\d)")
OPENKAKAO = re.compile(r"(?:https?://)?open\.kakao\.com/\S+")


def mask(text: str) -> str:
    t = OPENKAKAO.sub("[오픈카톡링크]", text)
    t = PHONE.sub("[전화번호]", t)
    return t


def get(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def text_lines(fragment: str) -> list[str]:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", fragment, flags=re.S)
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "\n", s)
    s = html.unescape(s)
    out, prev = [], None
    for ln in s.split("\n"):
        ln = re.sub(r"[\u200b\xa0]+", " ", ln).strip()
        if not ln or ln == prev:
            continue
        out.append(ln)
        prev = ln
    return out


def search_blog(keyword: str, start: int = 1) -> list[tuple[str, str, str]]:
    """네이버 블로그 검색 결과에서 (blog_id, log_no, title) 목록을 뽑는다."""
    q = urllib.parse.quote(keyword)
    url = f"https://search.naver.com/search.naver?ssc=tab.blog.all&query={q}&start={start}"
    page = get(url).decode("utf-8", "ignore")
    seen: list[tuple[str, str, str]] = []
    for mm in re.finditer(r'href="https://blog\.naver\.com/([\w.\-]+)/(\d+)"', page):
        item = (mm.group(1), mm.group(2), "")
        if item not in seen:
            seen.append(item)
    return seen


def collect_post(blog_id: str, log_no: str) -> dict:
    mobile = f"https://m.blog.naver.com/{blog_id}/{log_no}"
    page = get(mobile).decode("utf-8", "ignore")
    title = ""
    mt = re.search(r'<meta property="og:title" content="([^"]*)"', page)
    if mt:
        title = html.unescape(mt.group(1)).replace(" : 네이버 블로그", "").strip()
    i = page.find('<div class="se-main-container">')
    body_html = page[i:] if i >= 0 else page
    j = body_html.find("<!-- _BLOG_CONTENTS_TAIL -->")
    if j > 0:
        body_html = body_html[:j]
    lines = text_lines(body_html)
    urls: list[str] = []
    for src in re.findall(r'<img[^>]+src="([^"]+)"', body_html):
        if "phinf.pstatic.net" not in src:
            continue
        base = re.sub(r"\?type=.*$", "", html.unescape(src))
        if base not in urls:
            urls.append(base)
    return {"title": title, "lines": lines, "urls": urls,
            "page_url": f"https://blog.naver.com/{blog_id}/{log_no}"}


def main() -> int:
    excl = json.loads(UUID.read_text(encoding="utf-8"))
    excl_urls = set(excl.get("urls", [])) | set(excl.get("urls_public", []))
    excl_sha = set(excl["sha256"])
    existing_before = excl_urls

    out_path = HERE / "sns_ga_sources.json"
    if out_path.exists():
        records = json.loads(out_path.read_text(encoding="utf-8"))
    else:
        records = []
    seen_sha = set(excl_sha) | {r["sha256"] for r in records}
    seen_posts = set()
    for r in records:
        seen_posts.add(r["page_url"])
    # 기존 49건에 쓰인 블로그 글은 다시 쓰지 않는다
    for u in excl_urls:
        if "blog.naver.com/" in u:
            seen_posts.add(u)

    visited_blogs = {r.get("channel_name") for r in records}
    seq = len(records)

    def save_record(rec):
        records.append(rec)
        out_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    for kw in KEYWORDS:
        if len(records) >= TARGET_IMAGES:
            break
        kw_saved = 0
        try:
            cands = search_blog(kw)
        except Exception as e:  # noqa: BLE001
            print("search fail", kw, e, flush=True)
            continue
        print(f"[{kw}] search candidates {len(cands)}", flush=True)
        for blog_id, log_no, _ in cands:
            if len(records) >= TARGET_IMAGES or kw_saved >= PER_KEYWORD_CAP:
                break
            page_url = f"https://blog.naver.com/{blog_id}/{log_no}"
            if page_url in seen_posts or page_url in existing_before:
                continue
            if blog_id in visited_blogs:      # 한 블로그에서 여러 글을 쓰지 않는다(채널 다양성)
                continue
            try:
                post = collect_post(blog_id, log_no)
            except Exception as e:  # noqa: BLE001
                print("  post fail", page_url, type(e).__name__, e, flush=True)
                continue
            saved_any = False
            for base in post["urls"][:4]:
                if len(records) >= TARGET_IMAGES or kw_saved >= PER_KEYWORD_CAP:
                    break
                data = None
                used_q = None
                for q in ("?type=w1600", "?type=w966", "?type=w800"):
                    try:
                        d = get(base + q)
                    except Exception:  # noqa: BLE001
                        continue
                    try:
                        im = Image.open(io.BytesIO(d))
                        im.load()
                    except Exception:  # noqa: BLE001
                        continue
                    if im.width < MIN_W or im.height < MIN_H:
                        break
                    data, used_q, img = d, q, im
                    break
                if data is None:
                    continue
                sha = hashlib.sha256(data).hexdigest()
                if sha in seen_sha:
                    continue
                fmt = (img.format or "PNG").upper()
                ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}.get(fmt, "png")
                seq += 1
                fname = f"sns_{seq:03d}.{ext.lower()}"
                (IMGDIR / fname).write_bytes(data)
                seen_sha.add(sha)
                seen_posts.add(page_url)
                visited_blogs.add(blog_id)
                rec = {
                    "id": f"sns_{seq:03d}",
                    "group": "sns_ga",
                    "source_type": "네이버 블로그",
                    "company": None,
                    "channel": "네이버 블로그(보험 리모델링·설계사·GA 계열 블로그)",
                    "channel_name": blog_id,
                    "page_url": page_url,
                    "image_url": base + used_q,
                    "file": f"experiments/corpus_expand_20261219/sns_ga/{fname}",
                    "width": img.width,
                    "height": img.height,
                    "format": fmt,
                    "file_size_bytes": len(data),
                    "collected_at": datetime.now(KST).isoformat(timespec="seconds"),
                    "sha256": sha,
                    "capture_method": "curl-equivalent direct download (original file, blog.naver CDN)",
                    "title": mask(post["title"])[:200],
                    "page_text_snippet": mask(" / ".join(post["lines"][:6]))[:300],
                    "keyword": kw,
                    "note": "네이버 블로그 검색 결과의 공개 글 본문 이미지(카드뉴스·상품 안내). 연락처는 메타데이터에서 마스킹.",
                }
                save_record(rec)
                saved_any = True
                kw_saved += 1
                print(f"  saved {rec['id']} {img.width}x{img.height} {blog_id} {post['title'][:40]}", flush=True)
                if sum(1 for r in records if r["channel_name"] == blog_id) >= 2:
                    break
            if saved_any:
                time.sleep(0.3)
    print("TOTAL", len(records), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
