# -*- coding: utf-8 -*-
"""`experiments/pilot_nonlife_20261216/manifest.json` 재생성 스크립트 (저장소 커밋용).

원본 수집 스크립트(`/workspace/adv_ocr_pilot_nonlife/build_manifest.py`, 저장소 밖 비공개 보관)와
같은 항목·순서·메타데이터를 만들되, 이미지 폴더 경로를 인자로 받아 어느 환경에서든 재현되게 바꿨다.
이미지 원본(비공개 보관)이 있어야 실행된다 — 이 저장소에는 이미지가 없다(.gitignore 참조).

실행:  python3 experiments/pilot_nonlife_20261216/build_manifest.py /path/to/adv_ocr_pilot_nonlife/images
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone, timedelta

from PIL import Image

KST = timezone(timedelta(hours=9))
COLLECTED_AT = "2026-12-16T10:30:00+09:00"     # 최초 수집 시각(고정 — 재현 시에도 같은 값 기록)
PREFIX = "experiments/pilot_nonlife_20261216/images"
HERE = os.path.dirname(os.path.abspath(__file__))

DTC = "https://direct.lina.co.kr/"
DTC_EVT = "https://direct.lina.co.kr/event/detail?evtSeq=2751"
ACE_OTA = ("https://www.acedirect.co.kr/servlets/common/commonForward.ace"
           "?target=pc/products/product&layout=type1&productGroup=CM&productType=OTA")
IDB = "https://www.idbins.com/main.do"
KB = "https://www.kbinsure.co.kr/main.ec"
SF = "https://www.samsungfire.com/"

CURL = "curl direct download (original file)"
SHOT_IMG = "browser screenshot of image URL at natural size"
SHOT_EL = "browser element screenshot (rendered banner, HTML text + CSS background image)"
ITEMS = [
  dict(id="lina_nl_01", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC,
       image_url="https://www.lina.co.kr/cms/upload/DTC/web/dtc_comn/MAIN_HEROBANNER_01/16/260107_PC_banner.png",
       alt="(alt 없음)", capture_method=CURL,
       page_text_snippet=(
         "이미지 안에는 광고 문구가 없고 3D 치아 일러스트만 있음. 같은 슬라이드의 문구는 페이지 HTML 텍스트로 표시: "
         "'BEST / (무)라이나다이렉트치아보험Ⅲ(갱신형) / 자주받는 치과 충전치료 / 개수 제한없이 든든하게 / 보험료 확인하기 / "
         "갱신 시 보험료가 인상될 수 있습니다.'(렌더링 DOM에서 확인)."),
       note=("다이렉트몰 메인 히어로 슬라이드(1/3, 현재 노출)의 일러스트 레이어. 투명 PNG(1080x990)이고 문구·필수 고지문구는 "
             "이미지가 아니라 HTML에 있음 — 이미지 단독 OCR로는 문구를 얻을 수 없는 유형.")),
  dict(id="lina_nl_02", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC,
       image_url="https://www.lina.co.kr/cms/upload/DTC/web/dtc_comn/MAIN_HEROBANNER_03/7/pc_main_banner_hspz.png",
       alt="(alt 없음)", capture_method=CURL,
       page_text_snippet="이미지 안에 광고 문구 없음(주사기·바이러스 3D 일러스트만). 슬라이드 문구는 HTML 텍스트로 별도 표시됨.",
       note=("같은 히어로 슬라이드 묶음의 다른 1장(파일명 hspz = 입원/수술 계열로 보이나 어느 슬라이드에 매핑되는지는 확인하지 않음). "
             "투명 PNG 1080x990, 문구 없음.")),
  dict(id="lina_nl_03", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC,
       image_url="https://www.lina.co.kr/cms/upload/DTC/web/dtc_comn/MAIN_BANNER_01/48/pc_mainevt_bnr_2609.png",
       alt="(alt 없음)", capture_method=CURL,
       page_text_snippet=("이미지 내 문구: 'EVENT / 다이렉트 보험 가입 시 신세계 상품권 증정! / 100% 당첨 / 최대 30,000원 / "
                          "SHINSEGAE'. 준법감시인 확인필 번호는 이미지 안에 없음."),
       note=("메인 '가입감사이벤트' 영역 배너(초광폭 3540x570, 투명 PNG). 같은 영역의 HTML 링크 텍스트는 "
             "'가입감사이벤트 다이렉트 보험 가입한 모든 분께 신세계 상품권 증정, 이벤트 자세히보기'. "
             "문구가 이미지에 인쇄된 유형.")),
  dict(id="lina_nl_04", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC_EVT,
       image_url="https://direct.lina.co.kr/cms/upload/public/event/2751/dtcevt_detail_img1.png",
       alt="라이나생명 추천 보험에 가입한 모든 분들께 신세계 상품권 최대 3만원을 드려요. 100% 당첨",
       capture_method=CURL,
       page_text_snippet=("이미지 내 문구: 'LINA 라이나생명 다이렉트 / 다이렉트 보험에 가입한 모든 분들께 / 신세계 상품권 / "
                          "최대 3만원을 드려요 / 100% 당첨 / 최대 30,000원 / SHINSEGAE'. 준법감시인 번호는 이미지 안에 없음."),
       note="2026년 12월 가입감사 이벤트 상세 상단 포스터(2250x2700). 문구가 모두 이미지에 인쇄된 유형."),
  dict(id="lina_nl_05", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC_EVT,
       image_url="https://direct.lina.co.kr/cms/upload/public/event/2751/2612_dtcevt_img2.png",
       alt="26년 12월 가입감사 이벤트 내용", capture_method=CURL,
       page_text_snippet=("이미지 내 문구: '이벤트 내용 / 기간 2026.12.01 ~ 2026.12.31 / 참여방법 이벤트 기간 내 라이나생명 다이렉트 "
                          "보험 가입 시 100% 당첨 / 경품발송 2027.02.26(금) / 경품 신세계백화점 모바일 상품권'. "
                          "(페이지 HTML에도 '기간 : 2026-12-01 ~ 2026-12-31 / 대상 : 홈페이지, 모바일 웹/앱 회원 대상'이 텍스트로 있음)"),
       note="이벤트 조건 안내 이미지(2250x2940). 표(table) 형태 텍스트가 이미지에 인쇄되어 구조화 OCR 시험 표본이 됨."),
  dict(id="lina_nl_06", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC_EVT,
       image_url="https://direct.lina.co.kr/cms/upload/public/event/2751/2612_dtcevt_img3.png",
       alt="26년 12월 가입감사 이벤트 관련 안내사항", capture_method=CURL,
       page_text_snippet=("이미지 하단(픽셀 확인)에 '준법감시인확인필 제 2026-M01674호 (2026-11-26 ~ 2027-11-25)' 인쇄. "
                          "그 위로 상품별 유의사항 문단이 이어짐 — 확인된 예: '… 본 상품은 10년마다 갱신을 통해 … 갱신 시 보험료가 인상될 수 있습니다.', "
                          "'(무)라이나다이렉트암보험(해약환급금…)(…)에 대하여 가입 후 91일째부터 … 1년 이내 진단 시 50% 보장됩니다.', "
                          "'(무)라이나다이렉트뇌심보험(해약환급금…)' , "
                          "'(무)라이나다이렉트입원간병보험(해약… 은 부가 특약별로 감액기간이 상이하므로, 상품설명서 및 약…'."),
       note=("세로 초장형 이미지(2250x7257)로 약관 유의사항과 심의필 번호가 모두 픽셀에 인쇄됨. 심의필 번호가 이미지 맨 아래에 있어 "
             "OCR이 하단을 놓치면 '심의필 누락'으로 잘못 판정할 수 있는 표본. 같은 페이지 푸터(HTML)에는 사이트 공통 "
             "'※ 준법감시인확인필 제 2026-M00408호(2026.03.31 ~ 2027.03.30)'가 따로 표시되어 두 번호가 공존함(용도 구분은 확인되지 않음).")),
  dict(id="lina_nl_07", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC_EVT,
       image_url="https://direct.lina.co.kr/cms/upload/public/event/2751/dtcevt_detail_btn4_09.png",
       alt="(무)라이나다이렉트치아보험Ⅲ(갱신형) 보험료 확인하기", capture_method=CURL,
       page_text_snippet=("이미지 내 문구: '(무)라이나다이렉트치아보험Ⅲ (갱신형) / 다이렉트치아보험 / 0~60세까지 / 온가족 가입 가능 / "
                          "보험료 확인하기'."),
       note="이벤트 상세의 베스트 상품 카드(치아, 990x1626). 상품명·설명이 이미지에 인쇄되어 있고 준법감시인 번호는 카드 이미지에 없음."),
  dict(id="lina_nl_08", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC_EVT,
       image_url="https://direct.lina.co.kr/cms/upload/public/event/2751/dtcevt_detail_btn1.png",
       alt="(무)라이나다이렉트암보험(해약환급금미지급형II)(암 치료보험) 보험료 확인하기", capture_method=CURL,
       page_text_snippet=("이미지 내 문구: '(무)라이나다이렉트암보험 (해약환급금미지급형II) / 최신 암 치료까지 대비 / 비갱신형 암 치료보험 / "
                          "(특약 가입 시) / 보험료 확인하기'."),
       note="상품 카드(암 치료보험, 990x1626). '(특약 가입 시)' 조건 표기가 이미지 안 작은 글씨로 들어가 있음."),
  dict(id="lina_nl_09", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC_EVT,
       image_url="https://direct.lina.co.kr/cms/upload/public/event/2751/mo_dtcevt_detail_btn1.png",
       alt="(무)라이나다이렉트암보험(해약환급금미지급형II)(암 진단보험) 보험료 확인하기", capture_method=CURL,
       page_text_snippet=("이미지 내 문구: '(무)라이나다이렉트암보험 (해약환급금미지급형II) / 진단비 꼭 놓치지 마세요 / "
                          "비갱신형 암 진단보험 / (특약 가입 시) / 보험료 확인하기'."),
       note=("같은 암보험의 '진단보험' 카드(990x1626, 파일명은 mo_이지만 해상도는 위 카드와 동일). lina_nl_08(치료보험)과 문구만 다른 "
             "근접 중복 표본으로, OCR이 두 카드의 차이를 구분하는지 보는 대조군(상품명은 같고 '최신 암 치료까지 대비/비갱신형 암 치료보험' vs "
             "'진단비 꼭 놓치지 마세요/비갱신형 암 진단보험'만 다름).")),
  dict(id="lina_nl_10", insurer="라이나생명", insurer_en="lina", segment="생명보험",
       page_url=DTC_EVT,
       image_url="https://direct.lina.co.kr/cms/upload/public/event/2751/dtcevt_detail_btn6.png",
       alt="(무)다이렉트로채우는종신보험(해약환급금 일부지급형) 보험료 확인하기", capture_method=CURL,
       page_text_snippet=("이미지 내 문구: '(무)다이렉트로채우는종신보험 (해약환급금 일부지급형) / 짧게 내고 / 평생 사망보장 / "
                          "7년간 보험료 변동 NO / (7년 납 가입 시) / 보험료 확인하기'."),
       note="상품 카드(종신, 990x1626). '(7년 납 가입 시)' 조건 표기가 이미지 안에 있음."),
  dict(id="lina_pc_01", insurer="라이나손해보험", insurer_en="lina_pc", segment="손해보험",
       page_url=ACE_OTA,
       image_url="https://www.acedirect.co.kr/images/product/top_lina_pc.png",
       alt="Chubb 해외여행보험 가입 시 최대 1만원 CU 상품권 지급!", capture_method=CURL,
       page_text_snippet=("이미지 내 문구: 'CHUBB 에이스손해보험 X 라이나생명 A Chubb Company / CU모바일상품권 / "
                          "Chubb 해외여행보험 가입 시 최대 1만원 CU 상품권 지급!'. 이미지에는 준법감시인 번호 없음. "
                          "같은 페이지 HTML에는 '준법감시인 심의필 Digital-2026-051(2026.05.21~2027.05.20)'가 표시됨."),
       note=("라이나손해보험(구 에이스손해보험, Chubb 그룹) 다이렉트 해외여행보험 상품 페이지 상단 배너. 회사명이 두 개로 표기된 "
             "합작 표기('에이스손해보험 X 라이나생명')가 이미지에 인쇄된 사례. 심의필은 이미지에 없고 HTML에만 있는 분리 구조.")),
  dict(id="lina_pc_02", insurer="라이나손해보험", insurer_en="lina_pc", segment="손해보험",
       page_url=ACE_OTA,
       image_url="https://www.acedirect.co.kr/images/product/top_etc.png",
       alt="Chubb 해외여행보험 가입 시 최대 1만원 CU 상품권 지급!", capture_method=CURL,
       page_text_snippet=("이미지 내 문구: '단 3일! / 가입고객을 위한 특별한 혜택 / CU모바일상품권 / "
                          "Chubb 해외여행보험 가입 시 최대 1만원 CU 상품권 지급!'."),
       note=("같은 페이지의 기간 한정(단 3일) 프로모션 배너 560x321, 투명 PNG. 이미지에 기간(날짜) 표기가 없어 '기간 한정' 문구만 "
             "OCR로는 잡히고 실제 기간은 알 수 없는 사례.")),
  dict(id="lina_pc_03", insurer="라이나손해보험", insurer_en="lina_pc", segment="손해보험",
       page_url=ACE_OTA,
       image_url="https://www.acedirect.co.kr/images/etc/img_product_banner.png",
       alt="(alt 없음 — 페이지 CSS 배경 이미지로 삽입)",
       capture_method=CURL,
       page_text_snippet="이미지 내 문구: '예금보험공사 / 보호금융상품 / 1인당 최고 1억원'.",
       note=("상품 광고가 아니라 예금보험공사 보호금융상품 고지 이미지(591x382). 페이지에서 CSS background-image로 삽입되어 "
             "alt가 존재하지 않음 — alt 기반 수집이 놓치는 유형의 표본.")),
  dict(id="db_01", insurer="DB손해보험", insurer_en="db", segment="손해보험",
       page_url=IDB,
       image_url="https://www.idbins.com/pcweb/bizxpress/main/ba/__media/bnr_main_rolling_20260209.png",
       alt=("1332 실손보험 악용 보험사기 근절 위한 금감원 특별 신고 포상기간 안내 보험사기 혐의 병원 등 제보 시 최대 5천만원의 "
            "특별포상금 지급"),
       capture_method=CURL,
       page_text_snippet=("이미지 내 문구: '실손보험 악용 보험사기 근절 위한 금감원 특별 신고 포상기간 안내 / 보험사기 혐의 병원 등 "
                          "제보 시 최대 5천만원의 특별포상금 지급 / 1332(전화 아이콘)'. 준법감시인 번호 없음."),
       note=("DB손해보험 다이렉트(www.idbins.com) 메인의 롤링 공지 배너(793x214). 상품 광고가 아닌 공익·신고 안내 성격. "
             "alt 텍스트가 배너 문구를 거의 그대로 담고 있어 alt/픽셀 대조 표본으로도 쓸 수 있음.")),
  dict(id="db_02", insurer="DB손해보험", insurer_en="db", segment="손해보험",
       page_url=IDB,
       image_url="https://www.idbins.com/pcweb/bizxpress/main/ba/__media/hero_minicancer_in.png",
       alt="(alt 없음)", capture_method=CURL,
       page_text_snippet=("이미지 하단에 활 모양으로 휘어진 작은 글씨 '준법감시인확인필_제2026-17587호(2026.11.12~2027.11.11)'가 "
                          "인쇄되어 있음(확대해 육안 확인). 그 외 광고 문구는 이미지에 없음."),
       note=("메인 상품 히어로의 일러스트 레이어(690x690). 준법감시인 번호가 원호를 따라 곡선으로 배치되고 일부 구간이 파란 서류 "
             "이미지 위를 지나 대비가 낮아, 곡선 텍스트 OCR 시험 표본으로 적합. 슬라이드의 상품명·문구는 HTML 쪽에 있음.")),
  dict(id="db_03", insurer="DB손해보험", insurer_en="db", segment="손해보험",
       page_url=IDB,
       image_url="https://www.idbins.com/pcweb/bizxpress/main/ba/__media/hero_homefire202608_in.png",
       alt="(alt 없음)", capture_method=CURL,
       page_text_snippet=("이미지 하단에 '준법감시인확인필_제2026-16019호(2026.08.27~2027.08.26)'가 곡선으로 인쇄되어 있음"
                          "(확대해 육안 확인). 그 외 광고 문구는 이미지에 없음."),
       note=("주택화재 계열 히어로 일러스트 레이어(690x690). db_02와 같은 곡선 심의필 표기 방식이지만 배경색이 밝아 대비가 다름.")),
  dict(id="kb_01", insurer="KB손해보험", insurer_en="kb", segment="손해보험",
       page_url=KB,
       image_url="(페이지 내 CSS 배경 이미지 + HTML 텍스트 오버레이 — 단일 이미지 URL 없음)",
       alt="(렌더링 캡처 — 배너 링크의 접근성 텍스트: 'KB 금쪽같은 펫보험 / 2026 한국서비스품질지수 1위 펫보험 부문 수상 / "
           "준법감시인 심의필 제2026-2280호 (2026.08.14~2027.08.13)')",
       capture_method=SHOT_EL,
       page_text_snippet=("렌더링 화면 문구: 'KB 금쪽같은 펫보험 / 2026 한국서비스품질지수 1위 펫보험 부문 수상 / "
                          "준법감시인 심의필 제2026-2280호 (2026.08.14~2027.08.13) / 상품 자세히보기'."),
       note=("KB손해보험 메인 비주얼 배너 1번. 이미지 파일(배경 JPG, 원본 2970x1110)에는 문구가 없고 문구·심의필이 모두 HTML 텍스트라, "
             "KB손해보험 도메인이 해외 IP를 막아(셸 curl 000) 원본 다운로드 대신 국내 IP 브라우저에서 배너 요소를 렌더링 캡처함"
             "(990x370, 원본 배경 이미지와 픽셀 동일 아님·HTML 텍스트 합성). 이미지 단독 OCR로는 심의필이 누락되는 유형.")),
  dict(id="kb_02", insurer="KB손해보험", insurer_en="kb", segment="손해보험",
       page_url=KB,
       image_url="(페이지 내 CSS 배경 이미지 + HTML 텍스트 오버레이 — 단일 이미지 URL 없음)",
       alt="(렌더링 캡처 — 배너 링크의 접근성 텍스트: '월급 외 수입 만들고 싶다면, KB-N잡러로 월 300만원 이상 벌어가세요 / "
           "대기업의 믿을 수 있는 알바 / 준법감시인 심의필 제2026-0684호 (2026.03.24~2027.03.23)')",
       capture_method=SHOT_EL,
       page_text_snippet=("렌더링 화면 문구: '월급 외 수입 만들고 싶다면, / KB-N잡러로 / 월 300만원 이상 벌어가세요 / 대기업의 믿을 수 있는 알바 / "
                          "준법감시인 심의필 제2026-0684호 (2026.03.24~2027.03.23) / 지금 알아보기'."),
       note=("KB손해보험 메인 비주얼 배너(3번 슬라이드, KB-N잡러). kb_01과 같은 방식의 렌더링 캡처(990x370). "
             "배너 이미지 자체에는 '절전리 모집중' 리본 그래픽만 있고 문구는 HTML.")),
  dict(id="sf_01", insurer="삼성화재", insurer_en="samsungfire", segment="손해보험",
       page_url=SF,
       image_url="https://www.samsungfire.com/v2/resources/images/main/homepage/banner/main_vis_banner_39.png",
       alt="(alt 없음)", capture_method=CURL,
       page_text_snippet="이미지 안에는 '명의' 글자가 돋보기 안에 들어간 3D 일러스트만 있고 광고 문구·심의필 없음.",
       note=("삼성화재 메인의 비주얼 배너 이미지 레이어(투명 PNG 1020x1020). 삼성화재는 메인·이벤트 페이지 문구를 모두 HTML 텍스트로 "
             "렌더링해(예: 이벤트 페이지 F_100_010_107.html에 이미지 0건) 이미지 광고 파일이 거의 없음 — HTML+PNG 분리 구조의 극단 표본.")),
]


def main(images_dir: str, out_path: str) -> None:
    out = []
    for it in ITEMS:
        p = os.path.join(images_dir, it["id"] + ".png")
        im = Image.open(p)
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        rec = {
            "id": it["id"],
            "insurer": it["insurer"],
            "insurer_en": it["insurer_en"],
            "segment": it["segment"],
            "page_url": it["page_url"],
            "image_url": it["image_url"],
            "file": "%s/%s.png" % (PREFIX, it["id"]),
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

    by_insurer = {}
    for r in out:
        by_insurer[r["insurer"]] = by_insurer.get(r["insurer"], 0) + 1

    manifest = {
        "project": "adv_ocr_pilot_nonlife",
        "purpose": ("보험 광고 준법검수 연구(규칙기반 OCR adreview vs LLM 판정) 입력 확대 — 라이나생명·라이나손해보험 집중 및 "
                    "주요 손해보험사 공식 홈페이지 공개 이미지 광고"),
        "collected_at": COLLECTED_AT,
        "collected_by": "Pickle (이종재 님 작업 대행) / 공개 페이지만 열람, 로그인·개인정보·결제 없음",
        "environment": "browser: Chrome(국내 IP exit KR) / shell: Linux(해외 IP — 일부 보험사가 해외 IP 차단)",
        "count": len(out),
        "count_by_insurer": by_insurer,
        "count_by_segment": {
            "생명보험": sum(1 for r in out if r["segment"] == "생명보험"),
            "손해보험": sum(1 for r in out if r["segment"] == "손해보험"),
        },
        "items": out,
        "regenerated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "regenerated_from_images_dir": images_dir,
        "note": "이미지 원본은 저작권·비공개 보관 원칙에 따라 커밋하지 않는다(.gitignore experiments/*/images/).",
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    # SHA256SUMS.txt (정렬된 id 순 + manifest.json)
    lines = ["%s  %s" % (r["sha256"], r["file"]) for r in sorted(out, key=lambda x: x["id"])]
    mp = out_path
    lines.append("%s  %s/manifest.json" % (hashlib.sha256(open(mp, "rb").read()).hexdigest(),
                                           os.path.basename(HERE) and "experiments/pilot_nonlife_20261216"))
    sums_path = os.path.join(os.path.dirname(os.path.abspath(out_path)), "SHA256SUMS.txt")
    with open(sums_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("items:", len(out), by_insurer)
    for r in out:
        print(r["id"], r["width"], r["height"], r["file_size_bytes"], r["sha256"][:16])
    print("regenerated_at 은 실행 시각으로 바뀐다. 연구 기록용 원본 manifest.json 과 바이트까지 맞추려면"
          " regenerated_at/regenerated_from_images_dir 를 수집 당시 값으로 고정해 비교하라.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    images = sys.argv[1]
    outp = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "manifest.json")
    main(images, outp)
