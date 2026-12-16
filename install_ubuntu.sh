#!/usr/bin/env bash
set -euo pipefail

echo "============================================================"
echo "  CONTENT STUDIO SKILL - CÀI ĐẶT TỰ ĐỘNG CHO UBUNTU / VPS"
echo "============================================================"

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_DIR"

echo "[1/5] Cài gói hệ thống (Python, FFmpeg, Git, Font tiếng Việt)..."
if command -v apt-get >/dev/null 2>&1; then
  SUDO=""
  if [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1; then
    SUDO="sudo"
  fi
  $SUDO apt-get update -y
  $SUDO apt-get install -y python3 python3-venv python3-pip ffmpeg git fonts-dejavu-core fonts-noto-core
fi

echo "[2/5] Tạo môi trường ảo Python (.venv)..."
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

echo "[3/5] Cài thư viện Python (requirements.txt)..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "[4/5] Tải Chromium + thư viện hệ thống cho Playwright (TradingView Chart Replay)..."
.venv/bin/playwright install --with-deps chromium

echo "[5/5] Gắn skill vào Claude/Agents & kiểm tra hệ thống..."
bash "$REPO_DIR/install.sh"
.venv/bin/python -c "import cv2, PIL, numpy, playwright; print('[OK] Toàn bộ thư viện đã sẵn sàng!')"
ffmpeg -version | head -n 1

echo ""
echo "============================================================"
echo "  HOÀN TẤT! Đã cài 4 skill độc lập (social-writer, whiteboard-video, chart-replay, social-publisher)."
echo "  Chạy thử ảnh xem trước trendline (2 giây):"
echo "  .venv/bin/python skills/chart-replay/scripts/chart_replay.py --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 --anchors-json skills/chart-replay/examples/btc_2024_ihs_flag_anchors.json --theme dark_neon --preview-png output/preview_btc.png"
echo "============================================================"
