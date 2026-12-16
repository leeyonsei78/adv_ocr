# 실험 패키지 — 비생명(손해보험) 공개 이미지 광고 19건 (2026-12-16)

`adv_ocr` 연구(보험 광고 준법검수: 규칙 기반 OCR `adreview` vs LLM 판정)의 **2차 파일럿** 기록과
재현용 패키지다. 라이나생명·라이나손해보험을 집중 수집하고 주요 손해보험사 공개 배너를 함께 담았다.
수집 자체는 `/workspace/adv_ocr_pilot_nonlife/`(저장소 밖, 비공개 보관)에서 이뤄졌고, 이 폴더에는
**원본 이미지 없이** 재현에 필요한 메타데이터·스크립트·실측 결과만 둔다.

- 1차 파일럿(생명보험 12건): `experiments/pilot_20261216/` — 같은 엔진·같은 규칙 판으로 비교 가능
- 수집 근거·사이트별 실패 기록·표본 성격: `adv_ocr_pilot_nonlife/README.md`(저장소 밖 비공개)

## 0) 저작권·보관 원칙 (중요)

- 수집한 이미지는 각 보험사가 공개한 광고물로 저작권이 있다. **연구 목적 보관 전용**이며
  외부 재배포·업로드·공개 저장소 커밋은 하지 않는다.
- 따라서 이 저장소에는 이미지 원본을 커밋하지 **않는다**. `.gitignore`의 `experiments/*/images/`,
  `experiments/**/images/` 항목이 원천 차단한다. 깃허브에 올라가는 것은 `manifest.json`의
  출처 URL·해상도·SHA-256뿐이다.
- 이미지 원본 보관 위치: `adv_ocr_pilot_nonlife/images/`(연구 PC 비공개 보관).
  재현 시 이 폴더를 `--images` 로 넘긴다.

## 1) 수집 범위 (19건 / 5개 보험사)

| 보험사 | 수집 | 저장 id | 수집 방식 |
|---|---|---|---|
| 라이나생명 | 10 | `lina_nl_01`~`lina_nl_10` | 원본 파일 직접 다운로드 |
| 라이나손해보험 | 3 | `lina_pc_01`~`lina_pc_03` | 원본 파일 직접 다운로드 |
| DB손해보험 | 3 | `db_01`~`db_03` | 원본 파일 직접 다운로드 |
| KB손해보험 | 2 | `kb_01`~`kb_02` | **렌더링 캡처**(해외 IP 차단 → 국내 IP 브라우저) |
| 삼성화재 | 1 | `sf_01` | 원본 파일 직접 다운로드 |
| **합계** | **19** | | 원본 17 / 캡처 2 |

- 이미지 안에 심의필 번호가 인쇄된 파일 **3건**: `lina_nl_06`(`2026-M01674`), `db_02`(`2026-17587`), `db_03`(`2026-16019`)
- 심의필이 이미지에 없고 **HTML에만** 있는 것 **3건**: `lina_pc_01`(`Digital-2026-051`), `kb_01`(`2026-2280`), `kb_02`(`2026-0684`)
- 나머지 13건은 광고 이미지 자체에 심의필 표기가 없다(이벤트·공익·서비스 광고이거나 유의사항이 별도 이미지/HTML).

## 2) 이번 실측이 노린 것

1. **`lina_nl_06`(2250x7257 세로 초장형)** — 심의필이 이미지 맨 아래에만 있다.
   통짜 OCR vs **세로 타일 분할**에서 판정이 갈리는지.
2. **`db_02`·`db_03`(690x690)** — 심의필이 **원호(곡선)** 를 따라 인쇄되고 일부가 그림 위를 지난다.
   하단 띠를 좁은 조각으로 잘라 확대하면 읽히는지.
3. **`lina_pc_01`·`kb_01`·`kb_02`** — 심의필이 **HTML에만** 있는 구조에서
   조건 A(이미지 단독) vs 조건 B(페이지 텍스트 결합) 차이.
4. **한 페이지 심의필 2개 공존** — `lina_nl_06` 이미지 `2026-M01674` vs 페이지 푸터(HTML) `2026-M00408`.
   규칙(`STAMP-001`)이 어느 것을 보고 무엇을 놓치는지.

결과 요약은 **`pilot_summary.md`**, 항목별 판정 원본은 **`pilot_results.json`** 에 있다.

## 3) 파일 구성

| 파일 | 내용 |
|---|---|
| `README.md` | 이 문서 (범위·설계·재현 방법) |
| `manifest.json` | 19건 메타데이터 (출처 URL·해상도·SHA-256·`capture_method`·`alt`·`page_text_snippet`·`collected_at`) |
| `SHA256SUMS.txt` | 이미지 19개 + `manifest.json` 체크섬 |
| `build_manifest.py` | 이미지 폴더에서 `manifest.json`·`SHA256SUMS.txt` 재생성 (경로 인자) |
| `ground_truth_labels.json` | 19건 기준(정답) 라벨 — 텍스트 위치, 이미지 인쇄/HTML 심의필, 기대 문구 |
| `run_nonlife.py` | 실측 스크립트 — 전처리 변형(whole/tiles/arc) × 판정 조건(A/A_full/B) |
| `pilot_results.json` | 실행 산출물 (항목별 OCR 텍스트·번호 검출·규칙 판정, 조건별 집계, 핵심 지표) — **규칙 v2 실행분** |
| `pilot_summary.md` | 정량 집계 요약 (**규칙 v1 실행분** — `pilot_results_v1.json` 과 짝) |
| `run_metadata.json` | 실행 시각(KST), 소요, git HEAD, Python/플랫폼, 엔진·모델, 규칙 판(sha12), 입력 SHA-256 대조, 산출물 SHA-256 (**규칙 v2 실행분**) |
| `pilot_results_v1.json` · `run_metadata_v1.json` | 규칙 v1(`4137ac9d3fb1`) 실행 산출물 — v2 작업 전 상태 그대로 보관 |
| `v1_vs_v2_comparison.md` | 같은 입력에 규칙 v1/v2 를 적용한 정량 비교(공통 푸터 `거짓 ok` 분리·번호 검출 개선) |

## 4) 전처리 변형과 판정 조건

| 변형 | 정의 | 적용 범위 |
|---|---|---|
| `whole` | 이미지 전체를 한 번에 인식 (1차 파일럿과 같은 방식) | 19건 전부 |
| `tiles` | 세로 타일 높이 1200px·겹침 100px, 원본 배율 | 높이 1440px 초과 **7건** |
| `arc` | 하단 30%(최대 250px) 띠를 폭 120px·간격 80px·높이 165px 조각으로 잘라 **4배 확대** (빈 조각은 std<8 로 생략) | `db_02`, `db_03` + 대조군 `kb_01`, `sf_01` |

| 조건 | 정의 |
|---|---|
| `A` | `whole` OCR 단독 (이미지 단독, alt·HTML 미사용) |
| `A_full` | 이미지 단독 최선 = `whole` ∪ `tiles` (+`arc`) |
| `B` | `A_full` + 페이지 HTML 텍스트(`alt`·`page_text_snippet`·페이지 푸터 심의필) + `META-001` |

- 조각(tile/arc) 인식에서는 엔진의 1.5배 보조 패스를 끈다(조각 자체를 확대·분할하므로).
- `B`는 1차 파일럿의 조건 B(alt 메타데이터 결합)를 **HTML 텍스트 결합까지 넓힌 판**이다.
  브라우저 화면에서 텍스트를 함께 뽑는 검수 도구에 해당하며, 파일럿 B와 같은 조건이 아니다.

## 5) 재현 방법

```bash
# 0) 이미지 원본은 비공개 보관 폴더에 있어야 한다 — 먼저 SHA-256 으로 대조한다.
#    SHA256SUMS.txt 의 경로가 저장소 루트 기준이므로 루트에서 실행한다.
sha256sum -c experiments/pilot_nonlife_20261216/SHA256SUMS.txt

# 1) 메타데이터 재생성 (이미지 폴더 경로를 인자로)
python3 experiments/pilot_nonlife_20261216/build_manifest.py /path/to/adv_ocr_pilot_nonlife/images

# 2) 실측 실행 (기본: rapidocr + 한국어 PP-OCRv5 rec ONNX, 항목당 자식 프로세스, 동시 2개)
python3 experiments/pilot_nonlife_20261216/run_nonlife.py \
    --images /path/to/adv_ocr_pilot_nonlife/images \
    --out experiments/pilot_nonlife_20261216

# 3) 테스트
python3 -m pytest -q tests

# 4) Docker 로 한 번에 (PaddleOCR + Tesseract, 이미지 폴더는 읽기 전용 마운트)
scripts/run_docker.sh /path/to/adv_ocr_pilot_nonlife/images            # Linux/Mac
scripts\run_docker.bat D:\path\to\adv_ocr_pilot_nonlife\images         # Windows
```

- 실행 결과(`pilot_results.json` 등)는 커밋되어 있으므로 이미지 원본 없이도 "어떤 입력(해시)에
  어떤 판정이 나왔는지"는 그대로 검증할 수 있다.
- **엔진 주의**: 이 패키지의 커밋된 결과는 `rapidocr_onnxruntime` + `korean_PP-OCRv5_mobile_rec`
  ONNX 모델 실측이다(1차 파일럿과 같은 엔진). `--engine paddle`(저장소 기본)로 다시 돌리면
  `run_metadata.json`의 `engine` 항목이 달라진다 — **엔진별 결과는 같은 표에 섞지 않는다**.
- `run_metadata.json`의 `git_head: 3e79b1e`·`git_dirty: true` 는 **실행 시점의 기록**이다. 이 패키지는
  실행 직후 커밋됐고, 이후 바뀐 것은 체크섬 경로 표기와 `manifest.json`의 `regenerated_at` 뿐이다
  (스크립트·규칙 파일·이미지 해시는 실행 후 그대로다).
- 실행 환경 주의: 항목마다 자식 프로세스를 띄운다. 2250x7257 초장형을 포함한 여러 장을 한
  프로세스에서 연속 처리하면 메모리 누적으로 4GB 환경에서 강제 종료되는 것을 실측으로 확인했다.

## 6) Docker 재현 환경 (`Dockerfile`, `scripts/run_docker.*`)

저장소 루트의 `Dockerfile` 은 Python 3.10-slim 위에 다음을 넣는다.

- `tesseract-ocr` + `tesseract-ocr-kor` (한국어 Tesseract)
- `libgomp1`·`libgl1`·`libglib2.0-0` (paddlepaddle·opencv 런타임 — **libgomp1 이 없으면 paddle import 가 실패**한다)
- `requirements.txt` + `paddlepaddle==3.3.1` + `paddleocr==3.7.2` + `paddlex==3.7.2`
  (빌드 인자 `--build-arg PADDLEOCR_VERSION=...` 로 조정 가능)
- 저장소의 `models/`(PP-OCRv5 det + korean rec)를 그대로 사용하므로 **모델 다운로드 없이 오프라인 실행**이 된다.

`scripts/run_docker.sh` / `scripts/run_docker.bat` 는 이미지 폴더를 `-v ...:ro` 로 마운트하고
기본값으로 `--network none` 으로 실행한다(원본이 컨테이너 밖으로 나가지 않는다).

```bash
scripts/run_docker.sh ~/adv_ocr_pilot_nonlife/images                  # 19건 실측 (paddle 엔진)
scripts/run_docker.sh ~/adv_ocr_pilot/images --pilot life             # 12건 파일럿
scripts/run_docker.sh ~/ad_images --check                             # 광고 점검 리포트(HTML/JSON/XLSX)
scripts/run_docker.sh ~/ad_images -e tesseract                        # Tesseract 로 실행
```

## 7) 한계

- 실측은 OCR 엔진 1종(rapidocr + 한국어 PP-OCRv5 mobile rec) 결과다. PaddleOCR·Tesseract 결과는
  Docker 환경에서 `--engine` 으로 각각 따로 기록한다.
- 19건은 파일럿 규모다. 통계적 일반화가 아니라 "재현 가능한 판정 기록 + 시험 표본"으로 쓴다.
- `kb_01`·`kb_02`는 원본 바이트가 아니라 렌더링 캡처본이다(해외 IP 차단). 픽셀에 HTML 텍스트가 합성돼
  있어 **조건 A에 조건 B의 효과가 일부 섞인다** — 조건 비교에서 이 점을 반드시 밝힌다.
- LLM(Claude) 판정 비교는 다음 단계 과제다(입력·기준 라벨은 이 폴더가 그대로 쓰인다).
