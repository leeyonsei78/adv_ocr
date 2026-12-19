# 파일럿 재수집 unavailable 제외 기록

- 원 기록: `experiments/q1/recollection/recollect_run.json` 및 `pilot_recollect_manifest.json`
- `recollect_attempt_001` 전체 31건 중 `unavailable` 24건은 개발 세트에 넣지 않았다.
- 이유: 재수집 결과가 `robots_disallow_or_unavailable`이고, 현재 사용 가능한 이미지 바이트와 새 SHA-256이 없기 때문이다.
- 이 24건은 q1_collect_out2의 최종 `dev` 30건 또는 `test` 108건으로 대체하지 않았으며, 별도 파일럿 제외로만 기록한다.
- 원본 이미지와 비공개 매핑은 저장소 밖에 둔다.
