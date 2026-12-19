# Q1 개발·봉인 도구 테스트 기록

- 단계: 3단계 개발 및 봉인 도구 합성 시험
- 대상 모델 호출: **없음**
- Ollama 호출: **없음**
- 실제 광고 이미지: **열지 않음**
- 봉인 시험 입력: 테스트가 만든 합성 CSV와 테스트 전용 임시 비밀번호

## 합성 시나리오

- 정상 VLM 응답: 2개 fixture, 가짜 JSON 응답
- 정상 OCR-text 응답: 이미지 필드가 없는 1개 fixture, 가짜 JSON 응답
- 모델 오류: 합성 예외
- timeout: 합성 `TimeoutError`
- JSON 파싱 실패: `not-json`
- 부분 성공: 정상 1건 + 실패 2건
- 중단: 첫 unit 뒤 명시적 abort
- 봉인: 7-Zip AES-256 헤더 암호화(`-mhe=on`) archive 생성
- 검증: archive SHA-256·바이트 수 대조
- 개봉: 모든 preflight 조건이 참인 합성 사전 조건에서 왕복
- 개봉 차단: preflight 조건이 거짓일 때 비밀번호 프롬프트 전에 거부

## 실행 결과

```text
python -m pytest tests/test_q1_runner.py tests/test_q1_seal.py -q
8 passed

python -m pytest -q
68 passed
```

테스트는 가짜 client를 주입했으며 네트워크·Ollama endpoint를 사용하지 않았다.
실제 모델 응답이나 실제 라벨은 생성하지 않았다.
