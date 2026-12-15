---
name: content-studio
description: Đọc tri thức đã duyệt từ kho SecondBrain (ưu tiên INDEX.md, bóc K01..Kn, kiểm tra valid_until) để sản xuất trọn bộ nội dung đa kênh bằng Grok (mặc định): bài viết social (Facebook, X, Threads, LinkedIn), video Whiteboard Hand-Draw 9:16/16:9 (lồng tiếng Việt Edge TTS), gửi duyệt và auto-post đa nền tảng có khóa --confirm.
argument-hint: <slug hoặc chủ đề trong SecondBrain, vd: "price-action" hoặc "xu-huong-gia">
compatibility: Python 3.10+, ffmpeg, edge-tts, opencv-python-headless, pillow, requests; XAI_API_KEY (Grok mặc định) hoặc OPENAI_API_KEY, và UPLOAD_POST_API_KEY khi đăng social.
metadata:
  standard: agentskills.io
  version: "3.0"
---

# Content Studio Skill v3 (SecondBrain → Grok → Bài viết Social & Video → Auto-Post)

> Quy tắc chi tiết về cấu trúc kịch bản, phong cách `whiteboard_hand` (8–12s/cảnh, phễu Video/Social → Web) và chế độ ảnh nằm tại `references/video-style-and-schema.md`.

## 1. Đọc tri thức đã duyệt từ `SecondBrain`

```bash
python3 skills/content-studio/scripts/read_secondbrain.py \
  --secondbrain "${SECONDBRAIN_DIR:-../SecondBrain}" \
  --query "$ARGUMENTS" \
  --out /tmp/cs_knowledge.json
```

- Tự ưu tiên `knowledge/INDEX.md`, bóc `core_summary` + `atomic_blocks` (`K01..Kn`), cảnh báo nếu bài `trending` quá hạn `valid_until`.

## 2. Tạo trọn bộ Bài viết Social đa kênh (Facebook, X, Threads, LinkedIn, Caption Video)

```bash
python3 skills/content-studio/scripts/generate_social_posts.py \
  --knowledge /tmp/cs_knowledge.json \
  --out-dir ./output/social
```

- Xuất đồng thời `social_posts.md` (dễ đọc duyệt) và `social_posts.json` (để auto-post tự lấy đúng bài cho từng nền tảng), bám 100% số liệu nguồn và gắn CTA về web `SecondBrain`.

## 3. Viết kịch bản & Dựng Video Whiteboard Hand-Draw (Grok mặc định)

```bash
# 3a. Grok viết kịch bản chuẩn 8-12s/cảnh (short 9:16 hoặc long 16:9)
python3 skills/content-studio/scripts/generate_script_grok.py \
  --knowledge /tmp/cs_knowledge.json \
  --format short \
  --out /tmp/cs_script.json

# 3b. Dựng video MP4 (tự ưu tiên ảnh Grok grok-imagine-image $0.02/ảnh 2K nếu có XAI_API_KEY)
python3 skills/content-studio/scripts/render_video.py \
  --script /tmp/cs_script.json \
  --style whiteboard_hand \
  --aspect 9:16 \
  --image-mode auto \
  --out-dir ./output
```

- `--image-mode auto`: Tự chọn theo thứ tự `custom` → `grok` (`XAI_API_KEY`, mặc định) → `openai` (`OPENAI_API_KEY`) → `svg` (0đ).
- Nếu dùng OpenAI cho video dài 16:9 muốn giảm 50% chi phí mà giữ full nét `1536×1024`, dùng `--batch`.
- **Chế độ Chart Replay trên engine biểu đồ TradingView thật (`Lightweight Charts`, không giọng AI, an toàn trước đợt quét AI voice của YouTube):**
  - Dữ liệu nến thật: `BTCUSDT` / `ETHUSDT` / `SOLUSDT` từ Binance public OHLCV; `XAUUSD` dùng proxy vàng tương lai COMEX `GC=F` qua Yahoo Finance (không cần đăng nhập/cào trang TradingView).
  - Giao diện (`--theme`): `tradingview_light` (mặc định) hoặc `dark_neon`. Khung giờ (`--interval`): `auto` (mặc định), `1d`, `4h`, `1h`, `15m`, `5m` — tự động hạ xuống khung nhỏ hơn nếu khung hiện tại không đủ `>= 65` cây nến rõ cấu trúc. Hỗ trợ truyền trực tiếp `--start-date` & `--end-date` (`DD/MM/YYYY` hoặc `YYYY-MM-DD`) và `--anchors-json` (khớp chính xác 100% đường trendline, đường cổ `neckline` và nhãn sự kiện `event_labels` như `L.SHOULDER / HEAD / R.SHOULDER / RETEST` theo ảnh tham khảo người dùng gửi, không cần quay Bandicam — xem mẫu `skills/content-studio/examples/btc_2024_ihs_flag_anchors.json`).
  - **Nguyên tắc thiết kế & phân cấp Chính/Phụ theo từng pha video (bắt buộc):**
    1. **Chữ ký thương hiệu thống nhất:** Dùng `TungDiLac` (`@TungDiLac` / `#TungDiLac`) cho watermark chìm dưới chart, chân video, thẻ kiến thức và cuối mọi bài đăng social (không để watermark `SecondBrain` lên sản phẩm xuất bản).
    2. **Phân cấp nét vẽ (Chính vs Phụ):** Đường bối cảnh/phụ (*cán cờ, zig-zag, biên kênh Flag*) dùng nét mảnh `2px` và nền kênh cực dịu (`~10–11%` opacity) để **tuyệt đối không che nến hoặc đường phá vỡ**; đường kích hoạt chính (*Neckline Vai Đầu Vai, điểm Entry, đường Target*) vẽ sắc nét nổi bật trên cùng (`3px` màu tương phản).
    3. **Nhịp chậm & chuyển tiếp mượt:** Nối từng đoạn nét bằng smoothstep easing + camera bám mượt có giảm chấn (không giật nhảy đột ngột) để người xem kịp quan sát từng đỉnh/đáy và cấu trúc.
    4. **Nổi bật đúng yếu tố ở từng pha:** Pha vẽ (nổi nét đang vẽ + nhãn đỉnh/đáy) → Pha toàn cảnh (zoom-out 100%, nổi `Neckline` + `Entry/SL/Target`) → Pha thẻ kiến thức popup (trình bày rõ **cả 2 mô hình** nếu chart có hợp lưu, kèm sơ đồ minh họa) → Pha Breakout (làm mờ toàn bộ nét vẽ cũ xuống ~18%, chỉ giữ sắc nét nến đang chạy & đường `TARGET`).
  - Camera 4 nhịp tự động: bám sát nét vẽ trong khung (0–9.6s) → zoom-out toàn cảnh 100% (9.6–21s) → làm mờ khung kênh/trendline xuống 18% & zoom cận ~2.5× kèm nghiêng 3D bám theo từng cây nến chạy Breakout lên Target (21–30s).
  - Chế độ **Chart mô phỏng siêu thực theo tri thức SecondBrain (`--pattern wyckoff_accumulation`)**: khi chưa có sẵn chart lịch sử mẫu đẹp, script sinh nến OHLCV mô phỏng (có râu nến, nhịp hồi, khối lượng đỉnh/cạn kiệt theo từng pha) và dựng trực tiếp trên cùng engine TradingView thật (đủ sự kiện `PS → SC → AR → ST → SPRING! → SOS → LPS` + thẻ `SecondBrain` + nhạc drop).
  - Nhạc nền tự khớp nhịp bass drop (`--music`) & **Hiệu ứng âm thanh SFX từng điểm** (bật mặc định, tắt qua `--no-sfx`): hỗ trợ 2 preset nhạc remix trending thị trường VN (`vn_tai_sinh` — *Tái Sinh Remix TikTok*, `vn_cat_doi` — *Cắt Đôi Nỗi Sầu Remix*) và 5 preset quốc tế (`mortals_funk`, `memory_reboot`, `metamorphosis`, `cyberpunk`, `dangerous_phonk`), file MP3/WAV cục bộ, hoặc bất kỳ link TikTok/SoundCloud nào — tự dò điểm bass drop khớp đúng giây `16s` phá vỡ và tự trộn SFX đúng từng điểm chạm (pop từng đỉnh/đáy đường kẻ, whoosh kẻ kênh/lật thẻ, ping khóa lệnh Entry, boom phá vỡ Breakout, chime chiến thắng khi chạm Target).
  ```bash
  python3 skills/content-studio/scripts/chart_replay.py \
    --symbol BTCUSDT \
    --interval 1d \
    --start-date 25/01/2024 \
    --end-date 21/11/2024 \
    --anchors-json skills/content-studio/examples/btc_2024_ihs_flag_anchors.json \
    --theme dark_neon \
    --music vn_tai_sinh \
    --out ./output/chart_replay_9x16.mp4
  ```

- **Chế độ hậu kỳ trực tiếp video bạn tự quay trên TradingView (`enhance_chart_video.py`):**
  - Nhận file MP4 quay chart TradingView (tốt nhất là bản thô chưa dính hiệu ứng cũ) → nâng lên Full HD `1080×1920`, thêm **neon bloom làm nổi nến, zoom + nghiêng 3D theo nhịp, chromatic aberration + hạt pháo sáng lúc breakout, khung header + nhân vật biểu cảm 4 trạng thái + CTA `SecondBrain`**.
  ```bash
  python3 skills/content-studio/scripts/enhance_chart_video.py \
    --input ./raw_tradingview.mp4 \
    --title "CỜ ĐUÔI NHEO TĂNG • BTC" \
    --subtitle "TRADINGVIEW REPLAY • BULLISH PENNANT" \
    --drop-time 16.5 \
    --out ./output/enhanced_9x16.mp4
  ```

## 4. Gửi duyệt & Auto-Post đa nền tảng (Bắt buộc có xác nhận người dùng)

1. Gửi bản nháp (`social_posts.md` + `final_remake_vi.mp4`) trong chat hoặc qua Telegram (`notify_telegram.py`) để người dùng duyệt.
2. **Tuyệt đối không tự đăng.** Không có `--confirm` thì script chỉ chạy ở chế độ xem trước (`DRY_RUN`). Chỉ thêm `--confirm` sau khi người dùng xác nhận rõ nền tảng:

```bash
# Đăng bài viết chữ đa kênh (Facebook, X, Threads, LinkedIn)
python3 skills/content-studio/scripts/publish_social.py \
  --type text \
  --from-json ./output/social/social_posts.json \
  --platforms facebook,x,threads,linkedin \
  --confirm

# Đăng bài viết kèm ảnh sơ đồ Whiteboard
python3 skills/content-studio/scripts/publish_social.py \
  --type photo \
  --from-json ./output/social/social_posts.json \
  --photos ./output/ep01/scene_00.png \
  --platforms facebook,instagram,x,threads,linkedin \
  --confirm

# Đăng video MP4 lên TikTok, YouTube, Instagram, Facebook
python3 skills/content-studio/scripts/publish_social.py \
  --type video \
  --video ./output/ep01/final_remake_vi.mp4 \
  --from-json ./output/social/social_posts.json \
  --platforms tiktok,youtube,instagram,facebook \
  --confirm
```
