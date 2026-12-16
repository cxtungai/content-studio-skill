@echo off
chcp 65001 >nul
setlocal DisableDelayedExpansion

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
".venv\Scripts\pip.exe" install -r requirements.txt || exit /b 1

echo [3/4] Dang tai trinh duyet Chromium cho TradingView Chart Replay...
".venv\Scripts\playwright.exe" install chromium || exit /b 1

echo [4/4] Dang kiem tra lai he thong...
".venv\Scripts\python.exe" -c "import cv2, PIL, numpy, playwright, yaml; print('[OK] Moi thu vien Python da san sang!')" || exit /b 1
for %%A in (.claude .agents) do (
    if not exist "%USERPROFILE%\%%A\skills" mkdir "%USERPROFILE%\%%A\skills" || exit /b 1
    for %%S in (social-writer whiteboard-video chart-replay social-publisher) do (
        if not exist "%USERPROFILE%\%%A\skills\%%S" (
            mklink /J "%USERPROFILE%\%%A\skills\%%S" "%CD%\skills\%%S" || exit /b 1
        )
        ".venv\Scripts\python.exe" -c "import os,sys; sys.exit(not os.path.samefile(sys.argv[1],sys.argv[2]))" "%USERPROFILE%\%%A\skills\%%S" "%CD%\skills\%%S" || (
            echo [LOI] %%A\skills\%%S da ton tai va tro sang thu muc khac. Khong ghi de.
            exit /b 1
        )
    )
)

echo.
echo ============================================================
echo   HOAN TAT! Repo gom 4 skill doc lap:
echo   social-writer, whiteboard-video, chart-replay, social-publisher
echo   Chay thu anh xem truoc trendline ^(2 giay^):
echo   .venv\Scripts\python.exe skills\chart-replay\scripts\chart_replay.py --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 --anchors-json skills\chart-replay\examples\btc_2024_ihs_flag_anchors.json --theme dark_neon --preview-png output\preview_btc.png
echo ============================================================
pause
