# 광고 1차 점검(adreview) 재현 환경 — PaddleOCR + Tesseract
#
#   빌드:  docker build -t adreview:pilot .
#   실행:  scripts/run_docker.sh <이미지폴더>        (Linux/Mac)
#          scripts\run_docker.bat <이미지폴더>      (Windows)
#
# 왜 이미지로 묶는가:
#   - 오프라인(폐쇄망) PC에서도 같은 조건으로 실험을 다시 돌리기 위해. 모델은 저장소의 models/ 를
#     그대로 쓰고(Paddle PP-OCRv5 det + korean rec), Tesseract 는 kor 데이터를 apt 로 넣는다.
#   - 실행 시 `--network none` 으로 띄우면 이미지 폴더가 컨테이너 밖으로 나가지 않는다(외부 유출 없음).
#
# 한국어 OCR 엔진 선택:
#   paddle    : 저장소 기본. models/ 의 로컬 모델만 사용 → 네트워크 불필요.
#   tesseract : apt 로 넣은 kor 데이터 사용 → 네트워크 불필요(정확도는 paddle 보다 낮다).
#   rapidocr  : 이미지에 기본 포함하지 않는다(한국어 rec 모델을 HuggingFace 에서 한 번 내려받아야 함).
#               필요하면 아래 주석 줄을 풀고 빌드한다.
FROM python:3.10-slim

# paddlepaddle/paddleocr/paddlex 조합은 저장소가 검증한 판을 기본값으로 둔다.
#   paddlepaddle 3.3.1 : cp310 manylinux wheel 있음(확인)
#   paddleocr 3.7.0 / paddlex 3.7.2 : pure python wheel(버전은 PyPI 색인으로 확인)
# paddleocr 3.7.2 는 PyPI 에 없다 — 빌드 인자로 바꿀 때 실제 존재하는 판인지 확인할 것.
ARG PADDLE_VERSION=3.3.1
ARG PADDLEOCR_VERSION=3.7.0
ARG PADDLEX_VERSION=3.7.2

ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PIP_NO_CACHE_DIR=1 \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True

# 시스템 의존성
#   tesseract-ocr / tesseract-ocr-kor : 한국어 Tesseract
#   libgomp1        : paddlepaddle 가 libgomp.so.1 을 요구한다(없으면 import 단계에서 실패)
#   libgl1, libglib2.0-0 : opencv-python-headless 가 쓰는 런타임 라이브러리
#   fonts-noto-cjk  : PDF/이미지 처리에서 한글 글꼴이 필요한 경우 대비
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-kor \
        libgomp1 \
        libgl1 \
        libglib2.0-0 \
        fonts-noto-cjk \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# PaddleOCR 스택 (모델 파일은 저장소 models/ 에 이미 들어 있다 — 폐쇄망 재현용)
RUN pip install --no-cache-dir \
        "paddlepaddle==${PADDLE_VERSION}" \
        "paddleocr==${PADDLEOCR_VERSION}" \
        "paddlex==${PADDLEX_VERSION}"

# 선택: rapidocr(한국어 rec 모델을 처음 실행할 때 내려받는다 — 네트워크 필요)
# RUN pip install --no-cache-dir rapidocr_onnxruntime==1.4.4

COPY . .

# 빌드 검증: 패키지·엔진 바이너리·한국어 데이터가 실제로 올라왔는지 확인하고 실패하면 빌드를 멈춘다.
RUN python -c "import adreview, cv2, yaml, pytesseract; print('adreview import OK')" \
 && python -c "import paddle, paddleocr; print('paddle OK', paddle.__version__)" \
 && tesseract --list-langs | grep -q kor && echo "tesseract kor OK"

CMD ["python", "-m", "adreview", "--help"]
