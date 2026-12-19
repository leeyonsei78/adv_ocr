# corpus_expand_20261219 — 보험 광고 이미지 100건 추가 수집 (2026-12-19)

`adv_ocr` 연구(보험 광고 준법검수: 규칙 기반 OCR `adreview` vs LLM 판정)의 표본 확장을 위해
**주요 생·손보사 공식 광고 배너**(군 A, `official/`)와 **SNS·블로그 공개 보험 광고**(군 B, `sns_ga/`)를
합쳐 **100건**을 새로 수집한 패키지다. 기존 49건(생보 12 + 라이나·손보 19 + 인터넷 의심 18)과
URL·SHA-256이 겹치는 항목은 0건이다.

## 0) 저작권·보관 원칙 (기존 패키지와 동일)

- 수집 이미지는 각 권리자(보험사·블로그 작성자 등)가 공개한 광고물로 저작권이 있다.
  **연구 목적 로컬 보관 전용**이며 외부 재배포·업로드·공개 저장소 커밋을 하지 않는다.
- 따라서 이 폴더에는 이미지 원본(`official/`, `sns_ga/`)을 커밋하지 **않는다**.
  저장소 루트 `.gitignore`에 두 폴더를 추가해 원천 차단했고, 깃허브에는 메타데이터
  (`metadata.jsonl`, `*_sources.json`)·`manifest.sha256`·수집/검증 스크립트만 올린다.
- 이미지 원본 보관 위치: `experiments/corpus_expand_20261219/official/`, `.../sns_ga/` (연구 PC 로컬).
- `metadata.jsonl`의 `title`·`page_text_snippet`·`alt`에서 전화번호 형태는 `[전화번호]`로 마스킹했다.
- 공개 페이지만 열람했다(로그인·개인정보 입력·결제 없음).

## 1) 수집 결과 요약

| 구분 | 폴더 | 건수 | 대상 |
|---|---|---|---|
| 군 A — 공식 배너/카드 | `official/` | **50** | 6개 보험사(홈페이지 배너·상품 카드 45 + 공식 네이버 블로그 5) |
| 군 B — SNS·블로그 | `sns_ga/` | **50** | 네이버 블로그 25개 글(25개 채널) × 2장, 5개 키워드 각 10건 |
| **합계** | | **100** | |

### 군 A — 보험사·채널 분포 (50건)

| 보험사 | 건수 | 채널 | 수집 방식 |
|---|---:|---|---|
| 한화손해보험 | 17 | 홈페이지 메인 배너 4 + 추천보험상품 카드 13 | 원본 파일 다운로드 |
| 메리츠화재 | 16 | 홈페이지 메인 배너 10 + 추천상품 카드 4 + 공식 블로그 2 | 원본 파일 다운로드 |
| 삼성화재 | 9 | 홈페이지 메인 비주얼 배너(`main_vis_banner_*.png`) | 원본 파일 다운로드 |
| DB손해보험 | 5 | 홈페이지 메인 히어로 4 + 공식 블로그 1 | 원본 파일 다운로드 |
| 교보생명 | 2 | 홈페이지 메인 배너 1(브라우저 캡처) + 공식 블로그 1 | 캡처 1 / 원본 1 |
| 현대해상 | 1 | 공식 블로그(현대해상 블로그, `goodngoodblog`) | 원본 파일 다운로드 |

- 공식 홈페이지에서 받은 45건 중 44건은 사이트가 제공한 원본 파일 바이트 그대로다.
- **교보생명 `kyobo_01` 1건**은 `www.kyobo.com`이 해외 IP를 차단(HTTP 403)해,
  국내 IP 브라우저(exit KR)에서 이미지 주소(`main_visual_fp.png`)를 1:1(DPR=1)로 표시한 화면을 캡처해
  이미지 영역(1120x476)만 잘라 저장했다(원본과 픽셀 크기는 같으나 재인코딩 — `capture_method` 참고).
- 삼성화재는 공식 홈페이지가 브라우저에서 응답하지 않아(아래 5항) 공식 서버의 메인 비주얼 배너 폴더
  `/v2/resources/images/main/homepage/banner/main_vis_banner_{n}.png`에서 문구가 인쇄된 배너 9건을 골랐다.
- 공식 블로그 5건: 현대해상 블로그(`goodngoodblog`), 교보생명 공식 블로그(`kyoboblog`),
  DB손해보험 공식 블로그(`dbins_promy`), 메리츠화재 공식 블로그(`meritz_direct`)의 공개 글 카드뉴스.

### 군 B — 키워드·채널 분포 (50건)

| 키워드 | 건수 | 글 수 |
|---|---:|---:|
| 암보험 | 10 | 5 |
| 실손보험 | 10 | 5 |
| 치아보험 | 10 | 5 |
| 운전자보험 | 10 | 5 |
| 종신보험 | 10 | 5 |

- 네이버 블로그 검색(`search.naver.com`, `ssc=tab.blog.all`)으로 키워드별 후보 글을 찾아,
  글마다 1개 채널만 쓰고 2장씩 담았다(채널 25개).
- 본문 이미지 중 `phinf.pstatic.net` 원본에 가까운 크기(`?type=w1600` → w966 → w800)로 받았고,
  가로 300px·세로 200px 미만이나 디코딩 실패는 제외했다.
- 블로그 글은 대체로 보험 리모델링·설계사·GA 계열의 상담 유입형 광고 카드뉴스로,
  심의필 표기가 섞여 있는 현실 표본이다(기존 `adv_ocr_illegal_pilot` 18건과 같은 채널 유형).

## 2) 중복 제거·검증 결과

- 기존 49건의 이미지 SHA-256 72개(`existing_49_exclusions.json`)와 대조 — **일치 0건**.
- 신규 100건 내부 — SHA-256 중복 0건, `image_url` 중복 0건, `page_url`은 의도된 묶음(블로그 1글 2장 등)만 공유.
- 전 파일 정상 디코딩(PIL), 최소 변 200px 이상(실제 최소 `sns_046` 915x217, 공식 최소 278px).
- 포맷: PNG 86 / JPEG 13 / GIF 1(단일 프레임). 전체 용량 약 28.2MB.
- 가로형 65 / 정사각형 35 / 세로형 26.
- `build_manifest.py` 재실행 시 파일 존재·SHA-256·해상도·최소 크기·중복을 전수 재검증한다(현재 오류 0).

## 3) 파일 구성

| 파일 | 내용 |
|---|---|
| `metadata.jsonl` | 이미지 1장당 1줄(100줄). 아래 필드 참고 |
| `manifest.sha256` | `sha256sum -c` 형식 체크섬(이미지 100개 + 메타·스크립트). 이미지 원본은 로컬에 있을 때만 검증됨 |
| `official_sources.json` / `sns_ga_sources.json` | 수집 스크립트가 기록한 원본 레코드(metadata.jsonl과 같은 내용) |
| `collect_official.py` | 군 A 수집 스크립트(목록·원본 다운로드·교보 캡처 크롭본 반영) |
| `collect_sns_ga.py` | 군 B 수집 스크립트(네이버 블로그 검색 → 글 본문 이미지) |
| `build_manifest.py` | metadata.jsonl·manifest.sha256 생성 및 전수 검증 |
| `verify_rule_v2_offline.py` | 규칙 v2 오프라인 실행 확인(로컬 OCR + `adreview` 규칙, API 키 없음) |
| `rule_v2_offline_check.json` | 위 확인 결과(새 표본 5장의 판정 건수·규칙 ID만 기록, 문구 비저장) |
| `existing_49_exclusions.json` | 기존 49건 SHA-256 72개 + 공개 URL(생보 12 + 손보 19) |
| `official/`, `sns_ga/` | 이미지 원본(로컬 전용, **커밋 안 함**) |

### `metadata.jsonl` 필드

- `id` — 예: `meritz_01`, `hanwha_01`, `db_01`, `samsungfire_01`, `kyobo_01`, `hyundai_01`, `sns_001`
- `group` — `official` | `sns_ga`
- `source_type` — 예: `보험사 공식 홈페이지(메인 배너)` / `보험사 공식 홈페이지(상품 카드)` / `보험사 공식 블로그(네이버 공식 채널)` / `네이버 블로그`
- `company` / `company_en` — 보험사명(군 B는 `null`)
- `channel` / `channel_name` — 채널 구분(홈페이지 메인 배너, 네이버 공식 블로그 등) / 채널명(보험사명 또는 네이버 블로그 ID)
- `page_url` / `image_url` — 출처 페이지·이미지 URL
- `file` — 저장소 기준 상대 경로(`experiments/corpus_expand_20261219/...`)
- `width` / `height` / `resolution` / `format` / `file_size_bytes`
- `collected_at` — 수집 시각(Asia/Seoul, ISO 8601)
- `sha256` — 저장 파일 바이트 기준 SHA-256
- `capture_method` — `curl-equivalent direct download (original file)` 등
- `alt` / `title` / `note` / `keyword`(군 B) — 부가 설명

## 4) 규칙 v2 파이프라인 로컬 실행 확인

- `adreview/` 코드에 API 키·외부 LLM 호출이 없다(`adreview/` grep 결과 0건). 규칙 검사는
  `config/rules.yaml`(v2, sha256 앞 12자리 `b126a60ce67a`)와 `config/product_master.yaml`만으로 동작한다.
- 단위 테스트: `python3 -m pytest -q tests` → **60 passed**(`models/` 포함 시).
  (부분 clone에서 `models/`가 없으면 `test_default_ocr_opts_use_bundled_models` 1건이 실패 — 코드 문제 아님.)
- `python3 -m adreview check <image>`의 기본 OCR 엔진은 PaddleOCR인데, 이 서버에는
  `libgomp.so.1`이 없어 paddle import가 실패하고 tesseract 바이너리도 없다. 그래서 이번 확인은
  기존 `adv_ocr_illegal_pilot`과 같은 방식으로 **로컬 rapidocr_onnxruntime + 로컬 한국어 모델
  (`~/.cache/adv_ocr_ko/korean_PP-OCRv5_mobile_rec.onnx`)** 로 텍스트 블록을 만든 뒤
  `adreview.checks.check_file`(규칙 v2)을 돌렸다 — **API 키 없이 로컬에서 실행됨**:
  새 표본 5장(`meritz_01`, `hanwha_05`, `db_01`, `sns_001`, `sns_021`) 모두 정상 판정 산출
  (`rule_v2_offline_check.json`, 예: `meritz_01`은 STAMP-001 `ok` 1건 포함 review 7·info 1).
- PC의 Docker 이미지(`Dockerfile`, `paddleocr==3.7.0`, `libgomp1` 포함)에서는 `python -m adreview check`가
  그대로 동작하는 구조다.

## 5) 수집에서 막힌 사이트·한계 (다음 수집 때 참고)

- **삼성생명** `www.samsunglife.com`: Vue SPA. 셸은 3.6KB 껍데기만, 브라우저(국내 IP)도 문서 로딩이 끝나지 않아
  (readyState `loading`, 이미지 0) 이번에는 담지 못함. 기존 수집 2건(2026-11·12 메인 배너)만 존재.
- **한화생명** `www.hanwhalife.com`: 셸 타임아웃, 브라우저 `ERR_EMPTY_RESPONSE` — 접근 실패.
- **현대해상** `www.hi.co.kr`: `serviceAction.do`로 리다이렉트 후 응답 없음(브라우저·셸 모두). 대신 공식 블로그 1건만 담음.
- **KB손해보험** `www.kbinsure.co.kr`: 브라우저에서 로드되나 메인 배너 캐러셀이 활성 슬라이드 1장만 노출해
  새 배너(자동차보험·휴면보험금 등)를 캡처하지 못함. 기존 2건(kb_01·kb_02)만 존재.
- **롯데손해보험** `www.lotteins.co.kr`: `index2.jsp` JS/프레임 구조로 이미지 목록 추출 실패.
- **삼성화재**: 브라우저가 페이지에서 멈춤(무응답). 대신 공식 서버 배너 파일(열거)로 9건 확보.
- **교보생명**: 이미지가 해외 IP 403 — 브라우저 캡처 1건만 확보. 나머지 메인 이미지는 문구가 HTML에만 있는
  일러스트 레이어(기존 파일럿과 동일 구조)라 제외.
- **신한라이프**: 메인 히어로가 문구 없는 모델 사진(HTML 텍스트 오버레이)이라 이번 기준(문구가 이미지에 담긴 것)에서 제외.
- **Meta 광고 라이브러리**: 셸에서 HTTP 403(로그인 벽). 군 B는 네이버 블로그 검색으로 대체.
- 정리: 페이지 로딩 대기(30초)를 실제로 끝까지 기다리지 못한 사이트(삼성생명·삼성화재·현대해상)는
  PC의 국내 브라우저에서 다시 시도하면 더 확보될 수 있다.

## 6) 재현 방법

```bash
cd experiments/corpus_expand_20261219

# 1) 검증(저장소만 받은 경우: 메타데이터 줄만 검증)
grep -v -E '  (official|sns_ga)/' manifest.sha256 | sha256sum -c -

# 2) 이미지 원본이 같은 폴더에 있으면 전체 검증
sha256sum -c manifest.sha256

# 3) 메타데이터 재생성(이미지 재계산·중복·크기 검증 후 metadata.jsonl / manifest.sha256 덮어씀)
python3 build_manifest.py

# 4) 규칙 v2 오프라인 확인(로컬 OCR 모델 필요)
python3 verify_rule_v2_offline.py

# 5) 새로 수집할 때(네트워크 필요)
ADV_EXCLUSIONS=existing_49_exclusions.json ADV_KYOBO_CAPTURE=/path/to/kyobo_capture.png \
  python3 collect_official.py
ADV_EXCLUSIONS=existing_49_exclusions.json python3 collect_sns_ga.py
```

- `collected_at`은 스크립트를 실제로 실행한 시각이다(이 패키지는 2026-12-19 Asia/Seoul 수집분).
