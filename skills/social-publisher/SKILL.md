---
name: social-publisher
description: Optional approval-gated publishing skill for sending drafts to Telegram and auto-posting text, images, or videos to multi-platform social channels via Upload-Post. NEVER publishes without explicit --confirm from the user.
---

# Social Publisher Skill (Khóa duyệt `--confirm`)

Skill độc lập chỉ dùng **khi người dùng sẵn sàng đăng bài / gửi duyệt Telegram**.

## Quy tắc an toàn bắt buộc
- **Tuyệt đối không tự đăng.** Nếu không truyền `--confirm`, `publish_social.py` chỉ chạy ở chế độ xem trước (`DRY_RUN`).
- Chỉ thêm `--confirm` sau khi người dùng đã xem bản nháp và xác nhận rõ nền tảng cần đăng.

## Lệnh mẫu

```bash
# Xem trước (DRY_RUN — an toàn, không đăng thật):
python3 skills/social-publisher/scripts/publish_social.py \
  --type video \
  --video ./output/btc_ihs_flag_9x16.mp4 \
  --title "BTC/USDT • Vai Đầu Vai Ngược + Cờ Tăng" \
  --platforms tiktok,youtube,instagram

# Đăng thật (chỉ chạy sau khi người dùng duyệt rõ):
python3 skills/social-publisher/scripts/publish_social.py \
  --type video \
  --video ./output/btc_ihs_flag_9x16.mp4 \
  --title "BTC/USDT • Vai Đầu Vai Ngược + Cờ Tăng" \
  --platforms tiktok,youtube,instagram \
  --confirm
```
