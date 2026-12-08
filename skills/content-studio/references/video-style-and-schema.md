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
- **Phễu Video → Web (điều hướng về `SecondBrain`):** Video ngắn đóng vai trò tóm tắt khung cốt lõi & mở góc nhìn (1 nhịp đọc = 1 sơ đồ kỹ thuật khớp 1-1); chi tiết sâu (vd. cách đọc cột khối lượng phân biệt vùng tích lũy vs phân phối, ví dụ số liệu đầy đủ) giữ ở bài viết trên web `SecondBrain` và gắn CTA rõ cuối video/caption để kéo người xem sang web.

## 3. Phong cách hình ảnh (`--style`) & Chế độ ảnh (`--image-mode`)

- `--style dark_whiteboard`: Xen kẽ nền tối điện ảnh và bảng trắng.
- `--style whiteboard_hand` *(VideoScribe style)*: Nền trắng tinh, bàn tay cầm bút vẽ dần từng nét khớp 1-1 từng nhịp lời đọc, chuyển cảnh mượt tan nền trắng, hỗ trợ cả `--aspect 9:16` và `--aspect 16:9`.
- **Mật độ ảnh chuẩn (bắt buộc cho video dài & ngắn):** Mỗi phân cảnh chỉ dài **8–12 giây (~22–32 từ, đúng 1 ý duy nhất = 1 bức vẽ minh họa khớp 100%)** — không gộp 2–3 ý vào 1 tranh để tránh cảnh bị đứng hình lệch lời đọc.
- `--batch` *(Khuyên dùng cho video ngang 16:9 Full HD & video dài 20–30 phút)*: Gửi lô prompt qua **OpenAI Batch API** (`scripts/batch_images.py`), **giảm 50% chi phí** mà giữ nguyên độ phân giải full `1536×1024` / `1024×1536`.
- `--grid-2x2`: Gọi 1 lần API sinh lưới 2×2 rồi cắt 4 ảnh (nhanh, giảm 4× chi phí; hợp với video dọc/nháp nhanh).
- `--image-mode svg` (**0đ**): HTML/SVG → PNG 1080×1920 qua Chrome headless, tiếng Việt sắc nét 100%.
- `--image-mode grok` *(Mặc định khi có `XAI_API_KEY`)*: `grok-imagine-image` ($0,02/ảnh 1K–2K, dùng chung quỹ tuần gói Grok Plus/Premium) hoặc `--grok-model grok-imagine-image-2.0`.
- `--image-mode openai`: `gpt-image-2` (cần `OPENAI_API_KEY`; thêm `--batch` để giảm 50% giữ full nét `1536×1024`).
- `--image-mode custom`: Thư mục ảnh PNG có sẵn (`--assets-dir ./scenes`).
- `--image-mode auto`: `custom` → `grok` → `openai` → `svg` (0đ).
