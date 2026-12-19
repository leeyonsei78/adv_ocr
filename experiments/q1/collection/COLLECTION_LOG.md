# Q1 수집 로그 요약

- 수집 산출물: `q1_collect_out2`
- 최종 수집: **138건** (`dev` 30건, `test` 108건)
- 실패·제외: **79건**
- 표본 결정: `test` 108건으로 확정하며 추가 수집하지 않는다.
- 이미지 처리: 이미지 화면은 열지 않고, 익명 manifest의 목록과 이미지 바이트 SHA-256만 대조했다.

## 보험사 코드별 건수

| 코드 | 건수 |
|---|---:|
| A | 10 |
| B | 1 |
| C | 7 |
| D | 1 |
| E | 8 |
| F | 6 |
| G | 5 |
| H | 2 |
| I | 2 |
| J | 7 |
| K | 16 |
| L | 4 |
| M | 8 |
| N | 8 |
| O | 9 |
| P | 5 |
| Q | 13 |
| R | 3 |
| S | 6 |
| T | 5 |
| U | 11 |
| V | 1 |

## 형식별 건수

- `landing_page`: 104건
- `event_page`: 27건
- `leaflet_pdf`: 3건
- `blog_card`: 4건

## 심의필 문구 유무(글자 기준)

- `yes`: 93건
- `no`: 45건

## 실패·제외 사유별 건수

수집기의 마지막 요약을 그대로 집계했으며, URL·회사명 등 비공개 출처 정보는 옮기지 않았다.

| 사유 | 건수 |
|---|---:|
| `excluded_own_company` | 9 |
| `duplicate_image` | 24 |
| `robots_disallow` | 15 |
| `Page.goto: Download is starting` | 7 |
| `http_403` | 2 |
| `http_400` | 3 |
| `http_404` | 3 |
| `http_500` | 1 |
| `blocked_or_error_page` | 1 |
| `Page.goto: net::ERR_CONNECTION_TIMED_OUT` 계열 | 5 |
| `Page.goto: net::ERR_CERT_COMMON_NAME_INVALID` 계열 | 3 |
| `Page.goto: net::ERR_CERT_DATE_INVALID` 계열 | 2 |
| `Page.goto: net::ERR_EMPTY_RESPONSE` | 1 |
| `Page.goto: net::ERR_NAME_NOT_RESOLVED` | 1 |
| `Page.evaluate: Execution context was destroyed, most likely because of a navigation.` | 1 |
| `Connection closed while reading from the driver` | 1 |
| `HTTPSConnectionPool ... Max retries exceeded` | 1 |
| **합계** | **79** |

## SHA-256 확인

- 익명 manifest 행 수: 138
- 이미지 파일 수: 138
- manifest SHA-256과 실제 이미지 바이트 SHA-256 일치: **138/138**
- 상세 목록: [`image_sha256.txt`](image_sha256.txt)
- `corpus_expand_20261219`와 SHA-256 중복: **0건**
- 중복으로 `test`에서 제외한 건: **0건**
- 대조 상세: [`corpus_expand_dedup.json`](corpus_expand_dedup.json)

## 비공개 파일 미등록

`sources_private.csv`, `insurer_codes_private.csv`, `failures_private.csv`, 수집 이미지 및 `raw/` 파일은 저장소에 넣지 않았다.
