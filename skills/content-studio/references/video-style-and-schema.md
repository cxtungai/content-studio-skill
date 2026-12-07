# Phong cách & Quy tắc sản xuất Video (`dark_whiteboard`)

Tài liệu tham chiếu tầng 3 của `content-studio-skill`.

## 1. Cấu trúc `/tmp/cs_script.json`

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

## 2. Quy tắc chuyển từ Tri thức nguyên tử (`K01..Kn`) sang Video

- **Hook (cảnh 1, `mode: "dark"`):** Bóc trực tiếp từ `## 1. Tóm tắt cốt lõi` hoặc con số/rủi ro mạnh nhất.
- **Thân bài (`K01..Kn`):** Mỗi khối `### K0x · <mệnh đề>` trong `SecondBrain` chuyển thành **1 phân cảnh** (`mode: "whiteboard"` cho cơ chế/khung phân tích; `mode: "dark"` cho cảnh báo/rủi ro/số liệu sốc).
- **Chuỗi nhiều tập:** Nếu có từ 6 khối `K0x` trở lên, tách thành chuỗi ~55–70 giây/tập (5–7 cảnh/tập), không cắt cụt ý.
- **Kiểm tra độ tươi (`valid_until`):** Nếu bài `trending` bị đánh dấu `is_expired: true` trong JSON đọc từ `read_secondbrain.py`, **bắt buộc cảnh báo người dùng** trước khi dựng video.
- **Trung thực nguồn:** Chỉ dùng số liệu có trong ghi chú `SecondBrain`; chủ đề tài chính luôn giữ lưu ý rủi ro, không khuyến nghị đầu tư.

## 3. Chế độ ảnh (`--image-mode`)

- `svg` (**0đ**): HTML/SVG → PNG 1080×1920 qua Chrome headless, tiếng Việt sắc nét 100%.
- `openai`: `gpt-image-2` (cần `OPENAI_API_KEY`).
- `custom`: Thư mục ảnh PNG tự tạo từ gói sub ChatGPT Plus / Gemini Pro (`--assets-dir ./scenes`).
- `auto`: `custom` → `openai` (nếu có key) → `svg` (0đ).
