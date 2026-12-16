---
name: whiteboard-video
description: Generate hand-drawn whiteboard explainer videos (9:16 short or 16:9 long) with Vietnamese Edge TTS narration from SecondBrain general knowledge topics (psychology, macro, finance concepts, mindset, AI — non-candlestick topics).
---

# Whiteboard Video Skill (`TungDiLac`)

Skill chuyên dựng **video vẽ tay thuyết minh** (Whiteboard Hand-Draw) cho **mọi chủ đề tri thức tổng hợp** trong `SecondBrain` (tâm lý giao dịch, quản lý vốn, vĩ mô, tư duy, AI, kinh doanh — những chủ đề **không dùng biểu đồ nến**).

> Nếu chủ đề là **Phân tích Kỹ thuật biểu đồ nến**, hãy dùng skill riêng `chart-replay`.

## Quy tắc chọn Cả bài vs Tách 1 khối

- **Video ngắn 9:16 (TikTok / Reels / Shorts, 30–60s):** Tách **1 khối nguyên tử (`K01`, `K02`...)** từ `SecondBrain` để truyền đúng 1 ý sắc nét.
- **Video dài 16:9 (YouTube, 2–5 phút):** Lấy **cả bài (Full Note)** để đi trọn mạch tư duy.

## Bước 1: Tạo kịch bản phân cảnh từ tri thức (`Grok`)

```bash
python3 skills/whiteboard-video/scripts/generate_script_grok.py \
  --knowledge /tmp/cs_knowledge.json \
  --format short --block K02 \
  --out /tmp/cs_script.json
```

Đọc lại đúng một bài đã duyệt bằng `read_secondbrain.py --query <slug>` trước khi tạo. Video ngang dùng `--format long` và bỏ `--block`. Không đăng kịch bản `preview_only` hoặc video từ kịch bản đó.

## Bước 2: Dựng video vẽ tay hoàn chỉnh

```bash
python3 skills/whiteboard-video/scripts/render_video.py \
  --script /tmp/cs_script.json \
  --style whiteboard_hand \
  --image-mode auto \
  --out-dir ./output/whiteboard
```

- `--image-mode auto`: Ưu tiên `custom` → `grok` (`XAI_API_KEY`) → `openai` (`OPENAI_API_KEY`) → `svg` (0đ).
- Với video ngang 16:9 dùng OpenAI muốn giảm 50% chi phí mà giữ nét full `1536×1024`, dùng `--batch`.
- Xem chi tiết schema kịch bản tại `references/video-style-and-schema.md`.
