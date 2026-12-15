@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

echo ============================================================
echo   CONTENT STUDIO SKILL - CAI DAT TU DONG CHO WINDOWS
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Chua cai Python 3.10+.
    echo Hay tai tai https://www.python.org/downloads/ ^(nho tick "Add Python to PATH"^) roi chay lai file nay.
    pause
    exit /b 1
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [INFO] Chua thay FFmpeg - dang thu cai tu dong qua winget...
    where winget >nul 2>nul
    if not errorlevel 1 (
        winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
    ) else (
        echo [CANH BAO] Khong co winget. Hay cai FFmpeg thu cong va them vao PATH: https://www.gyan.dev/ffmpeg/builds/
    )
) else (
    echo [OK] Da co FFmpeg.
)

cd /d "%~dp0"

if not exist ".venv" (
    echo [1/4] Dang tao moi truong ao Python ^(.venv^)...
    python -m venv .venv
)

echo [2/4] Dang cai thu vien Python ^(requirements.txt^)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\pip.exe" install -r requirements.txt

echo [3/4] Dang tai trinh duyet Chromium cho TradingView Chart Replay...
".venv\Scripts\playwright.exe" install chromium

echo [4/4] Dang kiem tra lai he thong...
".venv\Scripts\python.exe" -c "import cv2, PIL, numpy, playwright; print('[OK] Moi thu vien Python da san sang!')"

echo.
echo ============================================================
echo   HOAN TAT! Chay thu video Wyckoff mau bang lenh:
echo   .venv\Scripts\python.exe skills\content-studio\scripts\chart_replay.py --pattern wyckoff_accumulation --theme dark_neon --music vn_tai_sinh --out output\wyckoff_9x16.mp4
echo ============================================================
pause
