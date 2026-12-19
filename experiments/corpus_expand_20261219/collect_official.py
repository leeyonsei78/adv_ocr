# -*- coding: utf-8 -*-
"""군 A — 주요 생·손보사 공식 홈페이지 광고 배너/상품 카드 + 공식 블로그 카드뉴스 수집기 (2026-12-19).

- 공개 페이지만 열람했다(로그인·개인정보 입력·결제 없음).
- 이미지 원본은 experiments/corpus_expand_20261219/official/ 에 로컬 저장만 하고 커밋하지 않는다(.gitignore).
- 기존 49건(URL·SHA-256)과 겹치지 않는 신규만 담는다.
- 교보생명 main_visual_fp.png 1건은 해외 IP 차단(HTTP 403)으로 국내 IP 브라우저(exit KR)에서
  이미지 주소를 1:1(DPR=1)로 표시한 화면을 캡처해 이미지 영역(1120x476)만 잘라 저장했다
  (원본 바이트와 재인코딩 차이 있음 — capture_method 참고).
- 나머지는 사이트가 제공한 원본 파일 바이트 그대로 내려받았다(셸 requests).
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
IMGDIR = HERE / "official"
IMGDIR.mkdir(parents=True, exist_ok=True)
UUID = Path(os.environ.get("ADV_EXCLUSIONS", HERE / "existing_49_exclusions.json"))
KST = timezone(timedelta(hours=9))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

MERITZ_M = "https://cmdown.meritzfire.com/manager/cm/banner/"
HW = "https://www.hwgeneralins.com/upload/board/"
DB = "https://www.idbins.com/pcweb/bizxpress/main/ba/__media/"
SF = "https://www.samsungfire.com/v2/resources/images/main/homepage/banner/"
KB = "https://www.kyobo.com/dgt/web/pc/common/img/main/"

# (company, company_en, source_type, channel, page_url, image_url, alt/title, note)
OFFICIAL = [
    # ---------------- 메리츠화재 — 홈페이지 메인 배너 10 ----------------
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202606111352328080007U.png",
     "올케어 꽉 채운 수술비보험 — 수술이 길어질수록 보장은 더 크게! (준법감시인 심의필 제2026-광고-1411호, 2026.06.10~2027.06.09)",
     "메인 배너 슬라이드. 이미지 안에 심의필 번호 인쇄."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202603311807129430023U.png",
     "올케어 꽉 채운 치아보험 — 보존·보철 치료비 한도는 꽉 채우고 보험료는 덜어내 더 든든해진 치아보험(26년 4월 신상품)",
     "메인 배너 슬라이드."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202601301802334900005U.png",
     "올케어 꽉 채운 뇌심보험(세만기) 출시 — 100세만기 비갱신형 가입 OK! 보험 하나로 뇌/심장질환 든든 대비",
     "메인 배너 슬라이드."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202612010934253240001U.png",
     "주우재가 선택한 국내 1위 펫보험 — 보험금 청구, 이제 쉽게 가자! (18~23년 원수보험료 기준)",
     "메인 배너 슬라이드."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202602030935248050037U.png",
     "기업인 보험을 한 번에 점검하는 내 보험 진단 서비스 — 내 보험 점수 확인 / 보험 상담 문의 1688-7711",
     "메인 배너 슬라이드. 준법감시인 심의필 번호 인쇄."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202602030934472210035U.png",
     "무배당 메리츠 운전자 상해 종합보험 — 택시, 버스 이용 중 교통사고 치료비도 보장!(특약)",
     "메인 배너 슬라이드. 준법감시인 심의필 제2026-광고-182호."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202609101313538670001U.png",
     "여행은 자유롭게 보험은 딱 맞게! — 여행지 특성 따라 추천하는 최적의 맞춤플랜! 다이렉트 해외여행보험 가입하기",
     "메인 배너 슬라이드. 준법감시인 심의필 번호 인쇄."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202511171334147070005U.png",
     "25.7.22 개정 대부업법 시행 이후 대부계약 연이율 60% 초과 대출은 원금과 이자 모두 무효!",
     "메인 배너 슬라이드(공익·제도 안내)."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202608271440465020019U.png",
     "서류없이 청구 가능한 실손청구 시스템 실손24 — 실손보험 청구는 어디서든 간편하게!",
     "메인 배너 슬라이드. 준법감시인 심의필 제2026-광고-2104호."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202611181754530180009U.png",
     "보험금청구, 이제 팩스대신 실손24·메리츠화재 공식 앱으로 간편하게!",
     "메인 배너 슬라이드."),
    # ---------------- 메리츠화재 — 추천상품 카드 4 ----------------
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(추천상품 카드)", "홈페이지 추천상품 카드",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202505201329081490005U.png",
     "BEST 암 전문보험 메리츠 올케어 보장 꽉 채운 암보험 — 암 치료 단계별로 꼼꼼하게!",
     "메인 우측 추천상품 카드(280x326)."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(추천상품 카드)", "홈페이지 추천상품 카드",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202604021711425500027U.png",
     "자주하는 보존치료, 걱정되는 보철치료 — 치아보험으로 든든하게 보장!",
     "메인 우측 추천상품 카드(278x324)."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(추천상품 카드)", "홈페이지 추천상품 카드",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202310171629566790001U.jpg",
     "BEST 24시간 셀프 설계 다이렉트 자동차보험 — 복잡한 절차 없이 보험료 확인 가능!",
     "메인 우측 추천상품 카드(280x326)."),
    ("메리츠화재", "meritz", "보험사 공식 홈페이지(추천상품 카드)", "홈페이지 추천상품 카드",
     "https://www.meritzfire.com/main.do", MERITZ_M + "202005211821309840001U.gif",
     "Best 내 보험 하나로 준비 메리츠 올바른 종합보험 — 종합보험 하나로 든든하게 보장!",
     "메인 우측 추천상품 카드(280x326, 단일 프레임 GIF)."),
    # ---------------- 한화손해보험 — 메인 배너/롤링 4 ----------------
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.hwgeneralins.com/", HW + "PC_main_top_rolling_banner_silson24_2607.png",
     "실손보험 청구를 서류 없이 간편하게",
     "메인 상단 롤링 배너(1078x476)."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.hwgeneralins.com/", HW + "2612_pc_madong_banner.png",
     "12월 마케팅활용동의 이벤트 — 경품이 와르르",
     "메인 배너(3234x1428 대형)."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.hwgeneralins.com/", HW + "PC_01_%ED%95%9C%ED%99%94%EB%8B%A4%EC%9D%B4%EB%A0%89%ED%8A%B8.png",
     "한화손보 다이렉트 추천 상품 보러가기 — 자세히보기",
     "메인 배너(3234x1428 대형)."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.hwgeneralins.com/", HW + "main_rolling_banner08.png",
     "전가족완전보장 EASY보장분석 — 가입하신 보험을 한눈에 확인하고 과부족에 대해 점검해 드립니다",
     "메인 우측 롤링 배너(362x476)."),
    # ---------------- 한화손해보험 — 추천보험상품 카드 13 ----------------
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "2604_Card%201_woman_off.jpg",
     "여성이면 고민되는 암 유방암예후예측검사비(특정유전자검사, 1회한)(특약)",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "260428_Card%201_woman_on.jpg",
     "한화 시그니처 여성 건강보험 4.0(무)",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "260428_Card%203_sick_off.jpg",
     "유병자를 위한 종합보험 — 고혈압, 당뇨 있어도 가입OK! (단 인수기준에 따라 가입이 거절될 수 있음)",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "2604_Card%202_caregiver%20_on.jpg",
     "한화 3N5 더간편건강보험(세만기형)(무)",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "260428_Card%202_caregiver_off.jpg",
     "아플때 누가 돌봐줄까? 간병인사용입원비(요양병원, 연간 180일 한도)(특약)",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "2604_Card%203_siick_on.jpg",
     "한화 더 경증 간편건강보험(세만기형)(무)",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "2604_Card%204_comprehensive__off%20.jpg",
     "우리가족 종합보험 추천 — 뇌, 심장질환, 순환질환치료비 특약으로 보장",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "2604_Card%204_comprehensive__on.jpg",
     "한화 더 건강한 한아름종합보험(무)2604",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "Card%205_carinsu_off.png",
     "한화 다이렉트 자동차보험 — 내게 맞는 할인특약, 할인혜택 알아보세요",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "Card%205_carinsu_on.jpg",
     "전화가입 한화 다이렉트 자동차 보험 — 내게 꼭 필요한 보장을 전문 상담사를 통해 알아보세요",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "main_OFF%20banner_119_homefireinsu(OFF).png",
     "아파트 건축연도 30년까지 가능한 화재보험 — 급배수시설누출손해(특약)",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "main_ON%20banner_homefireinsu(ON).png",
     "한화 다이렉트 119주택화재보험(무) — 민사소송법률비용, 가족일상생활배상책임(특약 가입 시)",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    ("한화손해보험", "hanwha", "보험사 공식 홈페이지(상품 카드)", "홈페이지 추천보험상품 카드",
     "https://www.hwgeneralins.com/", HW + "main_OFF%20banner_holeinone(OFF).png",
     "한화 다이렉트 홀인원보험(무)2604",
     "추천보험상품 카드(280x340). 하단 심의필 인쇄."),
    # ---------------- DB손해보험 — 메인 히어로 4 ----------------
    ("DB손해보험", "db", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.idbins.com/", DB + "hero_ai_in.png",
     "AI 로보텔러(1551-2544) 서비스 확대 오픈 안내 — 한 통의 전화로 신속하고 간편하게 가입하세요!",
     "메인 히어로 슬라이드 이미지(문구 일부 이미지 인쇄·나머지 HTML). 심의필 문구 곡선 인쇄."),
    ("DB손해보험", "db", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.idbins.com/", DB + "hero_silson2507_in.png",
     "종이서류 발급 없이 간편하게 청구하는 실손24 — 실손24 통해 보험금 청구하세요!",
     "메인 히어로 슬라이드 이미지. 심의필 문구 곡선 인쇄."),
    ("DB손해보험", "db", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.idbins.com/", DB + "hero_driver2509_in.png",
     "나와 소중한 가족을 위한 참좋은운전자상해보험 — 운전할 일이 많아진다면 미리 준비하세요",
     "메인 히어로 슬라이드 이미지. 심의필 문구 곡선 인쇄."),
    ("DB손해보험", "db", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.idbins.com/", DB + "hero_youngman_in.png",
     "만 19~34세 운전자 대상 자동차보험 청년 혜택 안내 — 안전운전 점수와 마일리지 특약으로 보험료를 실속 있게 할인",
     "메인 히어로 슬라이드 이미지. 심의필 문구 곡선 인쇄."),
    # ---------------- 삼성화재 — 메인 비주얼 배너 9 ----------------
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_8.png",
     "삼성화재 이벤트 프로모션 배너(main_vis_banner_8.png) — 이미지 인쇄 문구 포함",
     "공식 서버 /main/homepage/banner/ 폴더의 main_vis_banner_8.png(1143x1020). 문구·일러스트가 이미지에 인쇄된 프로모션 배너."),
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_9.png",
     "2X번쩍 점담자에게 경품이! GS칼텍스 30,000원 주유권 이벤트",
     "main_vis_banner_9.png(350x340)."),
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_12.png",
     "현대오일뱅크 주유권 30,000원 이벤트",
     "main_vis_banner_12.png(352x340)."),
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_21.png",
     "자동차 주유권 20,000원 이벤트",
     "main_vis_banner_21.png(388x337)."),
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_22.png",
     "삼성화재 킥콩 챌린지",
     "main_vis_banner_22.png(341x340)."),
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_24.png",
     "삼성화재 킥콩 챌린지 (세로형 변형)",
     "main_vis_banner_24.png(541x340)."),
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_31.png",
     "주유 2만원권 프로모션 배너",
     "main_vis_banner_31.png(1020x1020)."),
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_49.png",
     "삼성화재 N점크루",
     "main_vis_banner_49.png(226827→1020x1020)."),
    ("삼성화재", "samsungfire", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 비주얼 배너",
     "https://www.samsungfire.com/", SF + "main_vis_banner_55.png",
     "My 삼성화재",
     "main_vis_banner_55.png(1020x1020)."),
    # ---------------- 교보생명 — 메인 배너(브라우저 캡처) 1 ----------------
    ("교보생명", "kyobo", "보험사 공식 홈페이지(메인 배너)", "홈페이지 메인 배너",
     "https://www.kyobo.com/", KB + "main_visual_fp.png",
     "변화가 필요한 이 순간, 교보생명 FP로 도전해보세요 — 자세히 알아보기",
     "해외 IP 차단(403)으로 국내 IP 브라우저에서 이미지 주소를 1:1(DPR=1) 표시 후 이미지 영역만 캡처(1120x476). 원본 바이트 아님."),
]

# 공식 블로그(네이버) — (company, company_en, blog_id, log_no, max_images, post_title, note)
OFFICIAL_BLOGS = [
    ("현대해상", "hyundai", "goodngoodblog", "224507515325", 1,
     "감기에 걸린 아이가 귀를 아파한다면? 소아 중이염 증상과 예방법",
     "현대해상 네이버 공식 블로그(현대해상 블로그)."),
    ("교보생명", "kyobo", "kyoboblog", "223820880245", 1,
     "(당첨자 발표) 교보통합암보험 (무배당) 출시 기념 퀴즈 EVENT",
     "교보생명 네이버 공식 블로그."),
    ("DB손해보험", "db", "dbins_promy", "224507551969", 1,
     "[EVENT] 2026 연말 프로미 우체통 캠페인, 따뜻한 연말 인사 전하고 즉석 당첨!",
     "DB손해보험 네이버 공식 블로그."),
    ("메리츠화재", "meritz", "meritz_direct", "224297109791", 2,
     "갑자기 시작되는 치과치료 치아보험 미리 대비!",
     "메리츠화재 네이버 공식 블로그(메리츠화재 공식 블로그 - 걱정 해결 연구소)."),
]

PHONE = re.compile(r"(?<![\d-])(?:0\d{1,2}[-.]\d{3,4}[-.]\d{4}|01\d{8,9})(?!\d)")


def mask(text: str) -> str:
    return PHONE.sub("[전화번호]", text)


def get(url: str, referer: str | None = None, timeout: int = 30) -> bytes:
    headers = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def main() -> int:
    excl = json.loads(UUID.read_text(encoding="utf-8"))
    excl_urls, excl_sha = set(excl["urls"]), set(excl["sha256"])
    out_path = HERE / "official_sources.json"
    records: list[dict] = []
    seen_sha = set(excl_sha)
    seq_by_slug: dict[str, int] = {}

    def add(company, company_en, source_type, channel, page_url, image_url, alt, note,
            data, img, capture_method, channel_name=None, title=None, extra=None):
        sha = hashlib.sha256(data).hexdigest()
        if sha in seen_sha:
            print("  DUP sha skip", company, image_url, flush=True)
            return None
        if image_url and image_url in excl_urls:
            print("  DUP url skip", company, image_url, flush=True)
            return None
        fmt = (img.format or "PNG").upper()
        ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif"}.get(fmt, "png")
        seq_by_slug[company_en] = seq_by_slug.get(company_en, 0) + 1
        rec_id = f"{company_en}_{seq_by_slug[company_en]:02d}"
        fname = f"{rec_id}.{ext}"
        (IMGDIR / fname).write_bytes(data)
        seen_sha.add(sha)
        rec = {
            "id": rec_id,
            "group": "official",
            "source_type": source_type,
            "company": company,
            "company_en": company_en,
            "channel": channel,
            "channel_name": channel_name or company,
            "page_url": page_url,
            "image_url": image_url,
            "file": f"experiments/corpus_expand_20261219/official/{fname}",
            "width": img.width,
            "height": img.height,
            "format": fmt,
            "file_size_bytes": len(data),
            "collected_at": datetime.now(KST).isoformat(timespec="seconds"),
            "sha256": sha,
            "capture_method": capture_method,
            "alt": mask(alt)[:300],
            "note": note,
        }
        if title is not None:
            rec["title"] = mask(title)[:200]
        if extra:
            rec.update(extra)
        records.append(rec)
        (HERE / "official_sources.json").write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  saved {rec_id} {img.width}x{img.height} {fmt} {len(data)} {company}", flush=True)
        return rec

    # 1) 공식 홈페이지 목록 (교보 1건만 로컬 캡처 크롭 사용)
    for (company, slug, stype, channel, page_url, image_url, alt, note) in OFFICIAL:
        try:
            if company_en_eq(company, "교보생명") and image_url.endswith("main_visual_fp.png"):
                # 브라우저 캡처 크롭본(국내 IP 1:1 캡처) — 오프라인 재현용 로컬 경로
                local = Path(os.environ.get("ADV_KYOBO_CAPTURE",
                                            "/workspace/work/probe/kyobo_fp_crop.png"))
                data = local.read_bytes()
                img = Image.open(io.BytesIO(data)); img.load()
                add(company, slug, stype, channel, page_url, image_url, alt, note, data, img,
                    "browser screenshot (KR exit, DPR=1, 1:1) cropped to image rect 1120x476")
            else:
                data = get(image_url, referer=page_url)
                img = Image.open(io.BytesIO(data)); img.load()
                add(company, slug, stype, channel, page_url, image_url, alt, note, data, img,
                    "curl-equivalent direct download (original file)")
            time.sleep(0.15)
        except Exception as e:  # noqa: BLE001
            print("  FAIL", company, image_url, type(e).__name__, str(e)[:120], flush=True)

    # 2) 공식 블로그 글의 카드뉴스 이미지
    for (company, slug, blog_id, log_no, max_img, post_title, note) in OFFICIAL_BLOGS:
        try:
            page_url = f"https://blog.naver.com/{blog_id}/{log_no}"
            page = get(f"https://m.blog.naver.com/{blog_id}/{log_no}").decode("utf-8", "ignore")
            i = page.find('<div class="se-main-container">')
            body = page[i:] if i >= 0 else page
            j = body.find("<!-- _BLOG_CONTENTS_TAIL -->")
            if j > 0:
                body = body[:j]
            urls: list[str] = []
            for src in re.findall(r'<img[^>]+src="([^"]+)"', body):
                if "phinf.pstatic.net" not in src:
                    continue
                base = re.sub(r"\?type=.*$", "", html.unescape(src))
                if base not in urls:
                    urls.append(base)
            got = 0
            for base in urls:
                if got >= max_img:
                    break
                for q in ("?type=w966", "?type=w1600", "?type=w800"):
                    try:
                        data = get(base + q)
                        img = Image.open(io.BytesIO(data)); img.load()
                    except Exception:  # noqa: BLE001
                        continue
                    if img.width < 300 or img.height < 200:
                        break
                    r = add(company, slug, "보험사 공식 블로그(네이버 공식 채널)", "네이버 공식 블로그",
                            page_url, base + q, post_title, note, data, img,
                            "curl-equivalent direct download (original file, blog.naver CDN)",
                            channel_name=blog_id, title=post_title,
                            extra={"blog_id": blog_id})
                    if r:
                        got += 1
                    break
                time.sleep(0.2)
            print(f"  blog {blog_id}/{log_no} -> {got} saved", flush=True)
        except Exception as e:  # noqa: BLE001
            print("  BLOG FAIL", blog_id, log_no, type(e).__name__, str(e)[:120], flush=True)

    print("OFFICIAL TOTAL", len(records), flush=True)
    return 0


def company_en_eq(company: str, name: str) -> bool:
    return company == name


if __name__ == "__main__":
    sys.exit(main())
