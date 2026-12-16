# 파일럿 실험 패키지 — 보험사 공개 이미지 광고 12건 (2026-12-16)

`adv_ocr` 연구(보험 광고 준법검수: 규칙 기반 OCR `adreview` vs LLM 판정)의 1차 파일럿
수집 기록과 재현용 실험 패키지다. 수집 자체는 `/workspace/adv_ocr_pilot/`(저장소 밖,
비공개 보관)에서 이뤄졌고, 이 폴더에는 **원본 이미지 없이** 재현에 필요한 메타데이터·
스크립트·결과 요약만 둔다.

## 0) 저작권·보관 원칙 (중요)

- 수집한 이미지는 각 보험사가 공개한 광고물로 저작권이 있다. **연구 목적 보관 전용**이며
  외부 재배포·업로드·공개 저장소 커밋은 하지 않는다.
- 따라서 이 저장소에는 이미지 원본(`*.png`, `*.jpg`)을 커밋하지 **않는다**.
  `.gitignore`의 `experiments/pilot_20261216/images/` 항목이 원천 차단한다.
  (깃허브에 올라가는 것은 `manifest.json`의 출처 URL·해상도·SHA-256뿐이다.)
- 원문 인용이 필요하면 `manifest.json`의 `image_url`·`page_url`을 출처로 남긴다.
- 이미지 원본 보관 위치: `adv_ocr_pilot/images/`(연구 PC 비공개 보관).

## 1) 수집 범위

- **성공: 6개 보험사 12건** — 신한라이프 3, 흥국생명 3, 삼성생명 2, KB라이프생명 2,
  라이나생명 1, 교보생명 1.
- **실패·차단: 4개 사이트** —
  미래에셋생명(`error.html` 지역 제한 리다이렉트), 동양생명(myangel.co.kr 접속 타임아웃),
  DB생명(협회 회원사 목록상 주소가 동양생명과 같은 myangel.co.kr로 표기 — 주소 확인 필요),
  iM라이프(imlife.co.kr 카페24 기본 페이지·인증서 만료, imlifeins.co.kr 접속 실패).
- 공개 페이지(로그인·개인정보·결제 영역 없음)만 열람했다.

## 2) 파일 성격 구분 (읽을 때 주의)

- **원본 바이트 6건**: `lina_01`, `samsung_01~02`, `shinhan_01~03` — 사이트가 제공한
  파일을 그대로 내려받음(`capture_method` = direct download).
- **브라우저 캡처(DPR=1) 6건**: `kyobo_01`, `kblife_01~02`, `heungkuk_01~03` —
  교보(403 해외 접속 제한)·KB라이프·흥국(해외 IP 차단)은 셸에서 원본을 받을 수 없어
  국내 IP 브라우저에서 **원본 이미지 주소를 그대로 열어 1:1(devicePixelRatio=1)로 표시한
  화면을 캡처**했다. 픽셀 크기는 원본과 같지만 파일 바이트는 재인코딩되어 다르고,
  SHA-256은 저장 파일 기준이다.
- **흥국 세로형 2건 우측 크롭**: `heungkuk_02`(324→306px, 18px)·`heungkuk_03`(324→312px,
  12px)은 캡처 시 브라우저 이미지 뷰어 이동 화살표가 우측 끝에 겹쳐 잘라냈다.
  광고 문구는 잘리지 않은 것을 육안 확인했다.

## 3) 수집에서 확인된, 실험 설계에 영향이 있는 사실

1. **HTML 텍스트 + 투명 일러스트 PNG 구조**(삼성생명·KB라이프·라이나생명 2026년 리뉴얼
   사이트): 배너 이미지만 OCR에 넣으면 광고 문구가 거의 나오지 않는다. → 이미지 단독
   OCR(조건 A)과 "화면 렌더링 캡처" OCR(조건 B 확장)을 다른 조건으로 나눠야 한다.
2. **문구가 전부 이미지에 인쇄된 유형**: 신한라이프 치아보험 배너, 흥국생명 배너,
   라이나 이벤트 썸네일. 규칙 기반 vs LLM 비교의 핵심 표본.
3. **`alt` 텍스트와 이미지 인쇄 내용 불일치 2건(흥국생명)** — 이번 패키지에서 새로 만든
   `META-001`(check_alt_mismatch) 검증기의 근거 표본.
   - `heungkuk_01`: alt 심의 기간 `2025.3.10~2026.3.18` ↔ 이미지 `2025.3.19~2026.3.18`
   - `heungkuk_02`: alt 이벤트 기간 `2025.05.29~2026.12.31` ↔ 이미지 `2024.01.11~2026.12.31`
4. **같은 광고의 가로/세로판 심의번호가 한 글자 다른 사례**(신한라이프): 가로판
   `202608-119-10` vs 세로판 `202608-119-9`. OCR이 마지막 자리를 놓치면 심의번호
   대조 판정 자체가 틀어지는 시험 표본.
5. **심의기간 만료 의심 표본**: `heungkuk_01`의 `~2026.3.18`(수집일 2026-12-16 기준
   종료일 경과). 단, **연장/갱신 여부가 미확인**이므로 "위반 확정"이 아니라
   "심의기간 만료 의심(확인 필요)"으로만 기록한다.

## 4) 파일 구성

| 파일 | 내용 |
|---|---|
| `README.md` | 이 문서 (수집 범위·파일 성격·발견 사항·재현 방법) |
| `manifest.json` | 12건 메타데이터 (출처 URL, 해상도, SHA-256, `capture_method`, `alt`, `page_text_snippet`, `collected_at` 등) |
| `SHA256SUMS.txt` | 이미지 12개 + `manifest.json`의 SHA-256 체크섬과 검증 명령 |
| `build_manifest.py` | 이미지 폴더에서 `manifest.json`을 재생성하는 스크립트 (경로 인자 유연화) |
| `ground_truth_labels.json` | 12건 검증 기준 라벨 (텍스트 인쇄 유형, 심의문구·번호·유효기간, alt 불일치, 만료 의심) |
| `run_pilot.py` | 12장을 `adreview` OCR + 규칙 검사로 실제 실행하는 스크립트 (조건 A/B 분리) |
| `pilot_results.json` | 실행 산출물 (조건 A/B 항목별 판정 원본) |
| `pilot_summary.md` | 정량 집계 요약 (**규칙 v1 실행분** — `pilot_results_v1.json` 과 짝) |
| `run_metadata.json` | 실행 시각(KST), git HEAD, Python 버전, OCR 패키지/바이너리 버전, 입력 SHA-256 매칭, 산출물 SHA-256 (**규칙 v2 실행분**) |
| `pilot_results_v1.json` · `run_metadata_v1.json` | 규칙 v1(`4137ac9d3fb1`) 실행 산출물 — v2 작업 전 상태 그대로 보관 |
| `v1_vs_v2_comparison.md` | 같은 입력에 규칙 v1/v2 를 적용한 정량 비교(판정 변화·신설 룰·재현성 주의점) |

## 5) 재현 방법

```bash
# 0) 준비: 이미지 원본은 비공개 보관 폴더(adv_ocr_pilot/images/)에 있어야 한다.
#    manifest.json의 sha256 으로 원본 대조를 먼저 한다.

# 1) 메타데이터 재생성 (이미지 폴더 경로를 인자로)
python3 experiments/pilot_20261216/build_manifest.py /path/to/adv_ocr_pilot/images

# 2) 체크섬 검증
cd experiments/pilot_20261216
sha256sum -c SHA256SUMS.txt          # manifest.json 자체 검증
python3 run_pilot.py                 # run_pilot.py가 내부에서 이미지 SHA-256도 전수 대조한다

# 3) 파일럿 실행 (조건 A: 이미지 단독 / 조건 B: 이미지+메타데이터 결합)
#    엔진: 환경에 설치된 OCR 엔진을 자동 감지한다 (paddle > rapidocr_onnxruntime > tesseract).
python3 experiments/pilot_20261216/run_pilot.py --images /path/to/adv_ocr_pilot/images --out experiments/pilot_20261216

# 4) 테스트
python3 -m pytest -q tests
```

- 실행 결과(`pilot_results.json` 등)는 커밋되어 있으므로, 이미지 원본 없이도
  "어떤 입력(해시)에 어떤 판정이 나왔는지"는 그대로 검증할 수 있다.
  이미지를 다시 모아 같은 SHA-256이면 판정 재현이 가능하다.
- 조건 A/B의 정의와 결과는 `pilot_summary.md`를 본다.
