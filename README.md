# Content Studio Skills (`TungDiLac`)

Bộ **4 Agent Skill độc lập** cho **Claude Code / Codex**, đọc tri thức đã duyệt (`verified`) từ kho [`SecondBrain`](https://github.com/cxtungai/SecondBrain) và dùng thống nhất chữ ký **`TungDiLac`**:

| Skill | Thư mục | Chức năng chuyên biệt |
| :--- | :--- | :--- |
| **`social-writer`** | `skills/social-writer/` | Đọc `SecondBrain` (cả bài hoặc 1 khối `K01`) → viết bài Facebook, X, Threads, LinkedIn & caption video ngắn. |
| **`whiteboard-video`** | `skills/whiteboard-video/` | Dựng video vẽ tay thuyết minh 9:16 & 16:9 cho **mọi chủ đề tri thức tổng hợp** (tâm lý, vĩ mô, quản lý vốn, tư duy, AI...). |
| **`chart-replay`** | `skills/chart-replay/` | **Chỉ dành cho Phân tích Kỹ thuật biểu đồ nến** (nến thật Binance/Yahoo & chart mô phỏng TradingView, 0đ API, kiểm duyệt trendline bằng `--dump-pivots` + `--preview-png`, bút vẽ phát sáng, nhạc VN + SFX). |
| **`social-publisher`** | `skills/social-publisher/` | Tùy chọn gửi nháp Telegram & đăng đa kênh (chỉ đăng khi có khóa `--confirm`). |

## Quy tắc lấy Cả bài vs Tách 1 khối (`K01, K02...`)

- **Tách 1 khối (`K01`, `K02`...):** Dùng cho **Video ngắn 9:16**, **X / Threads**, **1 video Chart Replay** (mỗi sản phẩm truyền đúng 1 ý trọng tâm).
- **Lấy cả bài (Full Note):** Dùng cho **Facebook / LinkedIn bài dài**, **Video ngang 16:9**, **Bài Web SEO**.

## Cài đặt 1 chạm (Windows & Ubuntu VPS)

### Windows (Máy cá nhân & Windows Server)
1. Cài sẵn [Python 3.10+](https://www.python.org/downloads/) *(nhớ tick **Add Python to PATH**)* và [Git](https://git-scm.com/downloads/win).
2. Tải repo về rồi bấm đúp **`install_windows.bat`** (tự cài FFmpeg, tạo `.venv`, cài thư viện và tải Chromium).

### Ubuntu / Linux VPS (hoặc cài 4 skill vào Claude Code / Codex)
```bash
git clone https://github.com/cxtungai/content-studio-skill.git
cd content-studio-skill
bash install_ubuntu.sh
```
*(Nếu máy đã có sẵn môi trường và chỉ muốn gắn 4 skill vào `~/.claude/skills/` và `~/.agents/skills/`, chạy `bash install.sh`.)*

## Quy trình chống kẻ lệch Trendline trong `chart-replay`

```bash
# Bước 1: In bảng ngày/giá đỉnh-đáy OHLCV thật để khóa điểm vẽ chuẩn 100%
.venv/bin/python skills/chart-replay/scripts/chart_replay.py \
  --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 \
  --dump-pivots

# Bước 2: Xuất ảnh tĩnh kiểm tra toàn bộ trendline/neckline trong ~2 giây TRƯỚC khi dựng video
.venv/bin/python skills/chart-replay/scripts/chart_replay.py \
  --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 \
  --anchors-json skills/chart-replay/examples/btc_2024_ihs_flag_anchors.json \
  --theme dark_neon --preview-png output/preview_btc.png

# Bước 3: Sau khi duyệt ảnh preview chuẩn 100%, render video 9:16 hoàn chỉnh (30s • 0đ API)
.venv/bin/python skills/chart-replay/scripts/chart_replay.py \
  --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 \
  --anchors-json skills/chart-replay/examples/btc_2024_ihs_flag_anchors.json \
  --title "BTC/USDT (1D) • VAI ĐẦU VAI NGƯỢC + CỜ TĂNG" \
  --theme dark_neon --music vn_tai_sinh \
  --out output/btc_ihs_flag_9x16.mp4

# Chart mô phỏng Wyckoff Tích lũy (0đ API):
.venv/bin/python skills/chart-replay/scripts/chart_replay.py \
  --pattern wyckoff_accumulation --theme dark_neon --music vn_cat_doi \
  --out output/wyckoff_9x16.mp4
```

## Biến môi trường tùy chọn
```bash
export SECONDBRAIN_DIR="/duong/dan/toi/SecondBrain"
export XAI_API_KEY="xai-..."              # Grok (chỉ cần khi viết bài social / kịch bản whiteboard)
export TELEGRAM_BOT_TOKEN="..."           # Tùy chọn sau này khi bật social-publisher
export UPLOAD_POST_API_KEY="..."          # Tùy chọn sau này khi bật auto-post (--confirm)
```
