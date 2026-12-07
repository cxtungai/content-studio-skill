---
name: content-studio
description: Đọc tri thức đã duyệt từ kho SecondBrain (hoặc file Markdown tri thức) để tự động viết kịch bản chuỗi video ngắn ~1 phút (phong cách Dark Documentary x Whiteboard), lồng tiếng Việt khóa 1 giọng duy nhất, dựng MP4 dọc 1080x1920, viết bài social và đăng 4 kênh (TikTok, YouTube Shorts, IG/FB Reels) khi người dùng duyệt. Chạy 100% bằng gói subscription AI (0đ API LLM).
argument-hint: <slug hoặc chủ đề trong SecondBrain, vd: "price-action" hoặc "7 nguyên lý học tập">
---

# Content Studio Skill (Đọc từ SecondBrain → Video & Social)

Đầu vào: **$ARGUMENTS**

Skill này tách riêng hoàn toàn khỏi `SecondBrain`:
- **`SecondBrain`** giữ vai trò duy nhất là kho tri thức `.md` siêu nhẹ + Website + SEO/GEO.
- **`content-studio`** đọc tri thức từ `SecondBrain` để sản xuất **Video ngắn / Series** và **Bài đăng Social** — toàn bộ file MP4/ảnh/âm thanh nằm ở thư mục output ngoài git (`./output/`).

## 1. Đọc tri thức từ `SecondBrain`

Chạy script đọc ghi chú `verified` (hoặc thêm `--include-draft` nếu người dùng muốn dựng thử từ bản nháp):

```bash
python3 skills/content-studio/scripts/read_secondbrain.py \
  --secondbrain "${SECONDBRAIN_DIR:-../SecondBrain}" \
  --query "$ARGUMENTS" \
  --out /tmp/cs_knowledge.json
```

*(Nếu người dùng đưa trực tiếp 1 file `.md` ngoài SecondBrain, dùng `--file /path/to/file.md`.)*

## 2. Viết kịch bản chuỗi Video & bài Social (chạy ngay trong gói sub — 0đ API)

Đọc `/tmp/cs_knowledge.json` và dùng chính AI trong phiên hiện tại (Claude Code / Codex / Gemini CLI) để tạo file `/tmp/cs_script.json` theo cấu trúc:

```json
{
  "topic": "Tên chủ đề",
  "style": "dark_whiteboard",
  "voice": "vi-VN-NamMinhNeural",
  "rate": "+18%",
  "episodes": [
    {
      "episode_num": 1,
      "total_episodes": 2,
      "title_vi": "[Phần 1/2] Tiêu đề ngắn gọn, giật hook",
      "caption_vi": "Caption đăng TikTok / Shorts / Reels kèm nguồn từ SecondBrain",
      "hashtags": ["taichinh", "kienthuc"],
      "segments": [
        {
          "mode": "dark",
          "headline": "Con số gây chú ý",
          "text": "Lời đọc tiếng Việt tự nhiên 2-3 câu (~10-12 giây)...",
          "visual_prompt": "Dark documentary dramatic moody illustration...",
          "svg_points": ["Ý ngắn 1", "Ý ngắn 2"]
        },
        {
          "mode": "whiteboard",
          "headline": "Cơ chế hoạt động",
          "text": "Lời đọc giải thích cơ chế...",
          "visual_prompt": "Whiteboard hand-drawn diagram with black ink and gold arrows...",
          "svg_points": ["Bước 1", "Bước 2", "Bước 3"]
        }
      ]
    }
  ]
}
```

Quy tắc kịch bản:
- **Nếu lượng tri thức nhiều:** Tự tách thành chuỗi nhiều tập ~55–70 giây/tập (6–8 phân cảnh/tập), không cắt cụt ý.
- **Phong cách `dark_whiteboard`:** Mở đầu, số liệu sốc, rủi ro dùng `mode: "dark"`; giải thích cơ chế, so sánh, hướng dẫn dùng `mode: "whiteboard"`.
- **Trung thực với `SecondBrain`:** Chỉ dùng số liệu và dẫn chứng có trong file tri thức; không bịa số; chủ đề tài chính luôn nêu rủi ro, không khuyến nghị đầu tư.

## 3. Dựng video MP4 1080×1920 (khóa 1 giọng Việt duy nhất)

```bash
python3 skills/content-studio/scripts/render_video.py \
  --script /tmp/cs_script.json \
  --image-mode auto \
  --out-dir ./output
```

Các chế độ tạo ảnh (`--image-mode`):
- `svg` (**0đ hoàn toàn**): Xuất khung hình Whiteboard & Dark Documentary 1080×1920 bằng HTML/SVG qua Chrome headless (<1 giây/cảnh, tiếng Việt sắc nét 100%).
- `openai`: Gọi `gpt-image-2` để vẽ tranh nghệ thuật Dark Documentary × Whiteboard (cần `OPENAI_API_KEY`).
- `custom`: Dùng thư mục ảnh PNG bạn tự tạo từ Chrome gói sub ChatGPT Plus / Gemini Pro (`--assets-dir ./scenes`).
- `auto`: Ưu tiên `custom` nếu có, kế đến `openai` nếu có `OPENAI_API_KEY`, mặc định rơi về `svg` (0đ).

## 4. Duyệt & Đăng đa kênh (chỉ đăng khi người dùng xác nhận)

Gửi đường dẫn video `.mp4` + caption cho người dùng xem duyệt. **Tuyệt đối không tự đăng.**
Chỉ khi người dùng gõ xác nhận đăng mới chạy:

```bash
python3 skills/content-studio/scripts/publish_social.py \
  --video ./output/ep01/final_remake_vi.mp4 \
  --title "Tiêu đề video" \
  --caption "Caption + #hashtag" \
  --platforms tiktok,youtube,instagram,facebook \
  --confirm
```
