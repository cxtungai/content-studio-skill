# Content Studio Skill v3

Bộ **Agent Skill độc lập** đọc tri thức đã duyệt (`verified`) từ repo [`SecondBrain`](https://github.com/cxtungai/SecondBrain) để vận hành trọn quy trình nội dung đa kênh với **Grok (`XAI_API_KEY`) làm mặc định**:

1. **Dựng Video Chart Replay TradingView thật (`chart_replay.py`, 0đ API):** Dữ liệu nến lịch sử thật (Binance/Yahoo) hoặc chart mô phỏng siêu thực theo tri thức `SecondBrain` (`--pattern wyckoff_accumulation`), vẽ nét mảnh phân cấp Chính/Phụ bằng **icon cây bút phát sáng**, nhạc trending VN (`vn_tai_sinh`, `vn_cat_doi`) tự khớp bass drop + **SFX từng điểm chạm**, thẻ popup giải thích đa mô hình và chữ ký thương hiệu **`TungDiLac`**.
2. **Tạo bài viết Social đa kênh** (`generate_social_posts.py`): Facebook, X (Twitter), Threads, LinkedIn + Caption video ngắn, bám 100% số liệu nguồn, gắn chữ ký `TungDiLac` và phễu điều hướng về web `SecondBrain`.
3. **Dựng Video Whiteboard Hand-Draw 9:16 & 16:9** (`generate_script_grok.py` + `render_video.py`): Bàn tay vẽ dần từng nét khớp 1-1 lời đọc (`8–12 giây/cảnh`), chuyển cảnh mượt tan nền trắng, lồng tiếng Việt Edge TTS.
4. **Gửi duyệt & Auto-Post đa nền tảng** (`notify_telegram.py` + `publish_social.py`): Hỗ trợ đăng **Bài viết chữ**, **Bài viết ảnh/carousel** và **Video MP4** qua Upload-Post (TikTok, YouTube, Instagram, Facebook, X, Threads, LinkedIn) với **khóa duyệt bắt buộc `--confirm`** (không có `--confirm` chỉ chạy `DRY_RUN` xem trước).

## Cài đặt 1 chạm (Windows & Ubuntu VPS)

### Windows (Máy cá nhân & Windows Server)
1. Cài sẵn [Python 3.10+](https://www.python.org/downloads/) *(nhớ tick **Add Python to PATH**)* và [Git](https://git-scm.com/downloads/win).
2. Tải repo này về rồi bấm đúp **`install_windows.bat`** (tự cài FFmpeg qua `winget`, tạo `.venv`, cài thư viện và tải Chromium cho TradingView Chart Replay).

### Ubuntu / Linux VPS
```bash
git clone https://github.com/cxtungai/content-studio-skill.git
cd content-studio-skill
bash install_ubuntu.sh
```

### Chạy thử video Chart Replay (0đ API)
```bash
# 1) Chart thật BTC/USDT Vai Đầu Vai Ngược + Cờ Tăng (nhạc VN + SFX từng điểm):
# Ubuntu / macOS:
.venv/bin/python skills/content-studio/scripts/chart_replay.py \
  --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 \
  --anchors-json skills/content-studio/examples/btc_2024_ihs_flag_anchors.json \
  --title "BTC/USDT (1D) • VAI ĐẦU VAI NGƯỢC + CỜ TĂNG" \
  --theme dark_neon --music vn_tai_sinh \
  --out output/btc_ihs_flag_9x16.mp4

# Windows (CMD / PowerShell):
.venv\Scripts\python.exe skills\content-studio\scripts\chart_replay.py ^
  --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 ^
  --anchors-json skills\content-studio\examples\btc_2024_ihs_flag_anchors.json ^
  --title "BTC/USDT (1D) • VAI ĐẦU VAI NGƯỢC + CỜ TĂNG" ^
  --theme dark_neon --music vn_tai_sinh ^
  --out output\btc_ihs_flag_9x16.mp4

# 2) Chart mô phỏng Wyckoff Tích lũy (0đ):
.venv/bin/python skills/content-studio/scripts/chart_replay.py \
  --pattern wyckoff_accumulation --theme dark_neon --music vn_cat_doi \
  --out output/wyckoff_9x16.mp4
```

### Biến môi trường tùy chọn (chỉ cần khi viết bài social / gửi Telegram / auto-post)
```bash
export SECONDBRAIN_DIR="/duong/dan/toi/SecondBrain"
export XAI_API_KEY="xai-..."              # Grok (kịch bản + bài social + ảnh grok-imagine-image)
export TELEGRAM_BOT_TOKEN="..."           # Gửi bản nháp duyệt qua Telegram
export UPLOAD_POST_API_KEY="..."          # Đăng đa kênh khi bạn xác nhận --confirm
```

## Chế độ ảnh (`--image-mode`)

- `grok` *(Mặc định khi có `XAI_API_KEY`)*: `grok-imagine-image` (dùng chung quỹ tuần gói Grok Plus/Premium hoặc $0,02/ảnh 2K).
- `openai`: `gpt-image-2` (thêm `--batch` để giảm 50% giữ ảnh full `1536×1024`, hoặc `--grid-2x2` nhanh).
- `custom`: Thư mục ảnh PNG có sẵn (`--assets-dir`).
- `svg` (**0đ**): Xuất khung hình HTML/SVG qua Chrome headless.
- `auto`: Tự ưu tiên `custom` → `grok` → `openai` → `svg`.
