# -*- coding: utf-8 -*-
"""파일럿 `manifest.json` 재생성 스크립트 (저장소 커밋용).

원본(`adv_ocr_pilot/build_manifest.py`)과 같은 항목·순서를 만들되,
이미지 폴더 경로를 인자로 받아 어느 환경에서든 재현할 수 있게 바꿨다.
이미지 원본(비공개 보관)이 있어야 실행된다 — 이 저장소에는 이미지가 없다.

실행:  python3 experiments/pilot_20261216/build_manifest.py /path/to/adv_ocr_pilot/images
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone, timedelta

from PIL import Image

KST = timezone(timedelta(hours=9))
COLLECTED_AT = "2026-12-16T08:10:00+09:00"   # 최초 수집 시각(고정 — 재현 시에도 같은 값 기록)
BA = "https://www.shinhanlife.co.kr/bizxpress/cdh"

# 12건의 출처·성격 기록. file 키는 이미지 폴더 안의 실제 파일명.
items = [
    dict(
        insurer="라이나생명", insurer_en="lina", file="lina_01.png",
        page_url="https://direct.lina.co.kr/event",
        image_url="https://www.lina.co.kr/cms/upload/public/admin/pc_dtcevt_list2510.png",
        alt="다이렉트 보험 가입 시 신세계 상품권",
        page_text_snippet="이미지 내 문구: '다이렉트 보험 가입 시 신세계 상품권 증정 / 최대 30,000원 당첨' (alt: 다이렉트 보험 가입 시 신세계 상품권). 준법감시인 확인필 번호는 이미지·주변 텍스트에 없음.",
        note="다이렉트보험 이벤트 목록 썸네일. 같은 파일이 목록의 4개 항목에 중복 사용되며 pc_dtcevt_list2610.png와 바이트 단위로 동일(SHA-256 일치). 원본 파일을 직접 내려받음(HTTP 200, 해외 IP 허용).",
        capture_method="curl direct download (original file)",
    ),
    dict(
        insurer="삼성생명", insurer_en="samsung", file="samsung_01.png",
        page_url="https://www.samsunglife.com/main/PDP-MAMAI000000M",
        image_url="https://www.samsunglife.com/dcms/upload/2026/11/16/PCmainbn01_1136x350_F2F4FF.png",
        alt="(alt 없음)",
        page_text_snippet="슬라이드 1 문구(HTML): '10년간 확정이율 연 4.4% 굴려받는 연금보험 / +유지보너스 총 10%(세전, 사업비 차감후 연복리)'. 이미지 안에는 연금리 막대그래프(1년 97%, 5년 118%, 10년 150%)와 '*해지 시 원금손실 가능'만 있음.",
        note="투명 PNG 일러스트 레이어 + HTML 텍스트 오버레이 구조. 광고 문구 대부분이 이미지 밖(HTML)에 있어 OCR 단독으로는 문구를 얻을 수 없음. 데스크톱 홈(www.samsunglife.com)은 브라우저에서 스크립트가 실행되지 않아 빈 화면이었고, 모바일 도메인(m.samsunglife.com)으로 들어가 데스크톱 메인(PDP-MAMAI000000M)으로 이동해 수집함.",
        capture_method="curl direct download (original file)",
    ),
    dict(
        insurer="삼성생명", insurer_en="samsung", file="samsung_02.png",
        page_url="https://www.samsunglife.com/main/PDP-MAMAI000000M",
        image_url="https://www.samsunglife.com/dcms/upload/2026/12/07/mainbnpc_1136x350_FFEEEE.png",
        alt="(alt 없음)",
        page_text_snippet="이미지 내 문구: '생명보험협회 신뢰 계 2026-13457호 (2026.12.03~2027.12.02)' — 심의필 번호가 이미지 픽셀에 인쇄되어 있음. 슬라이드 문구(HTML)와의 대응은 특정하지 못함.",
        note="슬라이드 6종 중 하나(2026-12-07 업로드분). 추정: 은퇴·연금 관련 슬라이드(확인되지 않음). 준법 관련 번호가 이미지 안에 있어 OCR 검증 대상이 되는 표본.",
        capture_method="curl direct download (original file)",
    ),
    dict(
        insurer="신한라이프", insurer_en="shinhan", file="shinhan_01.png",
        page_url="https://www.shinhanlife.co.kr/hp/cdha0010.do",
        image_url=BA + "/cdha/mm/__media/%EC%B9%98%EC%95%84%EB%B3%B4%ED%97%98-PC-1136_174.png",
        alt="필요한 보장만 담은 똑똑한 치아보험. 신한슈퍼SOL쏠한치아보험(무배당)(일반보장형), 신한슈퍼SOL쏠한치아보험(무배당)(자녀보장형). 5년 집중보장. 신한라이프.",
        page_text_snippet="이미지 내 문구: '필요한 보장만 담은 똑똑한 치아보험 / 신한슈퍼SOL쏠한치아보험(무배당)(일반보장형)・(자녀보장형) / 5년 집중보장 / 준법감시인 심의필 202608-119-10(2026.08.20~2027.08.19)'.",
        note="상품 광고 배너(가로). 광고 문구 전체와 준법감시인 심의필 번호가 이미지 안에 있음 — 파일럿에서 가장 이상적인 유형.",
        capture_method="python requests direct download (original file)",
    ),
    dict(
        insurer="신한라이프", insurer_en="shinhan", file="shinhan_02.png",
        page_url="https://www.shinhanlife.co.kr/hp/cdha0010.do",
        image_url=BA + "/cdha/mm/__media/%EC%B9%98%EC%95%84%EB%B3%B4%ED%97%98-MO-640x620.png",
        alt="필요한 보장만 담은 똑똑한 치아보험. 신한슈퍼SOL쏠한치아보험(무배당)(일반보장형), 신한슈퍼SOL쏠한치아보험(무배당)(자녀보장형). 5년 집중보장. 신한라이프.",
        page_text_snippet="이미지 내 문구: shinhan_01과 같은 상품 광고의 세로형(모바일) 버전. '필요한 보장만 담은 똑똑한 치아보험 / 신한슈퍼SOL쏠한치아보험(무배당)(일반보장형)・(자녀보장형) / 5년 집중보장 / 준법감시인 심의필 202608-119-9(2026.08.20~2027.08.19)'.",
        note="같은 상품 광고의 세로형(640x620) 표본. 가로(PC)판의 심의번호는 202608-119-10, 이 세로(모바일)판은 202608-119-9로 끝자리가 다름(각각 확대해 육안 확인) — 한 글자 차이라 OCR 인식 정확도를 가르는 표본이 됨.",
        capture_method="python requests direct download (original file)",
    ),
    dict(
        insurer="신한라이프", insurer_en="shinhan", file="shinhan_03.jpg",
        page_url="https://www.shinhanlife.co.kr/hp/cdha0010.do",
        image_url=BA + "/imglink/__media/APP_%EB%8C%80%EA%B3%A0%EA%B0%9D%EA%B0%80%EC%9E%85%ED%9B%84_%EC%8D%B8%EB%84%A4%EC%9D%BC_936x444.jpg",
        alt="클릭 한 번으로 행운을 잡으세요!",
        page_text_snippet="이미지 내 문구: 'super SOL출시 기념 더블 이벤트 / 클릭 한 번으로 행운을 잡으세요! / 올여름, 신한라이프가 cool하게 쏩니다!'",
        note="상품 광고가 아닌 이벤트(가입 유도) 이미지. 준법감시인 심의필 번호 없음 — 상품 광고와 이벤트 광고의 규제 문구 차이를 비교하는 표본.",
        capture_method="python requests direct download (original file)",
    ),
    dict(
        insurer="교보생명", insurer_en="kyobo", file="kyobo_01.png",
        page_url="https://www.kyobo.com/",
        image_url="https://www.kyobo.com/dgt/web/pc/common/img/main/main_visual_kyogam.png",
        alt="건강보험도 역시 교보로부터. 자세히 알아보기",
        page_text_snippet="이미지 내 문구: '건강보험도 역시 교보로부터 / 자세히 알아보기'. 준법감시인 확인필 번호는 이미지 안에 없음.",
        note="교보생명은 해외 IP 요청을 403 '해외 접속 제한 안내'로 막아 셸에서 원본 다운로드가 불가했음. 브라우저(국내 IP)에서 원본 이미지 주소를 직접 열어 1:1(DPR=1) 표시한 뒤 화면 캡처로 저장 — 픽셀 크기는 원본과 같으나(1120x476) 파일 바이트는 원본과 다름(재인코딩).",
        capture_method="browser screenshot of image URL at natural size (site blocks non-Korean IPs)",
    ),
    dict(
        insurer="KB라이프생명", insurer_en="kblife", file="kblife_01.png",
        page_url="https://www.kblife.co.kr/",
        image_url="https://www.kblife.co.kr/contents/channel/resource/C8B0B7612B5349189530CF9F1D4BD80B.png",
        alt="보험료 인상없는 KB 착한암보험 무배당 [경품받기]",
        page_text_snippet="이미지 내 문구: 'KB 착한암보험 무배당 / 보험료 인상없는 KB 착한암보험 무배당 / [경품받기] / 100세까지 보장! / 신세계 상품권 30,000원 / 100세 만기 시'. 준법감시인 확인필 번호는 이미지 안에 없음.",
        note="메인 '혜택' 영역의 상품 광고 이미지. KB라이프는 '일부 지역(해외) 서비스 이용 제한' 안내로 셸 다운로드가 막혀, 브라우저에서 원본 URL을 1:1로 열어 화면 캡처로 저장(원본 크기 774x434와 동일, 바이트는 재인코딩).",
        capture_method="browser screenshot of image URL at natural size (site blocks non-Korean IPs)",
    ),
    dict(
        insurer="KB라이프생명", insurer_en="kblife", file="kblife_02.png",
        page_url="https://www.kblife.co.kr/",
        image_url="https://www.kblife.co.kr/contents/channel/resource/promotion/8AF5623A99A04EBFAEAB355BB38767A4.png",
        alt="(배너 문구는 HTML 오버레이)",
        page_text_snippet="슬라이드 문구(HTML): '무엇이든 물어보세요 / 궁금증 해결소 OPEN! / 다이소 모바일 금액권 10,000원'. 이미지 안에는 곰 캐릭터와 '10,000원' 금액 배지만 있음.",
        note="메인 상단 슬라이드 배너(1200x400) 5종 중 1종. 문구는 HTML, 이미지는 일러스트 레이어. 화면 캡처 방식(해외 IP 차단).",
        capture_method="browser screenshot of image URL at natural size (site blocks non-Korean IPs)",
    ),
    dict(
        insurer="흥국생명", insurer_en="heungkuk", file="heungkuk_01.png",
        page_url="https://www.heungkuklife.co.kr/index.do",
        image_url="https://www.heungkuklife.co.kr/hk_web/img/main/HPMain_bottomC_img001.jpg",
        alt="(무) 흥국생명 다재다능1540보험/ 고등학생,대학생,취업준비생,사회초년생,신혼부부 대한민국청년이라면 누구나! / 준법감시필 25-FA1-000015(2025.3.10~2026.3.18)",
        page_text_snippet="이미지 내 문구: '(무)흥국생명 다재다능1540보험 / 고등학생, 대학생, 취업준비생, 사회초년생, 신혼부부 / 대한민국청년이라면 누구나!' + 하단 '준법감시필 25-FA1-000015 (2025.3.19~2026.3.18)'.",
        note="'이달의 상품' 영역. alt 텍스트의 심의 기간은 2025.3.10~2026.3.18인데 이미지 픽셀에는 2025.3.19~2026.3.18로 인쇄되어 있음(확대해 육안 확인). 심의 기간(2026.3.18)이 오늘(2026-12-16) 기준 이미 지난 상태로 보이나, 표시 기준·갱신 여부는 확인되지 않음. 화면 캡처 방식(해외 IP 차단).",
        capture_method="browser screenshot of image URL at natural size (site blocks non-Korean IPs)",
    ),
    dict(
        insurer="흥국생명", insurer_en="heungkuk", file="heungkuk_02.png",
        page_url="https://www.heungkuklife.co.kr/index.do",
        image_url="https://www.heungkuklife.co.kr/upload/board/202512/20251230102454396977116695.png",
        alt="고객감사 이벤트 보험계약대출 신규이용시 금리 할인 해드려요 대출가산금리 0.3% ~ 최대 1.5%할인 기간 2025.05.29 ~ 2026.12.31 대상 예정이율 4%이상 확정형 상품 * 자세한 사항은 공지사항을 확인해주세요",
        page_text_snippet="이미지 내 문구: '고객감사 이벤트 / 보험계약대출 신규 이용 시 금리 할인 해드려요 / 대출가산금리 0.3% ~ 최대 1.5% 할인 / 기간 2024.01.11 ~ 2026.12.31 / 대상 예정이율 4% 이상 확정형 상품 / * 자세한 사항은 공지사항을 확인해주세요'.",
        note="세로형(원본 324x543) 이벤트 배너. alt 텍스트의 기간은 2025.05.29~2026.12.31인데 이미지에는 2024.01.11~2026.12.31로 인쇄되어 있어 불일치(둘 다 원문 그대로 기록). 브라우저 캡처 시 겹친 크롬 이미지 뷰어 화살표(우측 12~18px)를 잘라내 저장했으므로 저장 크기는 306x543. 준법감시인 확인필 번호 없음.",
        capture_method="browser screenshot of image URL at natural size, right edge trimmed 18px (site blocks non-Korean IPs)",
    ),
    dict(
        insurer="흥국생명", insurer_en="heungkuk", file="heungkuk_03.png",
        page_url="https://www.heungkuklife.co.kr/index.do",
        image_url="https://www.heungkuklife.co.kr/upload/board/202607/20260713152436252731478485.png",
        alt="복잡한 서류, 병원 방문없이 실손 보험 간편청구 실손24 이제 병원에서 치료를 받은 즉시, 언제 어디서든 실손 24로 실손보험금을 청구해 보세요. ...",
        page_text_snippet="이미지 내 문구: '복잡한 서류, 병원 방문없이 / 실손 보험 간편청구 / 실손24 / 이제 병원에서 치료를 받은 즉시, 언제 어디서든 실손24로 실손보험금을 청구해 보세요.'",
        note="세로형(원본 324x543) 서비스 광고 배너. 브라우저 캡처 시 겹친 크롬 이미지 뷰어 화살표를 잘라내 저장 크기는 312x543. 준법감시인 확인필 번호 없음.",
        capture_method="browser screenshot of image URL at natural size, right edge trimmed 12px (site blocks non-Korean IPs)",
    ),
]


def main(images_dir: str, out_path: str) -> None:
    out = []
    for it in items:
        p = os.path.join(images_dir, it["file"])
        im = Image.open(p)
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        rec = {
            "id": os.path.splitext(it["file"])[0],
            "insurer": it["insurer"],
            "insurer_en": it["insurer_en"],
            "page_url": it["page_url"],
            "image_url": it["image_url"],
            "file": f"adv_ocr_pilot/images/{it['file']}",
            "width": im.size[0],
            "height": im.size[1],
            "format": im.format,
            "file_size_bytes": os.path.getsize(p),
            "alt": it["alt"],
            "collected_at": COLLECTED_AT,
            "sha256": h,
            "page_text_snippet": it["page_text_snippet"],
            "capture_method": it["capture_method"],
            "note": it["note"],
        }
        out.append(rec)

    manifest = {
        "project": "adv_ocr_pilot",
        "purpose": "보험 광고 준법검수 연구(규칙기반 OCR adreview vs LLM 판정) 파일럿 입력 데이터 — 보험사 공식 홈페이지 공개 이미지 광고",
        "collected_at": COLLECTED_AT,
        "collected_by": "Pickle (이종재 님 작업 대행) / 공개 페이지만 열람, 로그인·개인정보·결제 없음",
        "environment": "browser: Chrome(국내 IP) / shell: Linux(해외 IP, 일부 보험사가 해외 IP 차단)",
        "count": len(out),
        "insurers_covered": sorted({r["insurer"] for r in out}),
        "items": out,
        "regenerated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "regenerated_from_images_dir": images_dir,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("items:", len(out))
    for r in out:
        print(r["id"], r["width"], r["height"], r["file_size_bytes"], r["sha256"][:16])
    print("주의: regenerated_at 필드는 재실행 때마다 달라진다. 연구 기록용 원본 manifest.json과"
          " 바이트까지 동일하게 맞추려면 regenerated_at 값을 2026-12-16T08:10:00+09:00 실행 당시 값으로 고정해 비교하라.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    images = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifest.json")
    main(images, out)
