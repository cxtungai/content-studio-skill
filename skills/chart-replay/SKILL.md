---
name: chart-replay
description: Dedicated Technical Analysis candlestick chart video skill (9:16 TradingView Lightweight Charts, real Binance/Yahoo OHLCV or simulated SecondBrain patterns, anti-drift pivot preview, VN trending music, point-synced SFX, glowing stylus pen, TungDiLac branding). Use ONLY for candlestick chart analysis.
---

# Chart Replay Skill — Phân tích Kỹ thuật Biểu đồ Nến (`TungDiLac`)

Skill **chuyên biệt chỉ dùng cho Phân tích Kỹ thuật biểu đồ nến** (0đ chi phí API, không giọng AI). Không dùng skill này cho bài tri thức tổng hợp không có biểu đồ giá.

## Quy tắc chống kẻ lệch Trendline (BẮT BUỘC 3 BƯỚC)

Tuyệt đối **không render video ngay** khi chưa kiểm chứng đường kẻ:

### Bước 1: Lấy đúng ngày/giá các đỉnh đáy thực (`--dump-pivots`)
Khi người dùng gửi thông số (`mã | khung | từ ngày - đến ngày | mô hình`) hoặc kèm 1 ảnh TradingView mẫu:
```bash
python3 skills/chart-replay/scripts/chart_replay.py \
  --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 \
  --dump-pivots
```
Đối chiếu bảng đỉnh/đáy OHLCV thật với ảnh mẫu để chốt chính xác ngày và giá vào file `anchors.json` (xem mẫu `examples/btc_2024_ihs_flag_anchors.json`).

### Bước 2: Xuất ảnh tĩnh kiểm tra đường kẻ trong ~2 giây (`--preview-png`)
```bash
python3 skills/chart-replay/scripts/chart_replay.py \
  --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 \
  --anchors-json skills/chart-replay/examples/btc_2024_ihs_flag_anchors.json \
  --theme dark_neon --preview-png /tmp/preview_trendlines.png
```
Mở xem ảnh `/tmp/preview_trendlines.png` để kiểm tra `Flag Resistance`, `Flag Support`, `NECKLINE (H&S)`, `Entry / SL / Target` đã khớp chính xác đỉnh/đáy chưa. Nếu lệch → chỉnh `anchors.json` rồi chạy lại `--preview-png` (mất 2 giây) đến khi chuẩn 100%.

### Bước 3: Xuất video 9:16 hoàn chỉnh (`30s` • Full HD)
```bash
python3 skills/chart-replay/scripts/chart_replay.py \
  --symbol BTCUSDT --interval 1d --start-date 25/01/2024 --end-date 21/11/2024 \
  --anchors-json skills/chart-replay/examples/btc_2024_ihs_flag_anchors.json \
  --title "BTC/USDT (1D) • VAI ĐẦU VAI NGƯỢC + CỜ TĂNG" \
  --theme dark_neon --music vn_tai_sinh \
  --out ./output/btc_ihs_flag_9x16.mp4
```

## Chế độ Chart mô phỏng 0đ theo tri thức SecondBrain
Khi chưa có chart thật đẹp, dựng chart mô phỏng trên cùng engine TradingView thật:
```bash
python3 skills/chart-replay/scripts/chart_replay.py \
  --pattern wyckoff_accumulation --theme dark_neon --music vn_cat_doi \
  --out ./output/wyckoff_9x16.mp4
```

## Nguyên tắc thiết kế bắt buộc (`TungDiLac`)
1. **Thương hiệu:** Watermark chìm dưới chart, chân video và thẻ kiến thức luôn dùng **`TungDiLac`** (`@TungDiLac`).
2. **Phân cấp Chính/Phụ theo từng pha:**
   - Đường phụ/bối cảnh (*zig-zag, biên cờ Flag*): nét mảnh `2px`, nền kênh cực dịu (`11%`) để không che nến hay đường phá vỡ.
   - Đường chính (*Neckline, Entry, Target*): nổi bật rõ ràng trên cùng (`3px` màu tương phản).
   - Pha vẽ dùng **icon cây bút phát sáng**; pha Breakout làm mờ đường cũ xuống `18%` và zoom cận bám nến chạy thật.
3. **Thẻ kiến thức popup:** Khi chart có 2 mô hình kết hợp, truyền `card_sections` trong `anchors.json` để giải thích rõ cả 2 mô hình kèm sơ đồ minh họa.
4. **Nhạc & SFX:** Ưu tiên nhạc trending VN (`vn_tai_sinh`, `vn_cat_doi`) tự khớp bass drop giây `21s` + SFX từng điểm chạm (tắt SFX bằng `--no-sfx`).
5. **Hậu kỳ clip TradingView quay tay (nếu có):** Dùng `scripts/enhance_chart_video.py`.
