---
name: social-writer
description: Read verified knowledge from SecondBrain (full note or single atomic block K01/K02) and generate platform-tailored social posts (Facebook, X, Threads, LinkedIn, Short Video Caption) signed by TungDiLac.
---

# Social Writer Skill (`TungDiLac`)

Skill chuyên đọc tri thức đã duyệt (`verified`) từ kho `SecondBrain` và viết bài đăng đa kênh (Facebook, X, Threads, LinkedIn, caption video ngắn). Không dựng video ở skill này.

## Quy tắc chọn Cả bài vs Tách 1 khối (`K01, K02...`)

| Định dạng bài đăng | Cách đọc từ `SecondBrain` | Lý do |
| :--- | :--- | :--- |
| **Bài Facebook / LinkedIn dài** | **Lấy cả bài (Full Note)** | Cần đầy đủ bối cảnh, luận điểm, ví dụ và dẫn chứng. |
| **X (Twitter), Threads, Caption video ngắn** | **Tách 1 khối nguyên tử (`K01`, `K02`...)** | Đánh trúng 1 ý duy nhất, sắc gọn; 1 bài 5 khối tạo ra 5 bài ngắn không bị loãng. |

## Bước 1: Đọc tri thức từ `SecondBrain`

```bash
python3 skills/social-writer/scripts/read_secondbrain.py \
  --secondbrain "${SECONDBRAIN_DIR:-../SecondBrain}" \
  --query price-action \
  --out /tmp/cs_knowledge.json
```

- Mặc định chỉ đọc ghi chú `status: verified` (tuyệt đối không xuất bản tri thức nháp `draft`).
- Chọn đúng slug hoặc tiêu đề. Nếu không có kết quả thì dừng, không lấy bài nhắc tới chủ đề khác. Đọc lại kho trước mỗi lần tạo.
- Chỉ khi được yêu cầu xem nháp: `--include-draft` ở bước đọc và `--preview-draft` ở bước tạo. Bài trending hết hạn cần `--allow-expired` để xem thử. Không đăng bản xem thử.

## Bước 2: Sinh bài viết đa kênh (Grok `XAI_API_KEY`)

```bash
python3 skills/social-writer/scripts/generate_social_posts.py \
  --knowledge /tmp/cs_knowledge.json \
  --format long --out-dir ./output/social/long

python3 skills/social-writer/scripts/generate_social_posts.py \
  --knowledge /tmp/cs_knowledge.json \
  --format short --block K02 --out-dir ./output/social/K02
```

- Luôn giữ chữ ký thương hiệu **`TungDiLac`** (`— TungDiLac` hoặc `#TungDiLac`) ở cuối mọi bài viết và caption.
- Chủ đề tài chính/đầu tư luôn có câu lưu ý miễn trừ trách nhiệm (*"Nội dung chỉ phục vụ mục đích chia sẻ tri thức, không phải khuyến nghị đầu tư."*).
- Xuất ra `social_posts.json` và `social_posts.md` để người dùng duyệt trực tiếp trên Claude Code / Codex.
