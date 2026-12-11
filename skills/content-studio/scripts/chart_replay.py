#!/usr/bin/env python3
"""Render @easy.trading_-style 9:16 animated chart-replay videos with 3D perspective camera,
neon glow, chromatic aberration, particle bursts, expressive trader character reactions,
mid-video SecondBrain knowledge card, and beat-synced Bar Replay payoff (0% AI voice).
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import wave
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold else FONT_REG
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def _generate_bullish_flag_ohlc() -> tuple[list[tuple[float, float, float, float]], dict[str, Any]]:
    """Generate realistic OHLC candles forming a textbook Bullish Flag breakout -> 100% Target."""
    rng = np.random.default_rng(42)
    candles: list[tuple[float, float, float, float]] = []
    # Base consolidation (0..7)
    price = 100.0
    for _ in range(8):
        o = price
        c = o + rng.uniform(-0.9, 1.1)
        h = max(o, c) + rng.uniform(0.3, 1.2)
        l = min(o, c) - rng.uniform(0.3, 1.2)
        candles.append((o, h, l, c))
        price = c

    # Flagpole impulse (8..17): strong bullish rally from ~100 to ~128
    pole_start_idx = 8
    pole_start_low = min(c[2] for c in candles[6:9])
    steps = [2.4, 3.1, -0.6, 4.2, 3.8, -0.8, 4.5, 4.1, 3.9, 3.2]
    for d in steps:
        o = price
        c = o + d
        h = max(o, c) + rng.uniform(0.4, 1.5)
        l = min(o, c) - rng.uniform(0.3, 1.2)
        candles.append((o, h, l, c))
        price = c
    pole_top_idx = 17
    pole_top_high = max(c[1] for c in candles[15:18])

    # Flag channel (18..37): gentle downward-sloping consolidation touching resistance & support
    flag_targets = [
        125.5, 123.8, 121.4, 119.5,  # swing down 1
        121.8, 124.2, 126.2,          # swing up 1
        124.0, 121.5, 118.8, 117.2,  # swing down 2
        119.6, 122.4, 125.0,          # swing up 2
        122.8, 119.8, 116.5,          # swing down 3
        118.9, 121.8, 124.4,          # approach breakout
    ]
    for tgt in flag_targets:
        o = price
        c = tgt + rng.uniform(-0.35, 0.35)
        h = max(o, c) + rng.uniform(0.5, 1.4)
        l = min(o, c) - rng.uniform(0.5, 1.4)
        candles.append((o, h, l, c))
        price = c

    # Breakout & Rally to 100% Target (38..53)
    breakout_idx = 38
    pole_height = pole_top_high - pole_start_low
    target_price = candles[37][3] + pole_height * 0.96
    rally_n = 15
    for i in range(rally_n):
        frac = (i + 1) / rally_n
        # Realistic pullback on bar 3-4, then clean acceleration into target
        wave_off = -2.2 if i == 3 else (-1.1 if i == 4 else (0.9 if i == 9 else 0.0))
        nxt = candles[37][3] + (target_price - candles[37][3]) * (frac ** 0.92) + wave_off
        o = price
        c = nxt
        h = max(o, c) + rng.uniform(0.6, 1.8)
        l = min(o, c) - rng.uniform(0.4, 1.4)
        candles.append((o, h, l, c))
        price = c
    # 2 follow-through candles slightly above target
    for d in [1.4, -0.9]:
        o = price
        c = o + d
        candles.append((o, max(o, c) + 1.2, min(o, c) - 0.8, c))
        price = c

    meta = {
        "pole_start": (pole_start_idx, pole_start_low),
        "pole_top": (pole_top_idx, pole_top_high),
        "flag_swings": [
            (pole_top_idx, pole_top_high),
            (21, candles[21][2]),
            (24, candles[24][1]),
            (28, candles[28][2]),
            (31, candles[31][1]),
            (34, candles[34][2]),
            (37, candles[37][1]),
        ],
        "res_line": ((17, pole_top_high + 0.4), (37, candles[37][1] + 0.3)),
        "sup_line": ((21, candles[21][2] - 0.4), (34, candles[34][2] - 0.4)),
        "breakout_idx": breakout_idx,
        "entry_price": candles[37][1] + 0.3,
        "stop_price": candles[34][2] - 0.8,
        "target_price": target_price,
        "target_hit_idx": breakout_idx + rally_n - 1,
    }
    return candles, meta


def _draw_trader_character(
    mood: str = "thinking",
    size: int = 210,
    bounce: float = 0.0,
) -> Image.Image:
    """Draw a crisp expressive cartoon trader avatar sticker with transparent background.

    moods: 'thinking' (spotting pattern), 'alert' (entry signal), 'explain' (knowledge card), 'celebrate' (target hit!)
    """
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = size // 2, size // 2 + int(math.sin(bounce * math.pi * 2) * 4)
    r = int(size * 0.38)

    # Outer glowing ring matching mood
    ring_colors = {
        "thinking": (56, 189, 248, 255),
        "alert": (236, 72, 153, 255),
        "explain": (168, 85, 247, 255),
        "celebrate": (34, 197, 94, 255),
    }
    rc = ring_colors.get(mood, (56, 189, 248, 255))
    d.ellipse((cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10), fill=(15, 23, 42, 235), outline=rc, width=6)

    # Hoodie / shoulders
    d.pieslice((cx - r + 6, cy + int(r * 0.28), cx + r - 6, cy + r + 24), 180, 360, fill=(30, 41, 59, 255), outline=(226, 232, 240, 255), width=3)

    # Head
    hr = int(r * 0.56)
    hy = cy - int(r * 0.08)
    d.ellipse((cx - hr, hy - hr, cx + hr, hy + hr), fill=(254, 215, 170, 255), outline=(15, 23, 42, 255), width=4)

    # Hair tuft
    d.pieslice((cx - hr - 2, hy - hr - 4, cx + hr + 2, hy + int(hr * 0.15)), 190, 350, fill=(30, 41, 59, 255))

    # Eyes & expression by mood
    ex = int(hr * 0.36)
    ey = hy - int(hr * 0.06)
    if mood == "thinking":
        # Looking sideways with raised eyebrow + hand on chin
        d.ellipse((cx - ex - 7, ey - 8, cx - ex + 7, ey + 8), fill=(15, 23, 42, 255))
        d.ellipse((cx + ex - 7, ey - 8, cx + ex + 7, ey + 8), fill=(15, 23, 42, 255))
        d.ellipse((cx - ex - 2, ey - 5, cx - ex + 3, ey), fill=(255, 255, 255, 255))
        d.ellipse((cx + ex - 2, ey - 5, cx + ex + 3, ey), fill=(255, 255, 255, 255))
        d.line((cx - ex - 10, ey - 14, cx - ex + 8, ey - 12), fill=(15, 23, 42, 255), width=4)
        d.line((cx + ex - 8, ey - 18, cx + ex + 10, ey - 14), fill=(15, 23, 42, 255), width=4)
        d.arc((cx - 10, hy + 10, cx + 12, hy + 24), 190, 350, fill=(15, 23, 42, 255), width=4)
        # Small speech badge "?"
        d.ellipse((size - 50, 12, size - 8, 54), fill=(56, 189, 248, 255), outline=(255, 255, 255, 255), width=3)
        d.text((size - 36, 17), "?", fill=(15, 23, 42, 255), font=_font(26, True))
    elif mood == "alert":
        # Wide focused eyes + glowing target reticle badge
        d.ellipse((cx - ex - 10, ey - 10, cx - ex + 10, ey + 10), fill=(255, 255, 255, 255), outline=(15, 23, 42, 255), width=3)
        d.ellipse((cx + ex - 10, ey - 10, cx + ex + 10, ey + 10), fill=(255, 255, 255, 255), outline=(15, 23, 42, 255), width=3)
        d.ellipse((cx - ex - 4, ey - 4, cx - ex + 4, ey + 4), fill=(236, 72, 153, 255))
        d.ellipse((cx + ex - 4, ey - 4, cx + ex + 4, ey + 4), fill=(236, 72, 153, 255))
        d.ellipse((cx - 8, hy + 10, cx + 8, hy + 26), fill=(15, 23, 42, 255))
        d.ellipse((size - 52, 10, size - 8, 54), fill=(236, 72, 153, 255), outline=(255, 255, 255, 255), width=3)
        d.text((size - 35, 15), "!", fill=(255, 255, 255, 255), font=_font(28, True))
    elif mood == "explain":
        # Smart glasses + confident smile
        d.rectangle((cx - ex - 14, ey - 10, cx - ex + 14, ey + 10), fill=(255, 255, 255, 210), outline=(15, 23, 42, 255), width=3)
        d.rectangle((cx + ex - 14, ey - 10, cx + ex + 14, ey + 10), fill=(255, 255, 255, 210), outline=(15, 23, 42, 255), width=3)
        d.line((cx - ex + 14, ey, cx + ex - 14, ey), fill=(15, 23, 42, 255), width=3)
        d.ellipse((cx - ex - 4, ey - 4, cx - ex + 4, ey + 4), fill=(15, 23, 42, 255))
        d.ellipse((cx + ex - 4, ey - 4, cx + ex + 4, ey + 4), fill=(15, 23, 42, 255))
        d.arc((cx - 14, hy + 6, cx + 14, hy + 26), 15, 165, fill=(15, 23, 42, 255), width=4)
    else:
        # Celebrate: green star/dollar eyes + huge grin + UP arrow badge
        d.text((cx - ex - 9, ey - 14), "$", fill=(22, 163, 74, 255), font=_font(26, True))
        d.text((cx + ex - 9, ey - 14), "$", fill=(22, 163, 74, 255), font=_font(26, True))
        d.pieslice((cx - 18, hy + 4, cx + 18, hy + 30), 0, 180, fill=(220, 38, 38, 255), outline=(15, 23, 42, 255), width=3)
        d.ellipse((size - 56, 8, size - 8, 56), fill=(34, 197, 94, 255), outline=(255, 255, 255, 255), width=3)
        d.text((size - 45, 15), "TP", fill=(15, 23, 42, 255), font=_font(20, True))
    return im


def _draw_knowledge_card(card_w: int, card_h: int, progress: float, title: str, bullets: list[str]) -> Image.Image:
    """Draw the mid-video SecondBrain knowledge card with mini schematic + animated pointing hand."""
    im = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # Drop shadow + rounded card
    d.rounded_rectangle((14, 18, card_w - 6, card_h - 6), radius=34, fill=(0, 0, 0, 130))
    d.rounded_rectangle((6, 6, card_w - 14, card_h - 14), radius=34, fill=(248, 250, 252, 252), outline=(168, 85, 247, 255), width=5)

    # Gradient-like header bar
    d.rounded_rectangle((6, 6, card_w - 14, 118), radius=34, fill=(30, 27, 75, 255))
    d.rectangle((6, 84, card_w - 14, 118), fill=(30, 27, 75, 255))
    d.text((38, 24), "SECONDBRAIN • GHI CHÚ PRICE ACTION", fill=(192, 132, 252, 255), font=_font(20, True))
    d.text((38, 56), title, fill=(255, 255, 255, 255), font=_font(36, True))

    # Bullet points
    y = 148
    f_body = _font(25, False)
    for b in bullets[:4]:
        d.ellipse((38, y + 9, 50, y + 21), fill=(16, 185, 129, 255))
        # Wrap cleanly at ~44 chars
        words = b.split()
        line = ""
        lines = []
        for w in words:
            if len(line) + len(w) + 1 <= 42:
                line = (line + " " + w).strip()
            else:
                lines.append(line)
                line = w
        if line:
            lines.append(line)
        for ln in lines:
            d.text((64, y), ln, fill=(15, 23, 42, 255), font=f_body)
            y += 34
        y += 14

    # Mini Bullish Flag schematic box at bottom
    bx0, by0, bx1, by1 = 44, y + 10, card_w - 54, card_h - 92
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=20, fill=(15, 23, 42, 255), outline=(51, 65, 85, 255), width=3)
    # Pole
    p0 = (bx0 + 60, by1 - 35)
    p1 = (bx0 + 185, by0 + 135)
    d.line((p0, p1), fill=(34, 197, 94, 255), width=6)
    # Flag channel
    f_res = ((bx0 + 185, by0 + 135), (bx0 + 365, by0 + 165))
    f_sup = ((bx0 + 205, by0 + 205), (bx0 + 360, by0 + 230))
    d.polygon([f_res[0], f_res[1], f_sup[1], f_sup[0]], fill=(147, 51, 234, 90))
    d.line(f_res, fill=(163, 230, 53, 255), width=4)
    d.line(f_sup, fill=(250, 204, 21, 255), width=4)
    # Breakout arrow to Target
    b_start = f_res[1]
    b_end = (bx1 - 65, by0 + 48)
    d.line((b_start, b_end), fill=(56, 189, 248, 255), width=6)
    d.line(((bx0 + 350, by0 + 48), (bx1 - 30, by0 + 48)), fill=(56, 189, 248, 255), width=3)
    d.text((bx1 - 165, by0 + 14), "TARGET 100%", fill=(56, 189, 248, 255), font=_font(20, True))
    d.text((bx0 + 22, by1 - 80), "Cán cờ\n100%", fill=(148, 163, 184, 255), font=_font(18, True))

    # Animated pointer marker gliding from pole -> flag -> target
    pts = [p0, p1, f_res[1], b_end]
    seg_f = min(len(pts) - 1.001, max(0.0, progress * (len(pts) - 1)))
    si = int(seg_f)
    sf = seg_f - si
    px = int(pts[si][0] + (pts[si + 1][0] - pts[si][0]) * sf)
    py = int(pts[si][1] + (pts[si + 1][1] - pts[si][1]) * sf)
    # Stylized sleek stylus pointer
    d.ellipse((px - 11, py - 11, px + 11, py + 11), fill=(236, 72, 153, 230), outline=(255, 255, 255, 255), width=3)
    d.line(((px + 6, py + 6), (px + 74, py + 58)), fill=(226, 232, 240, 255), width=10)
    d.line(((px + 6, py + 6), (px + 20, py + 17)), fill=(236, 72, 153, 255), width=10)

    # Footer CTA
    d.text((44, card_h - 68), "cxtungai.github.io/SecondBrain", fill=(79, 70, 229, 255), font=_font(24, True))
    return im


def _apply_neon_glow(bgr: np.ndarray, mask_bgr: np.ndarray, strength: float = 0.85) -> np.ndarray:
    glow = cv2.GaussianBlur(mask_bgr, (0, 0), sigmaX=10, sigmaY=10)
    return cv2.addWeighted(bgr, 1.0, glow, strength, 0)


def _apply_chromatic_aberration(bgr: np.ndarray, shift: int = 3) -> np.ndarray:
    if shift <= 0:
        return bgr
    out = bgr.copy()
    # Shift red channel right, blue channel left subtly
    out[:, shift:, 2] = bgr[:, :-shift, 2]
    out[:, :-shift, 0] = bgr[:, shift:, 0]
    return out


def _draw_cursor(canvas: np.ndarray, x: int, y: int) -> None:
    pts = np.array(
        [[x, y], [x, y + 32], [x + 9, y + 25], [x + 16, y + 38], [x + 22, y + 35], [x + 15, y + 22], [x + 25, y + 22]],
        dtype=np.int32,
    )
    cv2.fillPoly(canvas, [pts], (255, 255, 255))
    cv2.polylines(canvas, [pts], True, (15, 23, 42), 2, cv2.LINE_AA)


def _draw_dashed_line(
    canvas: np.ndarray,
    p1: tuple[int, int],
    p2: tuple[int, int],
    color: tuple[int, int, int],
    thickness: int = 4,
    dash: int = 16,
    gap: int = 12,
    progress: float = 1.0,
) -> tuple[int, int]:
    x1, y1 = p1
    x2, y2 = p2
    ex = x1 + (x2 - x1) * progress
    ey = y1 + (y2 - y1) * progress
    dist = math.hypot(ex - x1, ey - y1)
    if dist < 1:
        return int(ex), int(ey)
    dx = (ex - x1) / dist
    dy = (ey - y1) / dist
    cur = 0.0
    while cur < dist:
        nxt = min(dist, cur + dash)
        sx, sy = int(x1 + dx * cur), int(y1 + dy * cur)
        tx, ty = int(x1 + dx * nxt), int(y1 + dy * nxt)
        cv2.line(canvas, (sx, sy), (tx, ty), color, thickness, cv2.LINE_AA)
        cur += dash + gap
    return int(ex), int(ey)


def _draw_particles(canvas: np.ndarray, cx: int, cy: int, age: float, seed: int = 1) -> None:
    if age < 0.0 or age > 0.75:
        return
    rng = np.random.default_rng(seed)
    colors = [(56, 189, 248), (168, 85, 247), (52, 211, 153), (250, 204, 21), (244, 114, 182)]
    alpha = max(0.0, 1.0 - age / 0.75)
    for i in range(18):
        ang = rng.uniform(0, math.pi * 2)
        spd = rng.uniform(45, 175)
        r = max(2, int(rng.uniform(4, 9) * alpha))
        px = int(cx + math.cos(ang) * spd * age)
        py = int(cy + math.sin(ang) * spd * age + 40 * age * age)
        col = colors[i % len(colors)]
        cv2.circle(canvas, (px, py), r, col, -1, cv2.LINE_AA)


def _synth_electronic_beat(out_wav: Path, duration: float = 23.0, drop_time: float = 15.8) -> None:
    """Synthesize a crisp royalty-free electronic build-up + bass drop + UI click SFX synced to drop_time."""
    sr = 44100
    n = int(sr * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    sig = np.zeros(n, dtype=np.float64)

    bpm = 128.0
    beat_sec = 60.0 / bpm

    # Warm dark synth pad throughout
    freqs = [110.0, 164.81, 220.0, 261.63]
    for f in freqs:
        sig += 0.045 * np.sin(2 * np.pi * f * t)

    # Kick & sub-bass
    total_beats = int(duration / beat_sec)
    for b in range(total_beats):
        bt = b * beat_sec
        idx0 = int(bt * sr)
        if bt < drop_time - 2.0:
            # Soft pulse during build-up
            kl = int(0.18 * sr)
            if idx0 + kl < n:
                kt = np.linspace(0, 0.18, kl, endpoint=False)
                f_sweep = 110 * np.exp(-kt * 22) + 42
                env = np.exp(-kt * 16)
                sig[idx0 : idx0 + kl] += 0.25 * env * np.sin(2 * np.pi * f_sweep * kt)
        elif bt < drop_time:
            # Fast snare/riser roll right before drop!
            for sub in range(2):
                s0 = idx0 + int(sub * beat_sec * 0.5 * sr)
                sl = int(0.08 * sr)
                if s0 + sl < n:
                    st = np.linspace(0, 0.08, sl, endpoint=False)
                    noise = np.random.default_rng(b * 10 + sub).uniform(-1, 1, sl)
                    sig[s0 : s0 + sl] += 0.22 * np.exp(-st * 30) * noise
        else:
            # Heavy punchy drop kick + bassline + hi-hat!
            kl = int(0.24 * sr)
            if idx0 + kl < n:
                kt = np.linspace(0, 0.24, kl, endpoint=False)
                f_sweep = 145 * np.exp(-kt * 24) + 44
                env = np.exp(-kt * 11)
                sig[idx0 : idx0 + kl] += 0.58 * env * np.sin(2 * np.pi * f_sweep * kt)
            # Off-beat bright hi-hat
            h0 = idx0 + int(0.5 * beat_sec * sr)
            hl = int(0.05 * sr)
            if h0 + hl < n:
                ht = np.linspace(0, 0.05, hl, endpoint=False)
                noise = np.random.default_rng(900 + b).uniform(-1, 1, hl)
                sig[h0 : h0 + hl] += 0.14 * np.exp(-ht * 55) * noise
            # Punchy synth lead arpeggio after drop
            arp = [220.0, 261.63, 329.63, 392.0]
            af = arp[b % len(arp)]
            al = int(beat_sec * 0.85 * sr)
            if idx0 + al < n:
                at = np.linspace(0, beat_sec * 0.85, al, endpoint=False)
                sig[idx0 : idx0 + al] += 0.14 * np.exp(-at * 6) * np.sign(np.sin(2 * np.pi * af * at))

    # Rising pitch sweep 2s before drop
    r0 = int(max(0.0, drop_time - 2.2) * sr)
    r1 = int(drop_time * sr)
    if r1 > r0:
        rt = np.linspace(0, (r1 - r0) / sr, r1 - r0, endpoint=False)
        rf = 200.0 + 700.0 * (rt / ((r1 - r0) / sr)) ** 2
        sig[r0:r1] += 0.14 * (rt / ((r1 - r0) / sr)) * np.sin(2 * np.pi * rf * rt)

    # Soft UI pop ticks at key drawing moments
    for pt in (1.5, 4.2, 6.8, 9.2, 11.4, 15.8, 19.6):
        p0 = int(pt * sr)
        pl = int(0.06 * sr)
        if p0 + pl < n:
            pt_arr = np.linspace(0, 0.06, pl, endpoint=False)
            sig[p0 : p0 + pl] += 0.25 * np.exp(-pt_arr * 60) * np.sin(2 * np.pi * 880 * pt_arr)

    # Fade out last 1.2s + normalize
    fade = int(1.2 * sr)
    sig[-fade:] *= np.linspace(1.0, 0.0, fade)
    sig = np.clip(sig / (np.max(np.abs(sig)) + 1e-6) * 0.85, -1.0, 1.0)
    pcm = (sig * 32767).astype(np.int16)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_chart_replay(
    out_mp4: Path,
    title: str = "MÔ HÌNH CỜ TĂNG (BULLISH FLAG)",
    bullets: list[str] | None = None,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Path:
    """Render complete 23s 9:16 chart-replay video in @easy.trading_ style."""
    if bullets is None:
        bullets = [
            "Nhịp tăng dốc tạo cán cờ (100%) kèm lực mua áp đảo.",
            "Giá tích lũy nhẹ trong kênh song song dốc xuống, khối lượng giảm dần.",
            "Phá vỡ cạnh trên (RESISTANCE) → mục tiêu bằng 100% chiều cao cán cờ.",
            "Cắt lỗ đặt dưới đáy gần nhất. Không phải khuyến nghị đầu tư.",
        ]

    candles, meta = _generate_bullish_flag_ohlc()
    duration = 23.0
    total_frames = int(duration * fps)

    # World-space high-res dark chart canvas (2400x1800) so 3D perspective & pan/zoom stay razor sharp!
    W_WORLD, H_WORLD = 2400, 1800
    all_highs = [c[1] for c in candles] + [meta["target_price"] + 6]
    all_lows = [c[2] for c in candles] + [meta["stop_price"] - 6]
    p_min, p_max = min(all_lows), max(all_highs)

    def to_xy(idx: float, price: float) -> tuple[int, int]:
        x = int(200 + idx * 36.0)
        y = int(H_WORLD - 220 - ((price - p_min) / (p_max - p_min)) * (H_WORLD - 440))
        return x, y

    # Pre-render static dark grid background
    bg_world = np.full((H_WORLD, W_WORLD, 3), (24, 17, 13), dtype=np.uint8)  # BGR #0d1118
    for gx in range(0, W_WORLD, 110):
        cv2.line(bg_world, (gx, 0), (gx, H_WORLD), (36, 28, 22), 1)
    for gy in range(0, H_WORLD, 110):
        cv2.line(bg_world, (0, gy), (W_WORLD, gy), (36, 28, 22), 1)

    # Pre-render trader character stickers for all 4 moods
    chars = {m: _draw_trader_character(m, size=220) for m in ("thinking", "alert", "explain", "celebrate")}

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    raw_mp4 = out_mp4.parent / "_chart_replay_raw.mp4"
    wav_path = out_mp4.parent / "_chart_replay_beat.wav"
    _synth_electronic_beat(wav_path, duration=duration, drop_time=15.8)

    writer = cv2.VideoWriter(str(raw_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    pole_p0 = to_xy(*meta["pole_start"])
    pole_p1 = to_xy(*meta["pole_top"])
    swings_xy = [to_xy(i, p) for i, p in meta["flag_swings"]]
    res_p0, res_p1 = to_xy(*meta["res_line"][0]), to_xy(*meta["res_line"][1])
    sup_p0, sup_p1 = to_xy(*meta["sup_line"][0]), to_xy(*meta["sup_line"][1])
    entry_xy = to_xy(meta["breakout_idx"] - 0.5, meta["entry_price"])
    stop_xy = to_xy(meta["breakout_idx"] - 0.5, meta["stop_price"])
    target_xy = to_xy(meta["target_hit_idx"], meta["target_price"])

    for f_idx in range(total_frames):
        t = f_idx / fps
        world = bg_world.copy()
        glow_layer = np.zeros_like(world)

        # Determine how many candles are visible (Bar Replay starts at t=15.8s!)
        if t < 15.8:
            vis_candles = meta["breakout_idx"]  # frozen right before breakout!
        else:
            replay_p = _ease_in_out((t - 15.8) / 4.2)
            vis_candles = min(len(candles), meta["breakout_idx"] + int(replay_p * (len(candles) - meta["breakout_idx"])))

        # Draw candlesticks
        for i in range(vis_candles):
            o, h, l, c = candles[i]
            x, y_o = to_xy(i, o)
            _, y_c = to_xy(i, c)
            _, y_h = to_xy(i, h)
            _, y_l = to_xy(i, l)
            col = (150, 200, 0) if c >= o else (92, 59, 255)  # BGR emerald / crimson
            cv2.line(world, (x, y_h), (x, y_l), col, 3, cv2.LINE_AA)
            y0, y1 = min(y_o, y_c), max(y_o, y_c)
            if y1 - y0 < 4:
                y1 = y0 + 4
            cv2.rectangle(world, (x - 10, y0), (x + 10, y1), col, -1)

        cursor_pos: tuple[int, int] | None = None

        # Phase 1 (0.4 - 2.6s): Trace Flagpole dashed line
        if t >= 0.4:
            p = _ease_in_out((t - 0.4) / 1.8)
            cx, cy = _draw_dashed_line(world, pole_p0, pole_p1, (245, 248, 255), thickness=5, progress=p)
            if t < 2.2:
                cursor_pos = (cx, cy)

        # Phase 2 (2.2 - 5.2s): Trace zig-zag inside flag + particles at swings
        if t >= 2.2:
            total_s = len(swings_xy) - 1
            sp = _ease_in_out((t - 2.2) / 2.8) * total_s
            for si in range(total_s):
                if sp >= si:
                    seg_p = min(1.0, sp - si)
                    cx, cy = _draw_dashed_line(world, swings_xy[si], swings_xy[si + 1], (240, 244, 255), thickness=4, progress=seg_p)
                    if seg_p < 1.0:
                        cursor_pos = (cx, cy)
                    elif t - (2.2 + ((si + 1) / total_s) * 2.8) < 0.7:
                        _draw_particles(world, swings_xy[si + 1][0], swings_xy[si + 1][1], t - (2.2 + ((si + 1) / total_s) * 2.8), seed=20 + si)

        # Phase 3 (4.8 - 6.8s): Neon Resistance & Support lines + purple channel fill
        if t >= 4.8:
            rp = _ease_in_out((t - 4.8) / 1.1)
            poly = np.array([res_p0, res_p1, sup_p1, sup_p0], dtype=np.int32)
            overlay = world.copy()
            cv2.fillPoly(overlay, [poly], (115, 22, 128))
            world = cv2.addWeighted(overlay, 0.34 * rp, world, 1.0 - 0.34 * rp, 0)

            rx = int(res_p0[0] + (res_p1[0] - res_p0[0]) * rp)
            ry = int(res_p0[1] + (res_p1[1] - res_p0[1]) * rp)
            sx = int(sup_p0[0] + (sup_p1[0] - sup_p0[0]) * rp)
            sy = int(sup_p0[1] + (sup_p1[1] - sup_p0[1]) * rp)
            cv2.line(world, res_p0, (rx, ry), (62, 255, 168), 6, cv2.LINE_AA)
            cv2.line(glow_layer, res_p0, (rx, ry), (62, 255, 168), 10, cv2.LINE_AA)
            cv2.line(world, sup_p0, (sx, sy), (0, 230, 255), 6, cv2.LINE_AA)
            cv2.line(glow_layer, sup_p0, (sx, sy), (0, 230, 255), 10, cv2.LINE_AA)
            if rp > 0.5:
                cv2.putText(world, "RESISTANCE LINE", (res_p0[0] + 150, res_p0[1] - 24), cv2.FONT_HERSHEY_DUPLEX, 1.05, (230, 255, 240), 2, cv2.LINE_AA)
                cv2.putText(world, "SUPPORT LINE", (sup_p0[0] + 120, sup_p0[1] + 54), cv2.FONT_HERSHEY_DUPLEX, 1.05, (180, 245, 255), 2, cv2.LINE_AA)

        # Phase 4 (6.4 - 9.4s): Neon ENTRY LONG ring & badge + STOP-LOSS
        if t >= 6.4:
            ep = _ease_out_back((t - 6.4) / 0.65)
            rad = int(34 * min(1.15, ep))
            cv2.circle(world, entry_xy, rad, (220, 40, 255), 6, cv2.LINE_AA)
            cv2.circle(glow_layer, entry_xy, rad, (220, 40, 255), 10, cv2.LINE_AA)
            cv2.circle(world, entry_xy, max(6, int(11 * min(1.0, ep))), (255, 100, 255), -1, cv2.LINE_AA)
            bx0, by0 = entry_xy[0] + 46, entry_xy[1] - 32
            bx1, by1 = bx0 + int(275 * min(1.0, ep)), by0 + 64
            cv2.rectangle(world, (bx0, by0), (bx1, by1), (26, 14, 38), -1)
            cv2.rectangle(world, (bx0, by0), (bx1, by1), (220, 40, 255), 5, cv2.LINE_AA)
            cv2.rectangle(glow_layer, (bx0, by0), (bx1, by1), (220, 40, 255), 9, cv2.LINE_AA)
            if ep > 0.6:
                cv2.putText(world, "ENTRY LONG", (bx0 + 22, by0 + 44), cv2.FONT_HERSHEY_DUPLEX, 1.08, (255, 255, 255), 3, cv2.LINE_AA)
            _draw_particles(world, entry_xy[0], entry_xy[1], t - 6.4, seed=77)

        if t >= 7.6:
            sp_line = _ease_in_out((t - 7.6) / 0.7)
            sl_end_x = int(stop_xy[0] + 340 * sp_line)
            cv2.line(world, (stop_xy[0] - 40, stop_xy[1]), (sl_end_x, stop_xy[1]), (70, 70, 255), 5, cv2.LINE_AA)
            cv2.line(glow_layer, (stop_xy[0] - 40, stop_xy[1]), (sl_end_x, stop_xy[1]), (70, 70, 255), 9, cv2.LINE_AA)
            cv2.putText(world, "STOP-LOSS", (stop_xy[0] + 70, stop_xy[1] + 48), cv2.FONT_HERSHEY_DUPLEX, 1.0, (230, 230, 255), 2, cv2.LINE_AA)

        # Phase 5 (8.6 - 11.8s): 100% Flagpole measurement arrow -> snaps to Breakout -> TARGET line!
        if t >= 8.6:
            pole_h_px = pole_p0[1] - pole_p1[1]
            if t < 10.0:
                mp = _ease_in_out((t - 8.6) / 1.0)
                mx = pole_p0[0] - 45
                my_bot = pole_p0[1]
                my_top = int(my_bot - pole_h_px * mp)
                cv2.arrowedLine(world, (mx, my_bot), (mx, my_top), (255, 190, 40), 5, cv2.LINE_AA, tipLength=0.06)
                cv2.arrowedLine(glow_layer, (mx, my_bot), (mx, my_top), (255, 190, 40), 8, cv2.LINE_AA, tipLength=0.06)
                cv2.putText(world, "100%", (mx - 105, (my_bot + my_top) // 2), cv2.FONT_HERSHEY_DUPLEX, 1.05, (255, 225, 130), 2, cv2.LINE_AA)
                cursor_pos = (mx, my_top)
            else:
                # Slide measurement bar cleanly to breakout point!
                slide = _ease_in_out((t - 10.0) / 0.9)
                mx = int((pole_p0[0] - 45) + (entry_xy[0] - 110 - (pole_p0[0] - 45)) * slide)
                my_bot = int(pole_p0[1] + (entry_xy[1] - pole_p0[1]) * slide)
                my_top = my_bot - pole_h_px
                cv2.arrowedLine(world, (mx, my_bot), (mx, my_top), (255, 190, 40), 5, cv2.LINE_AA, tipLength=0.05)
                cv2.arrowedLine(glow_layer, (mx, my_bot), (mx, my_top), (255, 190, 40), 8, cv2.LINE_AA, tipLength=0.05)
                cv2.putText(world, "100%", (mx - 105, (my_bot + my_top) // 2), cv2.FONT_HERSHEY_DUPLEX, 1.05, (255, 225, 130), 2, cv2.LINE_AA)
                if slide > 0.7:
                    tp = _ease_in_out((t - 10.7) / 0.9)
                    tx_end = int(mx + (target_xy[0] + 220 - mx) * tp)
                    cv2.line(world, (mx, target_xy[1]), (tx_end, target_xy[1]), (255, 190, 40), 6, cv2.LINE_AA)
                    cv2.line(glow_layer, (mx, target_xy[1]), (tx_end, target_xy[1]), (255, 190, 40), 10, cv2.LINE_AA)
                    cv2.putText(world, "TARGET", (target_xy[0] - 75, target_xy[1] - 24), cv2.FONT_HERSHEY_DUPLEX, 1.25, (255, 240, 200), 3, cv2.LINE_AA)
                    # Projected dashed path from Entry -> Target
                    cx, cy = _draw_dashed_line(world, entry_xy, target_xy, (255, 255, 255), thickness=5, progress=tp)
                    if t < 11.7:
                        cursor_pos = (cx, cy)

        # Long Position green/red zones during Bar Replay
        if t >= 15.8:
            zp = min(1.0, (t - 15.8) / 0.6)
            ov = world.copy()
            cv2.rectangle(ov, (entry_xy[0], target_xy[1]), (target_xy[0] + 120, entry_xy[1]), (90, 180, 20), -1)
            cv2.rectangle(ov, (entry_xy[0], entry_xy[1]), (target_xy[0] + 120, stop_xy[1]), (60, 40, 210), -1)
            world = cv2.addWeighted(ov, 0.16 * zp, world, 1.0 - 0.16 * zp, 0)

        # Celebration burst when candles smash TARGET (~t=19.6s)
        if t >= 19.6:
            _draw_particles(world, target_xy[0], target_xy[1], t - 19.6, seed=99)
            _draw_particles(world, target_xy[0] - 80, target_xy[1] + 20, t - 19.75, seed=101)
            _draw_particles(world, target_xy[0] + 80, target_xy[1] + 20, t - 19.9, seed=103)

        if cursor_pos:
            _draw_cursor(world, cursor_pos[0], cursor_pos[1])

        # Apply neon bloom glow
        world = _apply_neon_glow(world, glow_layer, strength=0.85)

        # --- Dynamic 3D Perspective Camera (pan + zoom + subtle tilt!) ---
        if t < 2.4:
            cam_x, cam_y, zoom, tilt = 690, 1180, 1.35, 0.045
        elif t < 6.4:
            p = _ease_in_out((t - 2.4) / 3.2)
            cam_x = 690 + (1160 - 690) * p
            cam_y = 1180 + (1030 - 1180) * p
            zoom = 1.35 - 0.15 * p
            tilt = 0.045 - 0.01 * p
        elif t < 9.6:
            p = _ease_in_out((t - 6.4) / 2.0)
            cam_x = 1160 + (1520 - 1160) * p
            cam_y = 1030 + (1010 - 1030) * p
            zoom = 1.20 + 0.18 * p
            tilt = 0.035 + 0.02 * p
        elif t < 15.8:
            p = _ease_in_out((t - 9.6) / 2.2)
            cam_x = 1520 + (1420 - 1520) * p
            cam_y = 1010 + (820 - 1010) * p
            zoom = 1.38 - 0.42 * p  # pull back to show full target height
            tilt = 0.055 - 0.025 * p
        else:
            p = _ease_in_out((t - 15.8) / 4.2)
            cam_x = 1420 + (1860 - 1420) * p
            cam_y = 820 + (520 - 820) * p
            zoom = 0.96 + 0.34 * p  # zoom straight into TARGET hit!
            tilt = 0.03 + 0.03 * math.sin(p * math.pi)

        # Perspective warp from world -> 1080x1920 frame
        half_w = (width / 2.0) / zoom
        half_h = (height / 2.0) / zoom
        src_pts = np.float32([
            [cam_x - half_w * (1 - tilt), cam_y - half_h * (1 + tilt * 0.6)],
            [cam_x + half_w * (1 + tilt), cam_y - half_h * (1 - tilt * 0.6)],
            [cam_x + half_w * (1 - tilt * 0.4), cam_y + half_h * (1 + tilt * 0.4)],
            [cam_x - half_w * (1 + tilt * 0.4), cam_y + half_h * (1 - tilt * 0.4)],
        ])
        dst_pts = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
        M = cv2.getPerspectiveTransform(src_pts, dst_pts)
        frame = cv2.warpPerspective(world, M, (width, height), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(24, 17, 13))

        # Chromatic aberration punch during fast pans & breakout drop!
        ca_shift = 4 if (15.8 <= t <= 17.5 or 6.3 <= t <= 7.1) else 2
        frame = _apply_chromatic_aberration(frame, shift=ca_shift)

        # Composite RGBA UI overlays (Top Banner + Trader Character Reaction + Mid-Video Knowledge Card)
        pil_frame = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).convert("RGBA")
        draw = ImageDraw.Draw(pil_frame)

        # Top minimalist title pill
        draw.rounded_rectangle((64, 96, width - 64, 184), radius=22, fill=(15, 23, 42, 210), outline=(56, 189, 248, 220), width=3)
        draw.text((100, 121), title, fill=(248, 250, 252, 255), font=_font(34, True))

        # Expressive Trader Character Reaction Pop-up (bottom-left with bounce + mood caption!)
        if t < 6.4:
            mood, react_txt, react_col = "thinking", "Nhận diện mẫu hình...", (56, 189, 248, 255)
        elif t < 11.8:
            mood, react_txt, react_col = "alert", "Điểm vào + Mục tiêu 100%!", (236, 72, 153, 255)
        elif t < 15.8:
            mood, react_txt, react_col = "explain", "Quy tắc từ SecondBrain", (168, 85, 247, 255)
        elif t < 19.5:
            mood, react_txt, react_col = "alert", "Phá vỡ! Nến đang chạy...", (250, 204, 21, 255)
        else:
            mood, react_txt, react_col = "celebrate", "CHẠM TARGET 100%!", (34, 197, 94, 255)

        char_im = _draw_trader_character(mood, size=210, bounce=(t * 1.4) % 1.0)
        pil_frame.alpha_composite(char_im, (46, height - 340))
        # Reaction speech pill next to character
        draw.rounded_rectangle((264, height - 275, width - 64, height - 195), radius=24, fill=(15, 23, 42, 228), outline=react_col, width=4)
        draw.text((296, height - 252), react_txt, fill=(255, 255, 255, 255), font=_font(31, True))

        # Mid-video SecondBrain Knowledge Card (11.8s -> 15.6s, swings in right before bass drop!)
        if 11.8 <= t <= 15.6:
            card_w, card_h = 840, 1020
            card_prog = (t - 12.1) / 3.1
            card_im = _draw_knowledge_card(card_w, card_h, card_prog, "BULLISH FLAG • CỜ TĂNG", bullets)
            if t < 12.25:
                scale = _ease_out_back((t - 11.8) / 0.45)
                x_off = int((1.0 - min(1.0, scale)) * -320)
            elif t > 15.2:
                out_p = _ease_in_out((t - 15.2) / 0.4)
                scale = max(0.2, 1.0 - 0.6 * out_p)
                x_off = int(out_p * 750)
            else:
                scale = 1.0
                x_off = 0
            nw, nh = max(40, int(card_w * scale)), max(40, int(card_h * scale))
            card_rs = card_im.resize((nw, nh), Image.LANCZOS)
            # Dim background slightly while card is open
            dim = Image.new("RGBA", (width, height), (6, 10, 18, 120))
            pil_frame = Image.alpha_composite(pil_frame, dim)
            pil_frame.alpha_composite(card_rs, ((width - nw) // 2 + x_off, (height - nh) // 2 - 40))

        out_bgr = cv2.cvtColor(np.array(pil_frame.convert("RGB")), cv2.COLOR_RGB2BGR)
        writer.write(out_bgr)

    writer.release()

    # Mux with beat audio + H.264 high-quality encoding
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_mp4),
            "-i",
            str(wav_path),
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Render @easy.trading_-style 9:16 chart replay video.")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument("--title", default="MÔ HÌNH CỜ TĂNG (BULLISH FLAG)", help="Top banner title")
    parser.add_argument("--knowledge", default="", help="Optional /tmp/cs_knowledge.json from read_secondbrain.py")
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    bullets = None
    if args.knowledge:
        raw = json.loads(Path(args.knowledge).expanduser().resolve().read_text(encoding="utf-8"))
        kb = raw["notes"][0] if isinstance(raw.get("notes"), list) and raw["notes"] else raw
        blocks = kb.get("atomic_blocks") or []
        if blocks:
            bullets = [f"{b.get('id', '')}: {b.get('claim', '')}" for b in blocks[:4]]

    out_path = render_chart_replay(Path(args.out).expanduser().resolve(), title=args.title, bullets=bullets, fps=args.fps)
    print(f"OK rendered chart_replay -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
