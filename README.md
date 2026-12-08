# Content Studio Skill v3

Bộ **Agent Skill độc lập** đọc tri thức đã duyệt (`verified`) từ repo [`SecondBrain`](https://github.com/cxtungai/SecondBrain) để vận hành trọn quy trình nội dung đa kênh với **Grok (`XAI_API_KEY`) làm mặc định**:

1. **Tạo bài viết Social đa kênh** (`generate_social_posts.py`): Facebook, X (Twitter), Threads, LinkedIn + Caption video ngắn, bám 100% số liệu nguồn và gắn phễu điều hướng về web `SecondBrain`.
2. **Dựng Video Whiteboard Hand-Draw 9:16 & 16:9** (`generate_script_grok.py` + `render_video.py`): Bàn tay vẽ dần từng nét khớp 1-1 lời đọc (`8–12 giây/cảnh`), chuyển cảnh mượt tan nền trắng, lồng tiếng Việt Edge TTS.
3. **Gửi duyệt & Auto-Post đa nền tảng** (`notify_telegram.py` + `publish_social.py`): Hỗ trợ đăng **Bài viết chữ**, **Bài viết ảnh/carousel** và **Video MP4** qua Upload-Post (TikTok, YouTube, Instagram, Facebook, X, Threads, LinkedIn) với **khóa duyệt bắt buộc `--confirm`** (không có `--confirm` chỉ chạy `DRY_RUN` xem trước).

## Cài đặt nhanh

```bash
pip install -r requirements.txt
bash install.sh
export SECONDBRAIN_DIR="/duong/dan/toi/SecondBrain"
export XAI_API_KEY="xai-..."              # Grok mặc định (kịch bản + bài social + ảnh grok-imagine-image)
export UPLOAD_POST_API_KEY="..."          # Đăng đa kênh khi bạn xác nhận --confirm
```

## Chế độ ảnh (`--image-mode`)

- `grok` *(Mặc định khi có `XAI_API_KEY`)*: `grok-imagine-image` (dùng chung quỹ tuần gói Grok Plus/Premium hoặc $0,02/ảnh 2K).
- `openai`: `gpt-image-2` (thêm `--batch` để giảm 50% giữ ảnh full `1536×1024`, hoặc `--grid-2x2` nhanh).
- `custom`: Thư mục ảnh PNG có sẵn (`--assets-dir`).
- `svg` (**0đ**): Xuất khung hình HTML/SVG qua Chrome headless.
- `auto`: Tự ưu tiên `custom` → `grok` → `openai` → `svg`.
