#!/usr/bin/env python3
"""Post-produce raw or edited TradingView screen recordings with @easy.trading_-style effects:
- Full HD 1080x1920 upscale + candle neon bloom & sharpening
- Dynamic camera zoom + 3D perspective tilt + breakout punch-shake
- RGB chromatic aberration + glowing neon frame + particle bursts on key beats
- Top glass header + bottom expressive 4-state trader character synced to video phases
- Optional SecondBrain knowledge card overlay & copyright-free bass-drop electronic beat
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Reuse character renderer & electronic beat synth from chart_replay.py
from chart_replay import (
    _draw_cursor,
    _draw_dashed_line,
    _draw_knowledge_card,
    _draw_particles,
    _draw_trader_character,
    _ease_in_out,
    _ease_out_back,
    _font,
    _synth_electronic_beat,
)


def _apply_chromatic_aberration(bgr: np.ndarray, shift: int = 5) -> np.ndarray:
    if shift <= 0:
        return bgr
    out = bgr.copy()
    out[:, shift:, 2] = bgr[:, :-shift, 2]
    out[:, :-shift, 0] = bgr[:, shift:, 0]
    return out


def _apply_neon_bloom(bgr: np.ndarray, strength: float = 0.32) -> np.ndarray:
    """Enhance bright candle/trendline pixels with a subtle TradingView dark-neon bloom."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    # Boost saturation slightly so green/red candles pop
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * 1.28, 0, 255)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * 1.06, 0, 255)
    vivid = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    # Extract bright/colorful highlights for soft bloom
    gray = cv2.cvtColor(vivid, cv2.COLOR_BGR2GRAY)
    mask = (gray > 75).astype(np.uint8) * 255
    highlights = cv2.bitwise_and(vivid, vivid, mask=mask)
    glow = cv2.GaussianBlur(highlights, (0, 0), sigmaX=7.5, sigmaY=7.5)
    out = cv2.addWeighted(vivid, 1.0, glow, strength, 0)

    # Crisp unsharp mask
    blur = cv2.GaussianBlur(out, (0, 0), sigmaX=1.2)
    return cv2.addWeighted(out, 1.22, blur, -0.22, 0)


def _apply_camera_3d(
    bgr: np.ndarray,
    zoom: float,
    tilt_x: float,
    tilt_y: float,
    shake_x: float = 0.0,
    shake_y: float = 0.0,
) -> np.ndarray:
    """Smooth 3D perspective tilt + zoom + optional breakout camera punch."""
    h, w = bgr.shape[:2]
    cx, cy = w * 0.5 + shake_x, h * 0.5 + shake_y
    bw = w / zoom
    bh = h / zoom
    x0 = max(0.0, min(w - bw, cx - bw * 0.5))
    y0 = max(0.0, min(h - bh, cy - bh * 0.5))

    src = np.float32([
        [x0, y0],
        [x0 + bw, y0],
        [x0 + bw, y0 + bh],
        [x0, y0 + bh],
    ])
    dx = w * tilt_x
    dy = h * tilt_y
    dst = np.float32([
        [dx, dy],
        [w - dx * 0.4, -dy * 0.3],
        [w + dx * 0.3, h - dy * 0.2],
        [-dx * 0.4, h + dy * 0.3],
    ])
    M = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(
        bgr,
        M,
        (w, h),
        flags=cv2.INTER_LANCZOS4,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _has_audio_stream(video_path: Path) -> bool:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(video_path),
        ],
        capture_output=True,
        text=True,
    )
    return bool(res.stdout.strip())


def enhance_chart_video(
    in_mp4: Path,
    out_mp4: Path,
    title: str = "MÔ HÌNH CỜ ĐUÔI NHEO TĂNG",
    subtitle: str = "TRADINGVIEW REPLAY • BULLISH PENNANT",
    drop_time: float = 16.5,
    phases: list[dict[str, Any]] | None = None,
    replace_audio: bool = False,
    width: int = 1080,
    height: int = 1920,
) -> Path:
    cap = cv2.VideoCapture(str(in_mp4))
    if not cap.isOpened():
        raise RuntimeError(f"Không mở được video đầu vào: {in_mp4}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = total_frames / fps if total_frames > 0 else 18.0

    # Clamp drop_time inside video duration
    if drop_time <= 0 or drop_time >= duration - 0.3:
        drop_time = max(1.0, duration * 0.85)

    if phases is None:
        phases = [
            {"start": 0.0, "end": 3.5, "mood": "thinking", "text": "Quan sát cấu trúc nến thật..."},
            {"start": 3.5, "end": 8.2, "mood": "thinking", "text": "BUY hay SELL? Chọn trong 5 giây!"},
            {"start": 8.2, "end": 11.4, "mood": "alert", "text": "Vẽ 2 biên hội tụ chuẩn đỉnh/đáy"},
            {"start": 11.4, "end": 14.2, "mood": "explaining", "text": "Mô hình Bullish Pennant (SecondBrain)"},
            {"start": 14.2, "end": drop_time, "mood": "alert", "text": "Xác định vùng Entry & Stop-Loss"},
            {"start": drop_time, "end": duration + 5.0, "mood": "celebrate", "text": "PHÁ VỠ THẬT! GIÁ BỨT TỐC TARGET!"},
        ]

    # Beat hit timestamps for subtle pulse / flash / particles
    hit_times = [p["start"] for p in phases if p["start"] > 0.5]

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    raw_mp4 = out_mp4.parent / "_enh_raw.mp4"
    writer = cv2.VideoWriter(str(raw_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    # Chart viewport inside 1080x1920 canvas (leaves room for sleek top header & bottom character dock)
    card_x, card_y = 26, 206
    card_w, card_h = width - 52, height - 472

    f_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        t = f_idx / fps
        f_idx += 1

        # 1. Resize source chart frame cleanly to viewport aspect
        src_h, src_w = frame.shape[:2]
        scale = max(card_w / src_w, card_h / src_h)
        rw, rh = int(src_w * scale), int(src_h * scale)
        resized = cv2.resize(frame, (rw, rh), interpolation=cv2.INTER_LANCZOS4)
        # Center crop to card_w x card_h (slightly biased toward chart vertical center)
        cx0 = max(0, (rw - card_w) // 2)
        cy0 = max(0, (rh - card_h) // 2)
        view = resized[cy0 : cy0 + card_h, cx0 : cx0 + card_w].copy()

        # 2. Neon bloom + sharpening
        view = _apply_neon_bloom(view, strength=0.34 if t < drop_time else 0.48)

        # 3. Dynamic 3D perspective camera motion & breakout punch
        beat_pulse = math.sin(t * math.pi * 2.1) * 0.008
        if t < 3.5:
            zoom = 1.06 + 0.06 * _ease_in_out(t / 3.5)
            tx, ty = 0.012, 0.008
            sx, sy = 0.0, 0.0
        elif t < 8.2:
            # Keep user's BUY/SELL countdown crisp & readable with gentle breathing
            zoom = 1.12 + beat_pulse
            tx, ty = 0.010 * math.sin(t * 0.9), 0.006
            sx, sy = 0.0, 0.0
        elif t < drop_time:
            p = _ease_in_out((t - 8.2) / max(0.5, drop_time - 8.2))
            zoom = 1.10 + 0.10 * p + beat_pulse
            tx, ty = 0.022 * math.sin((t - 8.2) * 0.7), 0.012
            sx, sy = 0.0, 0.0
        else:
            dt_drop = t - drop_time
            decay = math.exp(-dt_drop * 3.8)
            zoom = 1.24 - 0.06 * _ease_in_out(min(1.0, dt_drop / 1.2)) + 0.04 * decay
            tx, ty = -0.018 * (1.0 - decay * 0.5), 0.010
            sx = math.sin(dt_drop * 55.0) * 14.0 * decay
            sy = math.cos(dt_drop * 48.0) * 10.0 * decay

        view = _apply_camera_3d(view, zoom=zoom, tilt_x=tx, tilt_y=ty, shake_x=sx, shake_y=sy)

        # 4. Chromatic aberration + flash + particle burst on phase hits & breakout
        for idx_h, ht in enumerate(hit_times):
            dt_h = t - ht
            if 0.0 <= dt_h < 0.55:
                is_drop = abs(ht - drop_time) < 0.05
                shift = int((12 if is_drop else 5) * (1.0 - dt_h / 0.55))
                if shift > 0:
                    view = _apply_chromatic_aberration(view, shift=shift)
                if dt_h < 0.18:
                    flash_a = (0.32 if is_drop else 0.14) * (1.0 - dt_h / 0.18)
                    flash_col = np.full_like(view, (190, 255, 220) if is_drop else (255, 235, 190))
                    view = cv2.addWeighted(view, 1.0 - flash_a, flash_col, flash_a, 0)
                _draw_particles(
                    view,
                    int(card_w * (0.52 if is_drop else 0.50)),
                    int(card_h * (0.34 if is_drop else 0.45)),
                    dt_h,
                    seed=100 + idx_h * 7,
                )

        # Ongoing celebratory sparkle after breakout
        if t >= drop_time + 0.35:
            _draw_particles(view, int(card_w * 0.56), int(card_h * 0.25), (t - drop_time) % 0.9, seed=777)

        # 5. Composite onto sleek Dark Neon 9:16 frame
        canvas = np.full((height, width, 3), (20, 14, 12), dtype=np.uint8)
        # Subtle radial background glow
        y_grid = np.linspace(0, 1, height)[:, None]
        canvas[:, :, 0] = np.clip(24 + 18 * (1.0 - y_grid), 0, 255).astype(np.uint8)
        canvas[:, :, 2] = np.clip(14 + 12 * y_grid, 0, 255).astype(np.uint8)

        # Place rounded chart viewport with glowing neon frame
        pil_frame = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)).convert("RGBA")
        draw = ImageDraw.Draw(pil_frame)

        # Glowing outer frame behind chart
        is_post_drop = t >= drop_time
        neon_rgb = (16, 235, 155) if is_post_drop else (56, 189, 248)
        glow_alpha = int(125 + 45 * math.sin(t * 6.0)) if is_post_drop else int(85 + 25 * math.sin(t * 3.0))
        draw.rounded_rectangle(
            [card_x - 5, card_y - 5, card_x + card_w + 5, card_y + card_h + 5],
            radius=30,
            outline=(*neon_rgb, glow_alpha),
            width=6,
        )

        # Mask chart viewport into rounded rectangle
        mask_im = Image.new("L", (card_w, card_h), 0)
        ImageDraw.Draw(mask_im).rounded_rectangle([0, 0, card_w, card_h], radius=24, fill=255)
        view_pil = Image.fromarray(cv2.cvtColor(view, cv2.COLOR_BGR2RGB)).convert("RGBA")
        pil_frame.paste(view_pil, (card_x, card_y), mask_im)

        # Top progress bar
        prog_w = int(width * min(1.0, t / max(0.1, duration)))
        draw.rectangle([0, 0, width, 10], fill=(30, 41, 59, 255))
        draw.rectangle([0, 0, prog_w, 10], fill=(*neon_rgb, 255))

        # Top Glass Header Banner
        draw.rounded_rectangle([28, 30, width - 28, 178], radius=22, fill=(17, 24, 39, 242), outline=(*neon_rgb, 110), width=2)
        draw.text((54, 48), subtitle, fill=(*neon_rgb, 255), font=_font(24, True))
        draw.text((54, 88), title, fill=(248, 250, 252, 255), font=_font(44, True))

        # Live status pill on breakout
        if is_post_drop:
            draw.rounded_rectangle([width - 270, 44, width - 50, 96], radius=14, fill=(16, 185, 129, 255))
            draw.text((width - 246, 56), "BREAKOUT!", fill=(255, 255, 255, 255), font=_font(28, True))

        # Bottom Expressive Character + Live Phase Dock
        cur_phase = phases[-1]
        for ph in phases:
            if ph["start"] <= t < ph["end"]:
                cur_phase = ph
                break
        mood = cur_phase["mood"]
        caption = cur_phase["text"]

        draw.rounded_rectangle(
            [28, height - 242, width - 28, height - 34],
            radius=26,
            fill=(15, 23, 42, 245),
            outline=(*neon_rgb, 110),
            width=2,
        )
        char_im = _draw_trader_character(mood=mood, size=176, bounce=math.sin(t * 6.0) * 6.0)
        pil_frame.alpha_composite(char_im, (46, height - 226))

        pill_bg = (16, 185, 129, 255) if mood == "celebrate" else (30, 41, 59, 255)
        draw.rounded_rectangle([238, height - 210, width - 54, height - 134], radius=18, fill=pill_bg)
        draw.text((262, height - 190), caption, fill=(255, 255, 255, 255), font=_font(31, True))
        draw.text(
            (248, height - 102),
            "Ghi chú đầy đủ tại cxtungai.github.io/SecondBrain",
            fill=(148, 163, 184, 255),
            font=_font(24, True),
        )

        writer.write(cv2.cvtColor(np.array(pil_frame.convert("RGB")), cv2.COLOR_RGB2BGR))

    cap.release()
    writer.release()

    # Audio handling: keep original audio if present and not --replace-audio, else synth bass-drop beat
    use_synth = replace_audio or (not _has_audio_stream(in_mp4))
    wav_path = out_mp4.parent / "_enh_beat.wav"
    if use_synth:
        _synth_electronic_beat(wav_path, duration=duration + 0.2, drop_time=drop_time)
        audio_input = str(wav_path)
    else:
        audio_input = str(in_mp4)

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_mp4),
            "-i",
            audio_input,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "18",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    raw_mp4.unlink(missing_ok=True)
    wav_path.unlink(missing_ok=True)
    return out_mp4


def _glow_line(
    bgr: np.ndarray,
    p1: tuple[int, int],
    p2: tuple[int, int],
    color: tuple[int, int, int],
    thickness: int = 5,
) -> None:
    """Draw a bright TradingView neon line with soft additive glow."""
    ov = np.zeros_like(bgr)
    cv2.line(ov, p1, p2, color, thickness * 3, cv2.LINE_AA)
    ov = cv2.GaussianBlur(ov, (0, 0), sigmaX=9.0, sigmaY=9.0)
    bgr[:] = cv2.addWeighted(bgr, 1.0, ov, 0.75, 0)
    cv2.line(bgr, p1, p2, color, thickness, cv2.LINE_AA)
    cv2.line(bgr, p1, p2, (255, 255, 255), max(1, thickness // 3), cv2.LINE_AA)


def render_raw_replay_easy_trading(
    in_mp4: Path,
    overlay: dict[str, Any],
    out_mp4: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Path:
    """Turn a raw 2K/1080p TradingView Bar Replay recording + exact pixel overlay JSON into a viral 9:16 @easy.trading_ edit."""
    cap = cv2.VideoCapture(str(in_mp4))
    if not cap.isOpened():
        raise RuntimeError(f"Không mở được video đầu vào: {in_mp4}")
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    src_dur = src_total / src_fps

    cx1, cy1, cx2, cy2 = [int(v) for v in overlay["crop"]]
    pause_sec = float(overlay.get("pause_sec", src_dur * 0.8))
    intro_end = float(overlay.get("intro_speed_end", 2.6))
    drop_sec = float(overlay.get("drop_sec", 16.2))
    post_src_dur = max(2.0, src_dur - pause_sec)
    duration = drop_sec + min(6.5, post_src_dur + 1.2)

    def _read_cropped(sec: float) -> np.ndarray:
        idx = max(0, min(src_total - 1, int(sec * src_fps)))
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, fr = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, src_total - 2))
            _, fr = cap.read()
        return fr[cy1:cy2, cx1:cx2].copy()

    frozen_chart = _apply_neon_bloom(_read_cropped(pause_sec), strength=0.30)
    ch_h, ch_w = frozen_chart.shape[:2]

    pole_p0 = tuple(int(v) for v in overlay["pole_start"])
    pole_p1 = tuple(int(v) for v in overlay["pole_top"])
    swings = [tuple(int(v) for v in pt) for pt in overlay["swings"]]
    res_p0, res_p1 = tuple(int(v) for v in overlay["res_line"][0]), tuple(int(v) for v in overlay["res_line"][1])
    sup_p0, sup_p1 = tuple(int(v) for v in overlay["sup_line"][0]), tuple(int(v) for v in overlay["sup_line"][1])
    entry_xy = tuple(int(v) for v in overlay["entry_xy"])
    stop_xy = tuple(int(v) for v in overlay["stop_xy"])
    target_xy = tuple(int(v) for v in overlay["target_xy"])

    title = overlay.get("title", "BTC/USDT (1D) • CỜ TĂNG")
    subtitle = overlay.get("subtitle", "TRADINGVIEW THẬT")
    card_title = overlay.get("card_title", "MÔ HÌNH CỜ TĂNG • BULLISH FLAG")
    card_sub = overlay.get("card_subtitle", "SECONDBRAIN RESEARCH")
    card_bullets = overlay.get("card_bullets", ["Cấu trúc giá thật trên TradingView."])

    # Pre-load post-breakout frames sequentially for fast & smooth playback
    post_frames: list[np.ndarray] = []
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(pause_sec * src_fps)))
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        post_frames.append(_apply_neon_bloom(fr[cy1:cy2, cx1:cx2].copy(), strength=0.38))
    if not post_frames:
        post_frames = [frozen_chart]

    # Pre-sample intro speed-ramp frames
    n_intro = int(intro_end * fps)
    intro_frames: list[np.ndarray] = []
    for k in range(max(1, n_intro)):
        p = _ease_in_out(k / max(1, n_intro - 1))
        intro_frames.append(_apply_neon_bloom(_read_cropped(p * pause_sec), strength=0.28))
    cap.release()

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    raw_mp4 = out_mp4.parent / "_enh_et_raw.mp4"
    wav_path = out_mp4.parent / "_enh_et_beat.wav"
    _synth_electronic_beat(wav_path, duration=duration, drop_time=drop_sec)
    writer = cv2.VideoWriter(str(raw_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    card_x, card_y = 26, 206
    card_w, card_h = width - 52, height - 472
    total_frames = int(duration * fps)

    for f_idx in range(total_frames):
        t = f_idx / fps
        if t < intro_end:
            chart = intro_frames[min(len(intro_frames) - 1, f_idx)].copy()
        elif t < drop_sec:
            chart = frozen_chart.copy()
        else:
            dt = t - drop_sec
            pf_i = min(len(post_frames) - 1, int(dt * src_fps))
            chart = post_frames[pf_i].copy()

        cursor_pos: tuple[int, int] | None = None

        # Phase 1 (2.6–4.8s): Animated dashed Flagpole
        if t >= intro_end:
            p = _ease_in_out((t - intro_end) / 2.2)
            cx, cy = _draw_dashed_line(chart, pole_p0, pole_p1, (240, 250, 255), thickness=6, dash=20, gap=14, progress=p)
            if t < intro_end + 2.2:
                cursor_pos = (cx, cy)

        # Phase 2 (4.8–8.0s): Exact Zig-Zag Swings touching real peaks & troughs
        t_zig = intro_end + 2.2
        if t >= t_zig:
            total_s = len(swings) - 1
            sp = _ease_in_out((t - t_zig) / 3.2) * total_s
            for si in range(total_s):
                if sp >= si:
                    seg_p = min(1.0, sp - si)
                    cx, cy = _draw_dashed_line(chart, swings[si], swings[si + 1], (245, 250, 255), thickness=5, dash=18, gap=12, progress=seg_p)
                    if seg_p < 1.0:
                        cursor_pos = (cx, cy)
                    else:
                        # Highlight exact peak/trough touch dot
                        cv2.circle(chart, swings[si + 1], 10, (0, 240, 255), -1, cv2.LINE_AA)
                        cv2.circle(chart, swings[si + 1], 14, (255, 255, 255), 2, cv2.LINE_AA)
                        age = t - (t_zig + ((si + 1) / total_s) * 3.2)
                        if 0.0 <= age < 0.7:
                            _draw_particles(chart, swings[si + 1][0], swings[si + 1][1], age, seed=20 + si)

        # Phase 3 (8.0–10.0s): Neon Resistance & Support Channel + Shaded Fill
        t_ch = t_zig + 3.2
        if t >= t_ch:
            rp = _ease_in_out((t - t_ch) / 1.4)
            poly = np.array([res_p0, res_p1, sup_p1, sup_p0], dtype=np.int32)
            ov = chart.copy()
            cv2.fillPoly(ov, [poly], (135, 30, 155))
            chart = cv2.addWeighted(ov, 0.36 * rp, chart, 1.0 - 0.36 * rp, 0)
            rx, ry = int(res_p0[0] + (res_p1[0] - res_p0[0]) * rp), int(res_p0[1] + (res_p1[1] - res_p0[1]) * rp)
            sx, sy = int(sup_p0[0] + (sup_p1[0] - sup_p0[0]) * rp), int(sup_p0[1] + (sup_p1[1] - sup_p0[1]) * rp)
            _glow_line(chart, res_p0, (rx, ry), (80, 255, 165), thickness=6)
            _glow_line(chart, sup_p0, (sx, sy), (0, 235, 255), thickness=6)
            if rp > 0.55:
                cv2.putText(chart, "RESISTANCE LINE", (res_p0[0] + 180, res_p0[1] - 24), cv2.FONT_HERSHEY_DUPLEX, 1.15, (140, 255, 195), 3, cv2.LINE_AA)
                cv2.putText(chart, "SUPPORT LINE", (sup_p0[0] + 180, sup_p0[1] + 54), cv2.FONT_HERSHEY_DUPLEX, 1.15, (120, 245, 255), 3, cv2.LINE_AA)

        # Phase 4 (10.0–12.6s): Entry Long + Long Position Tool + 100% Target Line
        t_ent = t_ch + 2.0
        if t >= t_ent:
            ep = _ease_out_back((t - t_ent) / 0.6)
            box_x0 = entry_xy[0]
            box_x1 = min(ch_w - 40, target_xy[0] + 130)
            # Translucent Green Target / Red Stop TradingView Long Position Box
            lp_p = _ease_in_out((t - t_ent) / 1.4)
            ov = chart.copy()
            ty_cur = int(entry_xy[1] + (target_xy[1] - entry_xy[1]) * lp_p)
            sy_cur = int(entry_xy[1] + (stop_xy[1] - entry_xy[1]) * lp_p)
            cv2.rectangle(ov, (box_x0, ty_cur), (box_x1, entry_xy[1]), (110, 220, 90), -1)
            cv2.rectangle(ov, (box_x0, entry_xy[1]), (box_x1, sy_cur), (80, 80, 235), -1)
            chart = cv2.addWeighted(ov, 0.24, chart, 0.76, 0)

            _glow_line(chart, (box_x0, target_xy[1]), (box_x1, target_xy[1]), (90, 255, 160), thickness=4)
            _glow_line(chart, (box_x0, stop_xy[1]), (box_x1, stop_xy[1]), (90, 90, 255), thickness=4)
            _draw_dashed_line(chart, entry_xy, target_xy, (255, 255, 255), thickness=4, dash=16, gap=12, progress=lp_p)

            # Glowing Magenta ENTRY LONG dot & badge
            cv2.circle(chart, entry_xy, int(20 * min(1.15, ep)), (210, 40, 255), -1, cv2.LINE_AA)
            cv2.circle(chart, entry_xy, int(26 * min(1.15, ep)), (255, 255, 255), 3, cv2.LINE_AA)
            cv2.rectangle(chart, (entry_xy[0] + 30, entry_xy[1] - 32), (entry_xy[0] + 435, entry_xy[1] + 24), (165, 20, 205), -1)
            cv2.rectangle(chart, (entry_xy[0] + 30, entry_xy[1] - 32), (entry_xy[0] + 435, entry_xy[1] + 24), (255, 150, 255), 3)
            cv2.putText(chart, overlay.get("entry_label", "ENTRY LONG"), (entry_xy[0] + 46, entry_xy[1] + 8), cv2.FONT_HERSHEY_DUPLEX, 0.95, (255, 255, 255), 2, cv2.LINE_AA)

            if lp_p > 0.45:
                cv2.putText(chart, overlay.get("target_label", "TARGET"), (box_x0 + 16, target_xy[1] - 16), cv2.FONT_HERSHEY_DUPLEX, 1.05, (140, 255, 190), 3, cv2.LINE_AA)
                cv2.putText(chart, overlay.get("stop_label", "STOP-LOSS"), (box_x0 + 16, stop_xy[1] + 42), cv2.FONT_HERSHEY_DUPLEX, 0.95, (150, 150, 255), 2, cv2.LINE_AA)
                cv2.putText(chart, overlay.get("rr_label", "R:R 3.5:1"), (box_x0 - 210, entry_xy[1] - 110), cv2.FONT_HERSHEY_DUPLEX, 1.0, (255, 220, 90), 3, cv2.LINE_AA)

        if cursor_pos is not None:
            _draw_cursor(chart, cursor_pos[0], cursor_pos[1])

        # Target Hit particle celebration during breakout
        t_hit = drop_sec + 3.2
        if t >= t_hit:
            _draw_particles(chart, target_xy[0], target_xy[1], (t - t_hit) % 1.1, seed=888)

        # Dynamic camera pan/zoom crop from 2390x1225 -> card_w x card_h (aspect ~0.71)
        # Keep portrait crop centered dynamically on the active region of the 2024 chart!
        if t < intro_end:
            # Show full chart width gently panning left->right as candles draw
            p = _ease_in_out(t / max(0.1, intro_end))
            fx, fy, zoom = 0.35 + 0.25 * p, 0.52, 1.0
        elif t < t_zig:
            # Zoom into Flagpole (left side)
            fx, fy, zoom = 0.24, 0.56, 1.25
        elif t < t_ch:
            # Pan across the 7-month consolidation channel
            p = _ease_in_out((t - t_zig) / 3.2)
            fx, fy, zoom = 0.32 + 0.34 * p, 0.50, 1.15
        elif t < drop_sec:
            # Frame channel + Entry + Target projection cleanly without clipping right badge
            p = _ease_in_out(min(1.0, (t - t_ch) / 2.2))
            fx, fy, zoom = 0.66 + 0.11 * p, 0.44, 1.00
        else:
            # Follow the explosive right-side breakout to $97,500+!
            p = _ease_in_out(min(1.0, (t - drop_sec) / 3.5))
            fx, fy, zoom = 0.77 + 0.04 * p, 0.44 - 0.04 * p, 1.02 + 0.04 * p

        # Compute crop window matching card_w / card_h aspect ratio
        aspect = card_w / card_h
        crop_h = int(ch_h / zoom)
        crop_w = int(crop_h * aspect)
        if crop_w > ch_w:
            crop_w = ch_w
            crop_h = int(crop_w / aspect)
        x0 = max(0, min(ch_w - crop_w, int(fx * ch_w - crop_w * 0.5)))
        y0 = max(0, min(ch_h - crop_h, int(fy * ch_h - crop_h * 0.5)))
        view = cv2.resize(chart[y0 : y0 + crop_h, x0 : x0 + crop_w], (card_w, card_h), interpolation=cv2.INTER_LANCZOS4)

        # Subtle 3D tilt + bass-drop punch shake & chromatic aberration
        if t >= drop_sec and (t - drop_sec) < 0.7:
            dt_d = t - drop_sec
            decay = math.exp(-dt_d * 4.5)
            view = _apply_camera_3d(
                view,
                zoom=1.04 + 0.05 * decay,
                tilt_x=-0.016,
                tilt_y=0.010,
                shake_x=math.sin(dt_d * 55.0) * 14.0 * decay,
                shake_y=math.cos(dt_d * 48.0) * 10.0 * decay,
            )
            shift = int(12 * (1.0 - dt_d / 0.7))
            if shift > 0:
                view = _apply_chromatic_aberration(view, shift=shift)
            if dt_d < 0.18:
                fa = 0.30 * (1.0 - dt_d / 0.18)
                view = cv2.addWeighted(view, 1.0 - fa, np.full_like(view, (190, 255, 220)), fa, 0)
        else:
            tilt_x = 0.014 * math.sin(t * 0.55)
            view = _apply_camera_3d(view, zoom=1.03, tilt_x=tilt_x, tilt_y=0.007)

        # Composite onto Dark Neon 9:16 canvas
        canvas = np.full((height, width, 3), (20, 14, 12), dtype=np.uint8)
        pil_frame = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)).convert("RGBA")
        draw = ImageDraw.Draw(pil_frame)

        is_post_drop = t >= drop_sec
        neon_rgb = (16, 235, 155) if is_post_drop else (56, 189, 248)
        glow_alpha = int(130 + 45 * math.sin(t * 6.0)) if is_post_drop else int(90 + 25 * math.sin(t * 3.0))
        draw.rounded_rectangle([card_x - 5, card_y - 5, card_x + card_w + 5, card_y + card_h + 5], radius=30, outline=(*neon_rgb, glow_alpha), width=6)

        mask_im = Image.new("L", (card_w, card_h), 0)
        ImageDraw.Draw(mask_im).rounded_rectangle([0, 0, card_w, card_h], radius=24, fill=255)
        pil_frame.paste(Image.fromarray(cv2.cvtColor(view, cv2.COLOR_BGR2RGB)).convert("RGBA"), (card_x, card_y), mask_im)

        # Top progress bar & Header
        prog_w = int(width * min(1.0, t / max(0.1, duration)))
        draw.rectangle([0, 0, width, 10], fill=(30, 41, 59, 255))
        draw.rectangle([0, 0, prog_w, 10], fill=(*neon_rgb, 255))
        draw.rounded_rectangle([28, 30, width - 28, 178], radius=22, fill=(17, 24, 39, 242), outline=(*neon_rgb, 110), width=2)
        draw.text((54, 48), subtitle, fill=(*neon_rgb, 255), font=_font(24, True))
        draw.text((54, 88), title, fill=(248, 250, 252, 255), font=_font(44, True))
        if is_post_drop:
            draw.rounded_rectangle([width - 270, 44, width - 50, 96], radius=14, fill=(16, 185, 129, 255))
            draw.text((width - 246, 56), "BREAKOUT!", fill=(255, 255, 255, 255), font=_font(28, True))

        # Bottom Character Dock synced to phases
        if t < t_ch:
            mood, caption = "thinking", "Phân tích nến thật BTC/USDT 2024..."
        elif t < 12.6:
            mood, caption = "alert", f"{overlay.get('entry_label', 'ENTRY LONG')} | {overlay.get('rr_label', '')}"
        elif t < drop_sec:
            mood, caption = "explaining", "Quy tắc mô hình từ SecondBrain"
        elif t < t_hit:
            mood, caption = "alert", "Bar Replay: Phá vỡ cạnh trên thật!"
        else:
            mood, caption = "celebrate", f"CHẠM {overlay.get('target_label', 'TARGET')}!"

        draw.rounded_rectangle([28, height - 242, width - 28, height - 34], radius=26, fill=(15, 23, 42, 245), outline=(*neon_rgb, 110), width=2)
        pil_frame.alpha_composite(_draw_trader_character(mood=mood, size=176, bounce=math.sin(t * 6.0) * 6.0), (46, height - 226))
        pill_bg = (16, 185, 129, 255) if mood == "celebrate" else (30, 41, 59, 255)
        draw.rounded_rectangle([238, height - 210, width - 54, height - 134], radius=18, fill=pill_bg)
        draw.text((262, height - 190), caption, fill=(255, 255, 255, 255), font=_font(31, True))
        draw.text((248, height - 102), "Ghi chú đầy đủ tại cxtungai.github.io/SecondBrain", fill=(148, 163, 184, 255), font=_font(24, True))

        # Mid-video SecondBrain Knowledge Card right before Bass Drop (12.6s - 16.0s)
        if 12.6 <= t <= 16.0:
            kw, kh = 860, 1020
            card_im = _draw_knowledge_card(kw, kh, (t - 12.9) / 2.8, card_title, card_sub, card_bullets)
            if t < 13.05:
                sc = _ease_out_back((t - 12.6) / 0.45)
                x_off = int((1.0 - min(1.0, sc)) * -320)
            elif t > 15.6:
                op = _ease_in_out((t - 15.6) / 0.4)
                sc, x_off = max(0.2, 1.0 - 0.6 * op), int(op * 750)
            else:
                sc, x_off = 1.0, 0
            nw, nh = max(40, int(kw * sc)), max(40, int(kh * sc))
            pil_frame = Image.alpha_composite(pil_frame, Image.new("RGBA", (width, height), (15, 23, 42, 130)))
            pil_frame.alpha_composite(card_im.resize((nw, nh), Image.LANCZOS), ((width - nw) // 2 + x_off, (height - nh) // 2 - 40))

        writer.write(cv2.cvtColor(np.array(pil_frame.convert("RGB")), cv2.COLOR_RGB2BGR))

    writer.release()
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw_mp4), "-i", str(wav_path), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    raw_mp4.unlink(missing_ok=True)
    wav_path.unlink(missing_ok=True)
    return out_mp4


def main() -> int:
    parser = argparse.ArgumentParser(description="Enhance a TradingView chart recording with @easy.trading_-style 3D zoom, neon bloom, particles & character reactions.")
    parser.add_argument("--input", required=True, help="Input MP4 path (TradingView screen recording)")
    parser.add_argument("--out", required=True, help="Output enhanced Full HD 9:16 MP4 path")
    parser.add_argument("--overlay-json", default="", help="Optional JSON with exact pixel coordinates for animated @easy.trading_ trendlines + SecondBrain card on a raw TradingView replay")
    parser.add_argument("--title", default="MÔ HÌNH CỜ ĐUÔI NHEO TĂNG", help="Main Vietnamese header title")
    parser.add_argument("--subtitle", default="TRADINGVIEW REPLAY • BULLISH PENNANT", help="Top subtitle badge")
    parser.add_argument("--drop-time", type=float, default=16.5, help="Timestamp (seconds) of breakout / bass drop")
    parser.add_argument("--phases-json", default="", help="Optional JSON file defining [{start, end, mood, text}, ...]")
    parser.add_argument("--replace-audio", action="store_true", help="Replace original audio with copyright-free electronic beat synced to --drop-time")
    args = parser.parse_args()

    if args.overlay_json:
        overlay = json.loads(Path(args.overlay_json).expanduser().resolve().read_text(encoding="utf-8"))
        out = render_raw_replay_easy_trading(
            Path(args.input).expanduser().resolve(),
            overlay,
            Path(args.out).expanduser().resolve(),
        )
        print(f"OK rendered raw TradingView replay with @easy.trading_ overlays -> {out}")
        return 0

    phases = None
    if args.phases_json:
        phases = json.loads(Path(args.phases_json).expanduser().resolve().read_text(encoding="utf-8"))

    out = enhance_chart_video(
        Path(args.input).expanduser().resolve(),
        Path(args.out).expanduser().resolve(),
        title=args.title,
        subtitle=args.subtitle,
        drop_time=args.drop_time,
        phases=phases,
        replace_audio=args.replace_audio,
    )
    print(f"OK enhanced chart video -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
