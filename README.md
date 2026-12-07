# Content Studio Skill

Bộ **Agent Skill độc lập** đọc tri thức đã duyệt (`verified`) từ repo [`SecondBrain`](https://github.com/cxtungai/SecondBrain) để sản xuất **chuỗi video ngắn ~1 phút** (`Dark Documentary × Whiteboard`, khóa 1 giọng tiếng Việt `Edge TTS`) + **bài post social** và đăng đa kênh có duyệt (**TikTok, YouTube Shorts, Instagram Reels, Facebook Reels**).

- **0đ tiền API viết bài:** Toàn bộ khâu đọc tri thức, tách series và viết kịch bản chạy trực tiếp bằng gói subscription AI của bạn (**Claude Code**, **Codex CLI**, **Gemini CLI**, **Cursor**).
- **Tách biệt hoàn toàn khỏi `SecondBrain`:** Mọi file MP4/PNG/MP3 nặng nằm ở `./output/` ngoài git, giữ kho tri thức `.md` luôn siêu nhẹ.

## Cài đặt nhanh

```bash
pip install -r requirements.txt
bash install.sh
```

Cài đặt đường dẫn tới kho `SecondBrain` trên máy bạn (mặc định `../SecondBrain`):

```bash
export SECONDBRAIN_DIR="/duong/dan/toi/SecondBrain"
```

## Cách dùng trong Claude Code / Codex CLI

Gõ trực tiếp:
- `/content-studio price-action`
- `/content-studio 7 nguyên lý cốt lõi của học tập`

Chế độ ảnh (`--image-mode`):
- `svg` (**0đ**): Xuất khung hình Whiteboard & Dark Documentary bằng HTML/SVG qua Chrome headless.
- `openai`: Vẽ tranh nghệ thuật bằng `gpt-image-2` (cần `OPENAI_API_KEY`).
- `custom`: Dùng thư mục ảnh PNG tự tạo từ Chrome gói sub ChatGPT Plus / Gemini Pro (`--assets-dir`).
- `auto`: Tự ưu tiên `custom` → `openai` → `svg`.
