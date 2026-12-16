#!/bin/sh
# ============================================================
#  adreview 재현 컨테이너 실행 (Linux / macOS)
#  - 이미지 폴더를 읽기 전용으로 마운트하고, 기본값은 네트워크 없이(--network none) 돌린다.
#  - 이미지 원본은 컨테이너 안에서만 읽히고 밖으로 나가지 않는다.
#
#  사용법
#    scripts/run_docker.sh <이미지폴더> [옵션]
#
#  옵션
#    -e, --engine <paddle|tesseract|rapidocr>   OCR 엔진 (기본 paddle)
#        --pilot <nonlife|life>                 실측 스크립트 선택 (기본 nonlife)
#        --check                                광고 점검 리포트(adreview check)로 실행
#        --out <폴더>                           결과 폴더 (기본 ./output/docker_<시각>)
#        --build                                이미지를 다시 빌드
#        --network                              네트워크 허용 (rapidocr 한국어 모델 내려받을 때만)
#        -- <인자...>                           컨테이너 명령에 그대로 덧붙일 인자
#
#  예
#    scripts/run_docker.sh ~/adv_ocr_pilot_nonlife/images
#    scripts/run_docker.sh ~/adv_ocr_pilot/images --pilot life -e tesseract
#    scripts/run_docker.sh ~/ad_images --check --out ./output/run_dock
# ============================================================
set -eu

IMAGE="${ADREVIEW_IMAGE:-adreview:pilot}"
ENGINE="paddle"
PILOT="nonlife"
MODE="pilot"
OUT=""
DO_BUILD=0
NETWORK="none"
EXTRA=""

die() { echo "[오류] $*" >&2; exit 1; }

[ $# -ge 1 ] || { sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; exit 1; }
IMG_DIR="$1"; shift

while [ $# -gt 0 ]; do
  case "$1" in
    -e|--engine) ENGINE="${2:?엔진 이름이 필요합니다}"; shift 2 ;;
    --pilot) PILOT="${2:?nonlife 또는 life}"; shift 2 ;;
    --check) MODE="check"; shift ;;
    --out) OUT="${2:?폴더 경로가 필요합니다}"; shift 2 ;;
    --build) DO_BUILD=1; shift ;;
    --network) NETWORK="bridge"; shift ;;
    --) shift; EXTRA="$*"; break ;;
    -h|--help) sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "알 수 없는 옵션: $1 (도움말: $0 --help)" ;;
  esac
done

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
[ -d "$IMG_DIR" ] || die "이미지 폴더를 찾을 수 없습니다: $IMG_DIR"
IMG_DIR="$(cd "$IMG_DIR" && pwd)"
[ -n "$OUT" ] || OUT="$ROOT/output/docker_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

command -v docker >/dev/null 2>&1 || die "docker 가 설치되어 있지 않습니다. Docker Desktop(또는 docker engine)을 먼저 설치하세요."

if [ "$DO_BUILD" -eq 1 ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "[1/2] 이미지 빌드: $IMAGE (최초 1회, 수 분 걸립니다)"
  docker build -t "$IMAGE" "$ROOT" || die "이미지 빌드 실패"
fi

case "$MODE" in
  pilot)
    if [ "$PILOT" = "life" ]; then
      SCRIPT="experiments/pilot_20261216/run_pilot.py"
      OUTSUB="$OUT/pilot_life"
    else
      SCRIPT="experiments/pilot_nonlife_20261216/run_nonlife.py"
      OUTSUB="$OUT/pilot_nonlife"
    fi
    mkdir -p "$OUTSUB"
    CMD="python $SCRIPT --images /data/images --out /out --engine $ENGINE"
    [ -n "$EXTRA" ] && CMD="$CMD $EXTRA"
    echo "[2/2] 실측 실행 ($PILOT, 엔진=$ENGINE, 네트워크=$NETWORK)"
    docker run --rm -i --network "$NETWORK" \
      -v "$IMG_DIR":/data/images:ro \
      -v "$OUTSUB":/out \
      "$IMAGE" sh -c "$CMD"
    echo "결과: $OUTSUB (pilot_results.json · pilot_summary.md · run_metadata.json)"
    ;;
  check)
    CMD="python -m adreview check /data/images/* --engine $ENGINE --out /out"
    [ -n "$EXTRA" ] && CMD="$CMD $EXTRA"
    echo "[2/2] 광고 점검 실행 (엔진=$ENGINE, 네트워크=$NETWORK)"
    docker run --rm -i --network "$NETWORK" \
      -v "$IMG_DIR":/data/images:ro \
      -v "$OUT":/out \
      "$IMAGE" sh -c "$CMD"
    echo "결과: $OUT (index.html · result.json · xlsx)"
    ;;
esac
