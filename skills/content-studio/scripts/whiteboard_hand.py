#!/usr/bin/env python3
"""Whiteboard Hand-Draw Animator (VideoScribe / Doodly style).

Takes any clean white-background line-art illustration (PNG/JPG) and produces
a smooth stroke-by-stroke hand-drawing MP4 clip where a cartoon hand holding
a black marker pen traces the actual ink strokes synced to narration duration.
"""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Crisp VideoScribe-style hand holding a black marker pen (tip at exact SVG x=12, y=12)
HAND_SVG = """<!DOCTYPE html>
<html><head><meta charset="UTF-8"><style>
* { margin: 0; padding: 0; }
html, body { width: 520px; height: 520px; background: #00ff00; overflow: hidden; }
</style></head><body>
<svg width="520" height="520" viewBox="0 0 520 520" xmlns="http://www.w3.org/2000/svg">
  <!-- Marker nib (exact tip at 12,12) -->
  <polygon points="12,12 34,22 22,34" fill="#111827"/>
  <!-- Marker cone -->
  <polygon points="22,34 34,22 72,50 50,72" fill="#374151" stroke="#111827" stroke-width="5" stroke-linejoin="round"/>
  <!-- Marker body -->
  <path d="M50,72 L72,50 L318,296 L296,318 Z" fill="#1f2937" stroke="#111827" stroke-width="5" stroke-linejoin="round"/>
  <!-- Marker metallic clip -->
  <path d="M210,188 L295,273 L305,263 L220,178 Z" fill="#6b7280" stroke="#111827" stroke-width="4"/>
  <!-- Back fingers under marker -->
  <path d="M118,162 C98,176 96,204 116,220 L168,260 C186,272 212,262 216,242 L176,184 Z"
        fill="#f2bfa0" stroke="#111827" stroke-width="6" stroke-linejoin="round"/>
  <path d="M138,202 C116,218 118,248 140,264 L196,304 C216,316 242,304 244,282 L198,224 Z"
        fill="#eab391" stroke="#111827" stroke-width="6" stroke-linejoin="round"/>
  <!-- Main hand palm & wrist -->
  <path d="M170,118 C210,96 266,110 314,162 L442,298 C466,324 495,382 518,430 L422,518
           C378,468 336,412 292,374 C236,330 182,300 158,256 C138,220 142,148 170,118 Z"
        fill="#fcd5b8" stroke="#111827" stroke-width="6" stroke-linejoin="round"/>
  <!-- Index finger gripping top of marker -->
  <path d="M84,96 C104,76 146,82 192,118 L244,158 C258,170 250,196 228,194 L168,154 C132,132 104,126 84,96 Z"
        fill="#fcd5b8" stroke="#111827" stroke-width="6" stroke-linejoin="round"/>
  <!-- Thumb wrapping over marker -->
  <path d="M108,154 C126,136 164,142 198,176 C222,200 220,232 194,242 C164,252 126,228 104,194 C94,178 96,164 108,154 Z"
        fill="#f7c8a6" stroke="#111827" stroke-width="6" stroke-linejoin="round"/>
  <!-- Thumb nail -->
  <path d="M110,164 C120,154 136,158 144,170 C138,180 124,186 112,178 Z"
        fill="#fde8d8" stroke="#111827" stroke-width="3.5"/>
  <!-- Subtle palm crease -->
  <path d="M236,246 C262,262 288,288 308,322" fill="none" stroke="#d49b79" stroke-width="5" stroke-linecap="round"/>
</svg>
</body></html>
"""


def ensure_hand_sprite(cache_path: Path) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    """Load the studio-quality RGBA hand-holding-marker sprite (or fall back to SVG render).

    Returns (hand_bgr, hand_alpha_float_0_1, (tip_x, tip_y)).
    """
    bundled_png = Path(__file__).resolve().parent.parent / "assets" / "hand_marker.png"
    bundled_meta = Path(__file__).resolve().parent.parent / "assets" / "hand_marker.json"
    if bundled_png.exists():
        import json

        rgba = cv2.imread(str(bundled_png), cv2.IMREAD_UNCHANGED)
        hand_bgr = rgba[:, :, :3].copy()
        hand_alpha = (rgba[:, :, 3].astype(np.float32) / 255.0)[:, :, None]
        tip = (0, 0)
        if bundled_meta.exists():
            m = json.loads(bundled_meta.read_text(encoding="utf-8"))
            tip = (int(m.get("tip_x", 0)), int(m.get("tip_y", 0)))
        return hand_bgr, hand_alpha, tip

    if not cache_path.exists():
        chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
        if not chrome:
            raise RuntimeError("Chrome/Chromium required to render hand sprite.")
        tmp_html = cache_path.with_suffix(".html")
        tmp_raw = cache_path.with_suffix(".raw.png")
        tmp_html.write_text(HAND_SVG, encoding="utf-8")
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--window-size=520,520",
                "--hide-scrollbars",
                f"--screenshot={tmp_raw}",
                tmp_html.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
        img = cv2.imread(str(tmp_raw), cv2.IMREAD_COLOR)
        b, g, r = cv2.split(img)
        is_bg = (g > 200) & (r < 90) & (b < 90)
        alpha = np.where(is_bg, 0, 255).astype(np.uint8)
        alpha = cv2.GaussianBlur(alpha, (3, 3), 0)
        g_clean = np.where((alpha < 240) & (g > r) & (g > b), np.minimum(g, np.maximum(r, b)), g)
        rgba = cv2.merge([b, g_clean, r, alpha])
        cv2.imwrite(str(cache_path), rgba)
        tmp_html.unlink(missing_ok=True)
        tmp_raw.unlink(missing_ok=True)

    rgba = cv2.imread(str(cache_path), cv2.IMREAD_UNCHANGED)
    hand_bgr = rgba[:, :, :3].copy()
    hand_alpha = (rgba[:, :, 3].astype(np.float32) / 255.0)[:, :, None]
    return hand_bgr, hand_alpha, (12, 12)


def _find_vietnamese_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/tahomabd.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _compose_whiteboard_canvas(
    sketch_path: Path,
    headline: str,
    step_badge: str,
    width: int,
    height: int,
    key_points: list[str] | None = None,
) -> np.ndarray:
    """Place the cleaned white-background sketch + crisp Vietnamese header & key callouts onto a pure white canvas."""
    canvas = np.full((height, width, 3), 255, dtype=np.uint8)
    portrait = height > width

    raw = cv2.imread(str(sketch_path), cv2.IMREAD_COLOR)
    if raw is None:
        raise RuntimeError(f"Cannot read sketch image: {sketch_path}")

    # Clean off-white paper noise to pure #FFFFFF while keeping black ink & green/red accents crisp
    hsv = cv2.cvtColor(raw, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
    near_white = (gray > 230) & (hsv[:, :, 1] < 28)
    raw[near_white] = (255, 255, 255)

    # Fit sketch cleanly inside safe area (room for header at top, optional key note + subtitles at bottom)
    has_pts = bool(key_points)
    top_margin = int(height * (0.185 if portrait else 0.145))
    bottom_margin = int(height * ((0.27 if has_pts else 0.21) if portrait else 0.16))
    side_margin = int(width * 0.055)
    avail_w = width - 2 * side_margin
    avail_h = height - top_margin - bottom_margin

    sh, sw = raw.shape[:2]
    scale = min(avail_w / sw, avail_h / sh)
    nw, nh = int(sw * scale), int(sh * scale)
    interp = cv2.INTER_LANCZOS4 if scale > 1.0 else cv2.INTER_AREA
    resized = cv2.resize(raw, (nw, nh), interpolation=interp)

    # Crisp unsharp mask on ink strokes so line-art stays razor sharp even when scaled up
    if scale > 1.0:
        blur = cv2.GaussianBlur(resized, (0, 0), sigmaX=1.1)
        resized = cv2.addWeighted(resized, 1.45, blur, -0.45, 0)
        hsv2 = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)
        gray2 = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        resized[(gray2 > 235) & (hsv2[:, :, 1] < 24)] = (255, 255, 255)

    x0 = (width - nw) // 2
    y0 = top_margin + (avail_h - nh) // 2
    canvas[y0 : y0 + nh, x0 : x0 + nw] = resized

    pil_img = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_img)

    badge_font = _find_vietnamese_font(28 if portrait else 22)
    title_font = _find_vietnamese_font(50 if portrait else 42)
    note_font = _find_vietnamese_font(30 if portrait else 24)

    if step_badge:
        bx, by = side_margin, int(height * (0.048 if portrait else 0.036))
        bbox = draw.textbbox((0, 0), step_badge, font=badge_font)
        bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.rounded_rectangle([bx, by, bx + bw + 36, by + bh + 18], radius=999, fill=(17, 24, 39))
        draw.text((bx + 18, by + 7), step_badge, font=badge_font, fill=(255, 255, 255))

    if headline:
        hx, hy = side_margin, int(height * (0.092 if portrait else 0.092))
        words = headline.split()
        lines: list[str] = []
        cur = ""
        for w in words:
            test = (cur + " " + w).strip()
            if draw.textlength(test, font=title_font) <= avail_w:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)

        cy = hy
        for line in lines[:2]:
            draw.text((hx, cy), line, font=title_font, fill=(15, 23, 42))
            cy += int((50 if portrait else 42) * 1.18)
        draw.line([(hx, cy + 5), (min(hx + 280, width - side_margin), cy + 5)], fill=(220, 38, 38), width=6)

    # Crisp Vietnamese key callout box directly under the sketch (above subtitle safe zone)
    if key_points and portrait:
        max_text_w = (width - 2 * side_margin) - 48
        wrapped_lines: list[str] = []
        for pt in key_points[:2]:
            words = f"• {pt}".split()
            cur = ""
            for w in words:
                test = (cur + " " + w).strip()
                if draw.textlength(test, font=note_font) <= max_text_w:
                    cur = test
                else:
                    if cur:
                        wrapped_lines.append(cur)
                    cur = "  " + w
            if cur:
                wrapped_lines.append(cur)

        # Auto-shrink font slightly if wrapping exceeds 3 lines so it always fits cleanly inside box
        if len(wrapped_lines) > 3:
            note_font = _find_vietnamese_font(25)
            wrapped_lines = []
            for pt in key_points[:2]:
                words = f"• {pt}".split()
                cur = ""
                for w in words:
                    test = (cur + " " + w).strip()
                    if draw.textlength(test, font=note_font) <= max_text_w:
                        cur = test
                    else:
                        if cur:
                            wrapped_lines.append(cur)
                        cur = "  " + w
                if cur:
                    wrapped_lines.append(cur)

        line_h = 38 if len(wrapped_lines) >= 3 else 46
        box_h = max(130, len(wrapped_lines[:4]) * line_h + 36)
        box_y = int(height * 0.745)
        draw.rounded_rectangle(
            [side_margin, box_y, width - side_margin, box_y + box_h],
            radius=18,
            fill=(248, 250, 252),
            outline=(15, 23, 42),
            width=4,
        )
        py = box_y + 18
        for line in wrapped_lines[:4]:
            draw.text((side_margin + 24, py), line, font=note_font, fill=(15, 23, 42))
            py += line_h

    return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)


def _extract_stroke_sequence(canvas_bgr: np.ndarray, tile: int = 18) -> list[tuple[int, int, np.ndarray]]:
    """Order ink strokes naturally by connected region (top-to-bottom, left-to-right),
    then trace each region along a continuous nearest-neighbor tile path."""
    gray = cv2.cvtColor(canvas_bgr, cv2.COLOR_BGR2GRAY)
    ink = (gray < 238).astype(np.uint8)

    # Dilate slightly to group nearby lines into cohesive visual elements (icons, arrows, boxes)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    grouped = cv2.dilate(ink, kernel, iterations=2)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(grouped, connectivity=8)

    # Sort visual elements top-to-bottom in bands, then left-to-right
    h, w = gray.shape
    band_h = max(120, h // 6)
    components = []
    for lbl in range(1, num_labels):
        area = stats[lbl, cv2.CC_STAT_AREA]
        if area < 40:
            continue
        x, y, cw, ch = stats[lbl, cv2.CC_STAT_LEFT], stats[lbl, cv2.CC_STAT_TOP], stats[lbl, cv2.CC_STAT_WIDTH], stats[lbl, cv2.CC_STAT_HEIGHT]
        components.append((y // band_h, x, y, lbl))
    components.sort()

    # Build ordered drawing tiles across all components
    steps: list[tuple[int, int, np.ndarray]] = []
    for _, _, _, lbl in components:
        comp_ink = (labels == lbl) & (ink > 0)
        ys, xs = np.where(comp_ink)
        if len(xs) == 0:
            continue
        # Quantize into grid tiles of size `tile x tile`
        ty_min, ty_max = int(ys.min()) // tile, int(ys.max()) // tile
        tx_min, tx_max = int(xs.min()) // tile, int(xs.max()) // tile
        tiles: list[tuple[int, int]] = []
        for gy in range(ty_min, ty_max + 1):
            y1, y2 = gy * tile, min(h, (gy + 1) * tile)
            for gx in range(tx_min, tx_max + 1):
                x1, x2 = gx * tile, min(w, (gx + 1) * tile)
                if np.any(comp_ink[y1:y2, x1:x2]):
                    tiles.append((gx, gy))

        if not tiles:
            continue
        # Nearest-neighbor path within the component starting from top-leftmost tile
        tiles.sort(key=lambda t: (t[1], t[0]))
        ordered: list[tuple[int, int]] = [tiles.pop(0)]
        remaining = set(tiles)
        while remaining:
            cx, cy = ordered[-1]
            nxt = min(remaining, key=lambda t: (t[0] - cx) ** 2 + (t[1] - cy) ** 2)
            ordered.append(nxt)
            remaining.remove(nxt)

        for gx, gy in ordered:
            x1, y1 = gx * tile, gy * tile
            x2, y2 = min(w, x1 + tile), min(h, y1 + tile)
            steps.append((x1 + (x2 - x1) // 2, y1 + (y2 - y1) // 2, np.array([x1, y1, x2, y2], dtype=np.int32)))

    return steps


def _overlay_hand(frame: np.ndarray, hand_bgr: np.ndarray, hand_alpha: np.ndarray, tip_x: int, tip_y: int, sprite_tip: tuple[int, int]) -> None:
    """Alpha-blend the cartoon hand onto `frame` so the marker tip lands at (tip_x, tip_y)."""
    fh, fw = frame.shape[:2]
    hh, hw = hand_bgr.shape[:2]
    x0 = tip_x - sprite_tip[0]
    y0 = tip_y - sprite_tip[1]

    fx1, fy1 = max(0, x0), max(0, y0)
    fx2, fy2 = min(fw, x0 + hw), min(fh, y0 + hh)
    if fx1 >= fx2 or fy1 >= fy2:
        return

    sx1, sy1 = fx1 - x0, fy1 - y0
    sx2, sy2 = sx1 + (fx2 - fx1), sy1 + (fy2 - fy1)

    roi = frame[fy1:fy2, fx1:fx2].astype(np.float32)
    h_crop = hand_bgr[sy1:sy2, sx1:sx2].astype(np.float32)
    a_crop = hand_alpha[sy1:sy2, sx1:sx2]
    blended = h_crop * a_crop + roi * (1.0 - a_crop)
    frame[fy1:fy2, fx1:fx2] = blended.astype(np.uint8)


def render_whiteboard_hand_clip(
    sketch_path: Path,
    out_mp4: Path,
    duration: float,
    headline: str = "",
    step_badge: str = "",
    key_points: list[str] | None = None,
    width: int = 1080,
    height: int = 1920,
    fps: int = 24,
    hand_cache: Path | None = None,
) -> Path:
    """Render a single whiteboard hand-draw MP4 clip synced to `duration` seconds."""
    hand_path = hand_cache or (out_mp4.parent / "_hand_sprite.png")
    hand_bgr, hand_alpha, sprite_tip = ensure_hand_sprite(hand_path)

    # Scale hand proportionally to canvas width
    scale = (width * (0.56 if height > width else 0.36)) / hand_bgr.shape[1]
    nh_w = max(140, int(hand_bgr.shape[1] * scale))
    nh_h = max(140, int(hand_bgr.shape[0] * scale))
    hand_bgr = cv2.resize(hand_bgr, (nh_w, nh_h), interpolation=cv2.INTER_AREA)
    hand_alpha = cv2.resize(hand_alpha[:, :, 0], (nh_w, nh_h), interpolation=cv2.INTER_AREA)[:, :, None]
    sprite_tip = (int(sprite_tip[0] * scale), int(sprite_tip[1] * scale))

    target = _compose_whiteboard_canvas(sketch_path, headline, step_badge, width, height, key_points=key_points)
    steps = _extract_stroke_sequence(target, tile=14)

    total_frames = max(12, int(round(duration * fps)))
    draw_frames = max(6, int(round(total_frames * 0.84)))

    # Pipe raw BGR frames directly to ffmpeg
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None

    revealed = np.full((height, width, 3), 255, dtype=np.uint8)
    white_bg = np.full((height, width, 3), 255, dtype=np.uint8)
    fade_in_frames = max(1, int(round(fps * 0.16)))
    fade_out_frames = max(1, int(round(fps * 0.24)))
    n_steps = len(steps)
    drawn_idx = 0
    smooth_x = float(steps[0][0]) if steps else width * 0.5
    smooth_y = float(steps[0][1]) if steps else height * 0.5

    for f in range(total_frames):
        if f < draw_frames and n_steps > 0:
            # Smooth ease-in-out progress
            t = (f + 1) / draw_frames
            target_idx = min(n_steps, int(round(t * n_steps)))
            last_x, last_y = smooth_x, smooth_y
            while drawn_idx < target_idx:
                cx, cy, box = steps[drawn_idx]
                x1, y1, x2, y2 = box
                revealed[y1:y2, x1:x2] = target[y1:y2, x1:x2]
                last_x, last_y = float(cx), float(cy)
                drawn_idx += 1

            # Smooth hand motion with tiny natural pen wiggle
            smooth_x = smooth_x * 0.45 + last_x * 0.55 + math.sin(f * 1.7) * 2.5
            smooth_y = smooth_y * 0.45 + last_y * 0.55 + math.cos(f * 2.1) * 2.5

            frame = revealed.copy()
            _overlay_hand(frame, hand_bgr, hand_alpha, int(smooth_x), int(smooth_y), sprite_tip)
        else:
            # Reveal any remaining pixels & smoothly slide hand off bottom-right
            if drawn_idx < n_steps:
                revealed[:, :] = target
                drawn_idx = n_steps
            frame = revealed.copy()
            out_t = (f - draw_frames) / max(1, total_frames - draw_frames)
            if out_t < 0.35:
                ease = out_t / 0.35
                exit_x = int(smooth_x + (width - smooth_x + 120) * ease)
                exit_y = int(smooth_y + (height - smooth_y + 120) * ease)
                _overlay_hand(frame, hand_bgr, hand_alpha, exit_x, exit_y, sprite_tip)

        # Smooth whiteboard dissolve in from white & out to white between scenes (zero audio drift)
        if f < fade_in_frames:
            alpha = (f + 1) / fade_in_frames
            frame = cv2.addWeighted(frame, alpha, white_bg, 1.0 - alpha, 0)
        elif f >= total_frames - fade_out_frames:
            rem = total_frames - f
            alpha = max(0.0, rem / fade_out_frames)
            frame = cv2.addWeighted(frame, alpha, white_bg, 1.0 - alpha, 0)

        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {rc} for {out_mp4}")
    return out_mp4
