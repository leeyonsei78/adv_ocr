@echo off
rem ============================================================
rem  adreview 재현 컨테이너 실행 (Windows)
rem  - 이미지 폴더를 읽기 전용으로 마운트하고, 기본값은 네트워크 없이(--network none) 돌린다.
rem
rem  사용법
rem    scripts\run_docker.bat <이미지폴더> [옵션]
rem
rem  옵션
rem    -e <paddle^|tesseract^|rapidocr>   OCR 엔진 (기본 paddle)
rem    --pilot <nonlife^|life>           실측 스크립트 선택 (기본 nonlife)
rem    --check                          광고 점검 리포트(adreview check)로 실행
rem    --out <폴더>                     결과 폴더 (기본 output\docker_<시각>)
rem    --build                          이미지를 다시 빌드
rem    --network                        네트워크 허용 (rapidocr 한국어 모델 내려받을 때만)
rem
rem  예
rem    scripts\run_docker.bat D:\adv_ocr_pilot_nonlife\images
rem    scripts\run_docker.bat D:\adv_ocr_pilot\images --pilot life -e tesseract
rem    scripts\run_docker.bat D:\ad_images --check
rem ============================================================
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0\.."

set "IMAGE=%ADREVIEW_IMAGE%"
if "%IMAGE%"=="" set "IMAGE=adreview:pilot"
set "ENGINE=paddle"
set "PILOT="
set "MODE=pilot"
set "OUT="
set "DO_BUILD=0"
set "NETWORK=none"
set "EXTRA="

if "%~1"=="" goto :usage
set "IMG_DIR=%~1"
shift

:parse
if "%~1"=="" goto :ready
if /i "%~1"=="-e" (set "ENGINE=%~2" & shift & shift & goto :parse)
if /i "%~1"=="--engine" (set "ENGINE=%~2" & shift & shift & goto :parse)
if /i "%~1"=="--pilot" (set "PILOT=%~2" & shift & shift & goto :parse)
if /i "%~1"=="--check" (set "MODE=check" & shift & goto :parse)
if /i "%~1"=="--out" (set "OUT=%~2" & shift & shift & goto :parse)
if /i "%~1"=="--build" (set "DO_BUILD=1" & shift & goto :parse)
if /i "%~1"=="--network" (set "NETWORK=bridge" & shift & goto :parse)
if /i "%~1"=="--help" goto :usage
echo [오류] 알 수 없는 옵션: %~1
goto :usage

:ready
if "%PILOT%"=="" set "PILOT=nonlife"
if not exist "%IMG_DIR%" (
  echo [오류] 이미지 폴더를 찾을 수 없습니다: %IMG_DIR%
  exit /b 1
)
rem Docker Desktop 은 Windows 경로를 그대로 받는다(드라이브 문자 포함)
for %%I in ("%IMG_DIR%") do set "IMG_ABS=%%~fI"
if "%OUT%"=="" set "OUT=%CD%\output\docker_%DATE:~0,4%%DATE:~5,2%%DATE:~8,2%_%TIME:~0,2%%TIME:~3,2%%TIME:~6,2%"
set "OUT=%OUT: =0%"
if not exist "%OUT%" mkdir "%OUT%"

where docker >nul 2>nul || (
  echo [오류] docker 가 설치되어 있지 않습니다. Docker Desktop 을 먼저 설치하세요.
  exit /b 1
)

docker image inspect "%IMAGE%" >nul 2>nul
if not errorlevel 1 goto :maybe_build
set "DO_BUILD=1"

:maybe_build
if "%DO_BUILD%"=="1" (
  echo [1/2] 이미지 빌드: %IMAGE% ^(최초 1회, 수 분 걸립니다^)
  docker build -t "%IMAGE%" "%CD%" || ( echo [오류] 이미지 빌드 실패 & exit /b 1 )
)

if /i "%MODE%"=="check" goto :check

if /i "%PILOT%"=="life" (
  set "SCRIPT=experiments/pilot_20261216/run_pilot.py"
  set "OUTSUB=%OUT%\pilot_life"
) else (
  set "SCRIPT=experiments/pilot_nonlife_20261216/run_nonlife.py"
  set "OUTSUB=%OUT%\pilot_nonlife"
)
if not exist "%OUTSUB%" mkdir "%OUTSUB%"
echo [2/2] 실측 실행 (%PILOT%, 엔진=%ENGINE%, 네트워크=%NETWORK%)
docker run --rm -i --network %NETWORK% -v "%IMG_ABS%:/data/images:ro" -v "%OUTSUB%:/out" "%IMAGE%" ^
  python %SCRIPT% --images /data/images --out /out --engine %ENGINE%
echo.
echo 결과: %OUTSUB%  (pilot_results.json · pilot_summary.md · run_metadata.json)
goto :eof

:check
echo [2/2] 광고 점검 실행 (엔진=%ENGINE%, 네트워크=%NETWORK%)
docker run --rm -i --network %NETWORK% -v "%IMG_ABS%:/data/images:ro" -v "%OUT%:/out" "%IMAGE%" ^
  sh -c "python -m adreview check /data/images/* --engine %ENGINE% --out /out"
echo.
echo 결과: %OUT%  (index.html · result.json · xlsx)
goto :eof

:usage
echo.
echo  사용법: scripts\run_docker.bat ^<이미지폴더^> [옵션]
echo    -e ^<paddle^|tesseract^|rapidocr^>   OCR 엔진 (기본 paddle)
echo    --pilot ^<nonlife^|life^>           실측 스크립트 (기본 nonlife)
echo    --check                          광고 점검 리포트로 실행
echo    --out ^<폴더^>                     결과 폴더
echo    --build                          이미지 다시 빌드
echo    --network                        네트워크 허용
exit /b 1
