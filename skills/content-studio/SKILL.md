---
name: content-studio
description: Đọc tri thức đã duyệt từ kho SecondBrain (ưu tiên INDEX.md, bóc thẳng các khối K01..Kn và kiểm tra hạn dùng valid_until) để viết kịch bản chuỗi video ngắn ~1 phút (Dark Documentary x Whiteboard), lồng tiếng Việt khóa 1 giọng, dựng MP4 1080x1920 và đăng đa kênh khi người dùng duyệt.
argument-hint: <slug hoặc chủ đề trong SecondBrain, vd: "price-action" hoặc "xu-huong-gia">
compatibility: Python 3.10+, ffmpeg, edge-tts; optional Chrome/Chromium for SVG mode and UPLOAD_POST_API_KEY for publishing.
metadata:
  standard: agentskills.io
  version: "2.0"
---

# Content Studio Skill (SecondBrain → Video & Social)

> Quy tắc chi tiết về cấu trúc `/tmp/cs_script.json`, phong cách `dark_whiteboard` và chế độ ảnh nằm tại `references/video-style-and-schema.md`.

## 1. Đọc tri thức từ `SecondBrain` (ưu tiên `INDEX.md`, bóc `K01..Kn`)

```bash
python3 skills/content-studio/scripts/read_secondbrain.py \
  --secondbrain "${SECONDBRAIN_DIR:-../SecondBrain}" \
  --query "$ARGUMENTS" \
  --out /tmp/cs_knowledge.json
```

- Script tự đọc `knowledge/INDEX.md` để định vị nhanh, trích sẵn `core_summary` + danh sách `atomic_blocks` (`K01..Kn`), và gắn cờ `is_expired: true` nếu bài `trending` đã quá hạn `valid_until`.
- Mặc định chỉ lấy bài `verified`; thêm `--include-draft` nếu người dùng muốn dựng thử từ bản nháp trong `_inbox/` (hoặc `--file /path/to/file.md`).

## 2. Viết kịch bản Video & Social (0đ API LLM)

Dùng AI trong phiên hiện tại chuyển `core_summary` + `atomic_blocks` (`K01..Kn`) thành `/tmp/cs_script.json` theo hướng dẫn ở `references/video-style-and-schema.md`. Nếu `is_expired: true`, báo người dùng trước khi dựng.

## 3. Dựng video MP4 (khóa 1 giọng Việt `vi-VN-NamMinhNeural`)

```bash
python3 skills/content-studio/scripts/render_video.py \
  --script /tmp/cs_script.json \
  --style whiteboard_hand \
  --aspect 16:9 \
  --batch \
  --out-dir ./output
```

- `--batch` *(Khuyên dùng cho video dài / Full HD 16:9)*: Gửi toàn bộ prompt qua **OpenAI Batch API** — **giảm 50% chi phí**, giữ nguyên ảnh lẻ full nét `1536×1024` (hoặc `1024×1536`), chuyển cảnh mượt bằng hiệu ứng tan nền trắng.
- `--grid-2x2`: Dùng khi cần lấy nhanh trong vài chục giây (gom 4 cảnh/lần gọi, giảm 4× chi phí; độ phân giải mỗi ô thấp hơn `--batch`).
- Có thể đổi `--image-mode svg` (0đ) hoặc `--image-mode custom --assets-dir ./scenes`.

## 4. Duyệt & Đăng đa kênh (chỉ đăng khi người dùng xác nhận)

Gửi video `.mp4` + caption cho người dùng duyệt. **Tuyệt đối không tự đăng.** Chỉ chạy khi người dùng xác nhận:

```bash
python3 skills/content-studio/scripts/publish_social.py \
  --video ./output/ep01/final_remake_vi.mp4 \
  --title "Tiêu đề video" \
  --caption "Caption + #hashtag" \
  --platforms tiktok,youtube,instagram,facebook \
  --confirm
```
