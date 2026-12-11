#!/usr/bin/env python3
"""Render authentic TradingView-style 9:16 chart-replay videos using REAL historical OHLCV candles
(Binance public API) + auto-detected textbook breakout patterns + real price/time axes & volume bars
+ expressive trader character reactions + mid-video SecondBrain knowledge card (0% AI voice).
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import subprocess
import urllib.request
import wave
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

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


def _fetch_real_binance_setup(
    symbol: str = "ETHUSDT",
    interval: str = "1h",
    limit: int = 1000,
) -> tuple[list[tuple[int, float, float, float, float, float]], dict[str, Any]]:
    """Fetch real OHLCV candles from Binance public API and find the cleanest Bullish Flag breakout."""
    url = f"https://data-api.binance.vision/api/v3/klines?symbol={symbol.upper()}&interval={interval}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "content-studio-skill/3.1"})
    raw = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())
    ks = [(int(r[0]) // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in raw]

    min_pct = 0.02 if interval == "1h" else (0.03 if interval == "4h" else 0.012)
    best = None
    for i in range(10, len(ks) - 45):
        for pole_len in range(5, 14):
            p0_low = min(k[3] for k in ks[i : i + 2])
            top_idx = i + pole_len
            p1_high = ks[top_idx][2]
            pole_h = p1_high - p0_low
            if pole_h / p0_low < min_pct:
                continue
            bulls = sum(1 for k in ks[i : top_idx + 1] if k[4] >= k[1])
            if bulls / (pole_len + 1) < 0.55:
                continue
            for flag_len in range(8, 22):
                brk_idx = top_idx + flag_len
                if brk_idx + 18 >= len(ks):
                    continue
                flag_bars = ks[top_idx + 1 : brk_idx]
                f_low = min(k[3] for k in flag_bars)
                f_high = max(k[2] for k in flag_bars)
                retrace = (p1_high - f_low) / pole_h
                if not (0.15 <= retrace <= 0.55):
                    continue
                if f_high > p1_high * 1.005:
                    continue
                res_level = max(k[2] for k in flag_bars[1:])
                if ks[brk_idx][4] <= res_level:
                    continue
                entry = res_level
                stop = f_low - pole_h * 0.06
                target = entry + pole_h * 0.80
                hit_idx = None
                stopped = False
                for j in range(brk_idx, min(len(ks), brk_idx + 24)):
                    if ks[j][3] <= stop:
                        stopped = True
                        break
                    if ks[j][2] >= target:
                        hit_idx = j
                        break
                if not stopped and hit_idx and (hit_idx - brk_idx) >= 4:
                    score = (pole_h / p0_low) * 100 - abs(retrace - 0.35) * 35
                    if best is None or score > best[0]:
                        best = (score, i, top_idx, brk_idx, hit_idx, p0_low, p1_high, entry, stop, target, f_low)

    if not best:
        raise RuntimeError(f"Không tìm thấy mẫu hình Bullish Flag rõ nét trong {limit} nến gần nhất của {symbol} {interval}.")

    _, i, top_idx, brk_idx, hit_idx, p0_low, p1_high, entry, stop, target, f_low = best
    # Slice a clean viewing window: 8 bars before flagpole -> 4 bars after target hit
    w_start = max(0, i - 8)
    w_end = min(len(ks), hit_idx + 5)
    window = ks[w_start:w_end]

    # Re-index relative to window
    pi = i - w_start
    ti = top_idx - w_start
    bi = brk_idx - w_start
    hi = hit_idx - w_start

    # Compute actual swing pivots inside the flag consolidation for authentic zig-zag tracing
    flag_slice = window[ti : bi + 1]
    swings = [(ti, window[ti][2])]
    mid1 = ti + max(2, (bi - ti) // 4)
    mid2 = ti + max(4, (bi - ti) // 2)
    mid3 = ti + max(6, int((bi - ti) * 0.78))
    low1_i = min(range(ti + 1, mid2), key=lambda k: window[k][3])
    hi1_i = max(range(low1_i, min(bi, mid3 + 1)), key=lambda k: window[k][2])
    low2_i = min(range(hi1_i, bi), key=lambda k: window[k][3])
    swings.extend([(low1_i, window[low1_i][3]), (hi1_i, window[hi1_i][2]), (low2_i, window[low2_i][3]), (bi - 1, entry)])

    # Resistance & support lines connecting real highs/lows of the flag
    res_p0 = (ti, p1_high)
    res_p1 = (bi - 1, entry)
    sup_p0 = (low1_i, window[low1_i][3])
    sup_p1 = (low2_i if low2_i > low1_i else bi - 1, f_low)

    rr = (target - entry) / max(1e-6, entry - stop)
    dt_start = datetime.datetime.fromtimestamp(window[pi][0], datetime.timezone.utc).strftime("%d/%m/%Y")
    meta = {
        "symbol": symbol.upper(),
        "interval": interval,
        "exchange": "BINANCE",
        "date_label": dt_start,
        "pole_start": (pi, p0_low),
        "pole_top": (ti, p1_high),
        "flag_swings": swings,
        "res_line": (res_p0, res_p1),
        "sup_line": (sup_p0, sup_p1),
        "breakout_idx": bi,
        "entry_price": entry,
        "stop_price": stop,
        "target_price": target,
        "target_hit_idx": hi,
        "rr_ratio": rr,
        "pole_pct": (p1_high - p0_low) / p0_low * 100.0,
    }
    return window, meta


def _draw_trader_character(mood: str = "thinking", size: int = 200, bounce: float = 0.0) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = size // 2, size // 2 + int(math.sin(bounce * math.pi * 2) * 4)
    r = int(size * 0.38)
    ring_colors = {
        "thinking": (14, 165, 233, 255),
        "alert": (236, 72, 153, 255),
        "explain": (124, 58, 237, 255),
        "celebrate": (22, 163, 74, 255),
    }
    rc = ring_colors.get(mood, (14, 165, 233, 255))
    d.ellipse((cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10), fill=(15, 23, 42, 240), outline=rc, width=6)
    d.pieslice((cx - r + 6, cy + int(r * 0.28), cx + r - 6, cy + r + 24), 180, 360, fill=(30, 41, 59, 255), outline=(226, 232, 240, 255), width=3)
    hr = int(r * 0.56)
    hy = cy - int(r * 0.08)
    d.ellipse((cx - hr, hy - hr, cx + hr, hy + hr), fill=(254, 215, 170, 255), outline=(15, 23, 42, 255), width=4)
    d.pieslice((cx - hr - 2, hy - hr - 4, cx + hr + 2, hy + int(hr * 0.15)), 190, 350, fill=(30, 41, 59, 255))
    ex, ey = int(hr * 0.36), hy - int(hr * 0.06)
    if mood == "thinking":
        d.ellipse((cx - ex - 7, ey - 8, cx - ex + 7, ey + 8), fill=(15, 23, 42, 255))
        d.ellipse((cx + ex - 7, ey - 8, cx + ex + 7, ey + 8), fill=(15, 23, 42, 255))
        d.line((cx - ex - 10, ey - 14, cx - ex + 8, ey - 12), fill=(15, 23, 42, 255), width=4)
        d.line((cx + ex - 8, ey - 18, cx + ex + 10, ey - 14), fill=(15, 23, 42, 255), width=4)
        d.arc((cx - 10, hy + 10, cx + 12, hy + 24), 190, 350, fill=(15, 23, 42, 255), width=4)
        d.ellipse((size - 50, 10, size - 8, 52), fill=(14, 165, 233, 255), outline=(255, 255, 255, 255), width=3)
        d.text((size - 36, 15), "?", fill=(255, 255, 255, 255), font=_font(26, True))
    elif mood == "alert":
        d.ellipse((cx - ex - 10, ey - 10, cx - ex + 10, ey + 10), fill=(255, 255, 255, 255), outline=(15, 23, 42, 255), width=3)
        d.ellipse((cx + ex - 10, ey - 10, cx + ex + 10, ey + 10), fill=(255, 255, 255, 255), outline=(15, 23, 42, 255), width=3)
        d.ellipse((cx - ex - 4, ey - 4, cx - ex + 4, ey + 4), fill=(236, 72, 153, 255))
        d.ellipse((cx + ex - 4, ey - 4, cx + ex + 4, ey + 4), fill=(236, 72, 153, 255))
        d.ellipse((cx - 8, hy + 10, cx + 8, hy + 26), fill=(15, 23, 42, 255))
        d.ellipse((size - 52, 8, size - 8, 52), fill=(236, 72, 153, 255), outline=(255, 255, 255, 255), width=3)
        d.text((size - 35, 13), "!", fill=(255, 255, 255, 255), font=_font(28, True))
    elif mood == "explain":
        d.rectangle((cx - ex - 14, ey - 10, cx - ex + 14, ey + 10), fill=(255, 255, 255, 220), outline=(15, 23, 42, 255), width=3)
        d.rectangle((cx + ex - 14, ey - 10, cx + ex + 14, ey + 10), fill=(255, 255, 255, 220), outline=(15, 23, 42, 255), width=3)
        d.line((cx - ex + 14, ey, cx + ex - 14, ey), fill=(15, 23, 42, 255), width=3)
        d.ellipse((cx - ex - 4, ey - 4, cx - ex + 4, ey + 4), fill=(15, 23, 42, 255))
        d.ellipse((cx + ex - 4, ey - 4, cx + ex + 4, ey + 4), fill=(15, 23, 42, 255))
        d.arc((cx - 14, hy + 6, cx + 14, hy + 26), 15, 165, fill=(15, 23, 42, 255), width=4)
    else:
        d.text((cx - ex - 9, ey - 14), "$", fill=(22, 163, 74, 255), font=_font(26, True))
        d.text((cx + ex - 9, ey - 14), "$", fill=(22, 163, 74, 255), font=_font(26, True))
        d.pieslice((cx - 18, hy + 4, cx + 18, hy + 30), 0, 180, fill=(220, 38, 38, 255), outline=(15, 23, 42, 255), width=3)
        d.ellipse((size - 56, 8, size - 8, 56), fill=(22, 163, 74, 255), outline=(255, 255, 255, 255), width=3)
        d.text((size - 45, 15), "TP", fill=(255, 255, 255, 255), font=_font(20, True))
    return im


def _draw_knowledge_card(card_w: int, card_h: int, progress: float, title: str, subtitle: str, bullets: list[str]) -> Image.Image:
    im = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((14, 18, card_w - 6, card_h - 6), radius=34, fill=(15, 23, 42, 120))
    d.rounded_rectangle((6, 6, card_w - 14, card_h - 14), radius=34, fill=(255, 255, 255, 252), outline=(37, 99, 235, 255), width=5)
    d.rounded_rectangle((6, 6, card_w - 14, 124), radius=34, fill=(15, 23, 42, 255))
    d.rectangle((6, 86, card_w - 14, 124), fill=(15, 23, 42, 255))
    d.text((38, 22), subtitle, fill=(56, 189, 248, 255), font=_font(20, True))
    d.text((38, 56), title, fill=(255, 255, 255, 255), font=_font(34, True))

    y = 152
    f_body = _font(25, False)
    for b in bullets[:4]:
        d.ellipse((38, y + 9, 50, y + 21), fill=(16, 185, 129, 255))
        words, line, lines = b.split(), "", []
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

    bx0, by0, bx1, by1 = 44, y + 10, card_w - 54, card_h - 92
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=20, fill=(248, 250, 252, 255), outline=(203, 213, 225, 255), width=3)
    p0, p1 = (bx0 + 60, by1 - 35), (bx0 + 185, by0 + 130)
    d.line((p0, p1), fill=(22, 163, 74, 255), width=6)
    f_res = ((bx0 + 185, by0 + 130), (bx0 + 365, by0 + 162))
    f_sup = ((bx0 + 205, by0 + 200), (bx0 + 360, by0 + 226))
    d.polygon([f_res[0], f_res[1], f_sup[1], f_sup[0]], fill=(251, 191, 36, 95))
    d.line(f_res, fill=(15, 23, 42, 255), width=4)
    d.line(f_sup, fill=(15, 23, 42, 255), width=4)
    b_end = (bx1 - 65, by0 + 48)
    d.line((f_res[1], b_end), fill=(37, 99, 235, 255), width=6)
    d.line(((bx0 + 350, by0 + 48), (bx1 - 30, by0 + 48)), fill=(22, 163, 74, 255), width=3)
    d.text((bx1 - 165, by0 + 14), "TARGET", fill=(22, 163, 74, 255), font=_font(22, True))

    pts = [p0, p1, f_res[1], b_end]
    seg_f = min(len(pts) - 1.001, max(0.0, progress * (len(pts) - 1)))
    si, sf = int(seg_f), seg_f - int(seg_f)
    px = int(pts[si][0] + (pts[si + 1][0] - pts[si][0]) * sf)
    py = int(pts[si][1] + (pts[si + 1][1] - pts[si][1]) * sf)
    d.ellipse((px - 11, py - 11, px + 11, py + 11), fill=(236, 72, 153, 230), outline=(255, 255, 255, 255), width=3)
    d.line(((px + 6, py + 6), (px + 72, py + 56)), fill=(30, 41, 59, 255), width=10)
    d.line(((px + 6, py + 6), (px + 20, py + 17)), fill=(236, 72, 153, 255), width=10)
    d.text((44, card_h - 68), "cxtungai.github.io/SecondBrain", fill=(37, 99, 235, 255), font=_font(24, True))
    return im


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
    dash: int = 14,
    gap: int = 10,
    progress: float = 1.0,
) -> tuple[int, int]:
    x1, y1 = p1
    x2, y2 = p2
    ex, ey = x1 + (x2 - x1) * progress, y1 + (y2 - y1) * progress
    dist = math.hypot(ex - x1, ey - y1)
    if dist < 1:
        return int(ex), int(ey)
    dx, dy = (ex - x1) / dist, (ey - y1) / dist
    cur = 0.0
    while cur < dist:
        nxt = min(dist, cur + dash)
        cv2.line(canvas, (int(x1 + dx * cur), int(y1 + dy * cur)), (int(x1 + dx * nxt), int(y1 + dy * nxt)), color, thickness, cv2.LINE_AA)
        cur += dash + gap
    return int(ex), int(ey)


def _draw_particles(canvas: np.ndarray, cx: int, cy: int, age: float, seed: int = 1) -> None:
    if age < 0.0 or age > 0.75:
        return
    rng = np.random.default_rng(seed)
    colors = [(235, 99, 37), (124, 58, 237), (34, 197, 94), (245, 158, 11), (236, 72, 153)]
    alpha = max(0.0, 1.0 - age / 0.75)
    for i in range(18):
        ang, spd = rng.uniform(0, math.pi * 2), rng.uniform(45, 170)
        r = max(2, int(rng.uniform(4, 8) * alpha))
        px = int(cx + math.cos(ang) * spd * age)
        py = int(cy + math.sin(ang) * spd * age + 40 * age * age)
        cv2.circle(canvas, (px, py), r, colors[i % len(colors)], -1, cv2.LINE_AA)


def _synth_electronic_beat(out_wav: Path, duration: float = 24.0, drop_time: float = 16.0) -> None:
    sr = 44100
    n = int(sr * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    sig = np.zeros(n, dtype=np.float64)
    bpm = 128.0
    beat_sec = 60.0 / bpm
    for f in (110.0, 164.81, 220.0, 261.63):
        sig += 0.04 * np.sin(2 * np.pi * f * t)
    for b in range(int(duration / beat_sec)):
        bt = b * beat_sec
        idx0 = int(bt * sr)
        if bt < drop_time - 2.0:
            kl = int(0.18 * sr)
            if idx0 + kl < n:
                kt = np.linspace(0, 0.18, kl, endpoint=False)
                sig[idx0 : idx0 + kl] += 0.24 * np.exp(-kt * 16) * np.sin(2 * np.pi * (110 * np.exp(-kt * 22) + 42) * kt)
        elif bt < drop_time:
            for sub in range(2):
                s0 = idx0 + int(sub * beat_sec * 0.5 * sr)
                sl = int(0.08 * sr)
                if s0 + sl < n:
                    st = np.linspace(0, 0.08, sl, endpoint=False)
                    sig[s0 : s0 + sl] += 0.20 * np.exp(-st * 30) * np.random.default_rng(b * 10 + sub).uniform(-1, 1, sl)
        else:
            kl = int(0.24 * sr)
            if idx0 + kl < n:
                kt = np.linspace(0, 0.24, kl, endpoint=False)
                sig[idx0 : idx0 + kl] += 0.56 * np.exp(-kt * 11) * np.sin(2 * np.pi * (145 * np.exp(-kt * 24) + 44) * kt)
            h0 = idx0 + int(0.5 * beat_sec * sr)
            hl = int(0.05 * sr)
            if h0 + hl < n:
                ht = np.linspace(0, 0.05, hl, endpoint=False)
                sig[h0 : h0 + hl] += 0.13 * np.exp(-ht * 55) * np.random.default_rng(900 + b).uniform(-1, 1, hl)
            arp = [220.0, 261.63, 329.63, 392.0]
            al = int(beat_sec * 0.85 * sr)
            if idx0 + al < n:
                at = np.linspace(0, beat_sec * 0.85, al, endpoint=False)
                sig[idx0 : idx0 + al] += 0.13 * np.exp(-at * 6) * np.sign(np.sin(2 * np.pi * arp[b % 4] * at))
    r0, r1 = int(max(0.0, drop_time - 2.2) * sr), int(drop_time * sr)
    if r1 > r0:
        rt = np.linspace(0, (r1 - r0) / sr, r1 - r0, endpoint=False)
        sig[r0:r1] += 0.13 * (rt / ((r1 - r0) / sr)) * np.sin(2 * np.pi * (200.0 + 700.0 * (rt / ((r1 - r0) / sr)) ** 2) * rt)
    for pt in (1.5, 4.2, 6.8, 9.2, 11.4, 16.0, 20.2):
        p0, pl = int(pt * sr), int(0.06 * sr)
        if p0 + pl < n:
            pa = np.linspace(0, 0.06, pl, endpoint=False)
            sig[p0 : p0 + pl] += 0.22 * np.exp(-pa * 60) * np.sin(2 * np.pi * 880 * pa)
    fade = int(1.2 * sr)
    sig[-fade:] *= np.linspace(1.0, 0.0, fade)
    pcm = (np.clip(sig / (np.max(np.abs(sig)) + 1e-6) * 0.85, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def render_chart_replay(
    out_mp4: Path,
    symbol: str = "ETHUSDT",
    interval: str = "1h",
    theme: str = "tradingview_light",
    title: str = "",
    bullets: list[str] | None = None,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Path:
    """Render authentic TradingView-style 9:16 video using real historical Binance OHLCV candles."""
    candles, meta = _fetch_real_binance_setup(symbol=symbol, interval=interval)
    if not title:
        title = f"{meta['symbol']} ({meta['interval'].upper()}) • CỜ TĂNG +{meta['pole_pct']:.1f}%"
    if bullets is None:
        bullets = [
            f"Dữ liệu thật {meta['symbol']} khung {meta['interval'].upper()} ({meta['date_label']}): cán cờ +{meta['pole_pct']:.1f}%.",
            "Nhịp tích lũy hẹp trong kênh song song, khối lượng giảm rõ rệt.",
            f"Phá vỡ cạnh trên tại {meta['entry_price']:,.1f} → mục tiêu {meta['target_price']:,.1f} (R:R ≈ {meta['rr_ratio']:.1f}:1).",
            "Nội dung minh họa kiến thức, không phải khuyến nghị đầu tư.",
        ]

    is_light = theme == "tradingview_light"
    duration = 24.0
    total_frames = int(duration * fps)

    # High-res TradingView Chart Window (1960 x 1380) so pan/zoom stays ultra-crisp!
    CW, CH = 1960, 1380
    PAD_L, PAD_R, PAD_T, PAD_B = 90, 185, 110, 120
    plot_w = CW - PAD_L - PAD_R
    plot_h = CH - PAD_T - PAD_B

    all_highs = [c[2] for c in candles] + [meta["target_price"]]
    all_lows = [c[3] for c in candles] + [meta["stop_price"]]
    p_range = max(all_highs) - min(all_lows)
    p_min = min(all_lows) - p_range * 0.14
    p_max = max(all_highs) + p_range * 0.12
    v_max = max(c[5] for c in candles) or 1.0
    n_bars = len(candles)
    bar_step = plot_w / max(1, n_bars + 2)
    bar_w = max(5, int(bar_step * 0.62))

    def to_xy(idx: float, price: float) -> tuple[int, int]:
        x = int(PAD_L + (idx + 1.0) * bar_step)
        y = int(PAD_T + plot_h - ((price - p_min) / (p_max - p_min)) * plot_h)
        return x, y

    # Theme palette (exact TradingView Light vs Dark colors in BGR!)
    bg_col = (255, 255, 255) if is_light else (28, 22, 19)
    grid_col = (240, 236, 232) if is_light else (46, 38, 32)
    axis_txt = (90, 85, 80) if is_light else (180, 175, 170)
    bull_col = (154, 166, 38) if is_light else (154, 166, 38)   # TradingView #26a69a teal-green!
    bear_col = (80, 83, 239) if is_light else (80, 83, 239)     # TradingView #ef5350 coral-red!
    line_dark = (35, 30, 25) if is_light else (240, 244, 248)

    # Pre-render static TradingView chart chrome (grid, price axis, time axis, top toolbar, watermark)
    base_chart = np.full((CH, CW, 3), bg_col, dtype=np.uint8)
    # Grid & right price axis ticks
    for gi in range(7):
        frac = gi / 6.0
        gy = int(PAD_T + frac * plot_h)
        price_val = p_max - frac * (p_max - p_min)
        cv2.line(base_chart, (PAD_L, gy), (CW - PAD_R, gy), grid_col, 1)
        cv2.putText(base_chart, f"{price_val:,.2f}", (CW - PAD_R + 14, gy + 7), cv2.FONT_HERSHEY_SIMPLEX, 0.72, axis_txt, 2, cv2.LINE_AA)

    # Vertical grid & real UTC timestamps on bottom axis
    step_t = max(4, n_bars // 6)
    for idx in range(0, n_bars, step_t):
        gx, _ = to_xy(idx, p_min)
        cv2.line(base_chart, (gx, PAD_T), (gx, CH - PAD_B), grid_col, 1)
        lbl = datetime.datetime.fromtimestamp(candles[idx][0], datetime.timezone.utc).strftime("%d %b %H:%M")
        cv2.putText(base_chart, lbl, (gx - 58, CH - PAD_B + 42), cv2.FONT_HERSHEY_SIMPLEX, 0.65, axis_txt, 2, cv2.LINE_AA)

    # Axis borders
    border_c = (210, 206, 202) if is_light else (65, 58, 52)
    cv2.line(base_chart, (CW - PAD_R, PAD_T), (CW - PAD_R, CH - PAD_B), border_c, 2)
    cv2.line(base_chart, (PAD_L, CH - PAD_B), (CW - PAD_R, CH - PAD_B), border_c, 2)

    # Top TradingView Toolbar
    cv2.line(base_chart, (0, PAD_T - 12), (CW, PAD_T - 12), border_c, 2)
    cv2.putText(base_chart, f"{meta['symbol']}  |  {meta['interval'].upper()}  |  {meta['exchange']}  |  Replay", (40, 64), cv2.FONT_HERSHEY_DUPLEX, 0.95, line_dark, 2, cv2.LINE_AA)
    cv2.putText(base_chart, "TradingView Chart Style  •  SecondBrain", (CW - 580, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.72, axis_txt, 2, cv2.LINE_AA)

    # Subtle center watermark
    wm_ov = base_chart.copy()
    cv2.putText(wm_ov, f"{meta['symbol']} {meta['interval'].upper()}", (CW // 2 - 280, CH // 2 - 20), cv2.FONT_HERSHEY_DUPLEX, 2.4, (205, 205, 210) if is_light else (52, 48, 44), 4, cv2.LINE_AA)
    cv2.putText(wm_ov, "SECONDBRAIN RESEARCH", (CW // 2 - 220, CH // 2 + 55), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (210, 210, 215) if is_light else (48, 44, 40), 2, cv2.LINE_AA)
    base_chart = cv2.addWeighted(wm_ov, 0.45, base_chart, 0.55, 0)

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    raw_mp4 = out_mp4.parent / "_tv_replay_raw.mp4"
    wav_path = out_mp4.parent / "_tv_replay_beat.wav"
    _synth_electronic_beat(wav_path, duration=duration, drop_time=16.0)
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
        chart = base_chart.copy()

        # Bar Replay reveals real post-breakout candles at t >= 16.0s!
        if t < 16.0:
            vis_candles = meta["breakout_idx"]
        else:
            rp = _ease_in_out((t - 16.0) / 4.2)
            vis_candles = min(n_bars, meta["breakout_idx"] + int(rp * (n_bars - meta["breakout_idx"])))

        # Draw real Volume histogram at bottom of plot
        vol_h_max = int(plot_h * 0.16)
        vol_ov = chart.copy()
        for i in range(vis_candles):
            _, o, _, _, c, v = candles[i]
            x, _ = to_xy(i, p_min)
            vh = int((v / v_max) * vol_h_max)
            vcol = bull_col if c >= o else bear_col
            cv2.rectangle(vol_ov, (x - bar_w // 2, CH - PAD_B - vh), (x + bar_w // 2, CH - PAD_B - 1), vcol, -1)
        chart = cv2.addWeighted(vol_ov, 0.28, chart, 0.72, 0)

        # Draw real OHLC candlesticks
        for i in range(vis_candles):
            _, o, h, l, c, _ = candles[i]
            x, y_o = to_xy(i, o)
            _, y_c = to_xy(i, c)
            _, y_h = to_xy(i, h)
            _, y_l = to_xy(i, l)
            col = bull_col if c >= o else bear_col
            cv2.line(chart, (x, y_h), (x, y_l), col, 2, cv2.LINE_AA)
            y0, y1 = min(y_o, y_c), max(y_o, y_c)
            if y1 - y0 < 3:
                y1 = y0 + 3
            cv2.rectangle(chart, (x - bar_w // 2, y0), (x + bar_w // 2, y1), col, -1)

        # Live last-candle price tag on right price axis (authentic TradingView!)
        last_c = candles[vis_candles - 1]
        _, ly = to_xy(vis_candles - 1, last_c[4])
        p_col = bull_col if last_c[4] >= last_c[1] else bear_col
        cv2.line(chart, (PAD_L, ly), (CW - PAD_R, ly), p_col, 1, cv2.LINE_AA)
        cv2.rectangle(chart, (CW - PAD_R, ly - 18), (CW - 8, ly + 18), p_col, -1)
        cv2.putText(chart, f"{last_c[4]:,.2f}", (CW - PAD_R + 10, ly + 7), cv2.FONT_HERSHEY_SIMPLEX, 0.68, (255, 255, 255), 2, cv2.LINE_AA)

        # Live OHLC status strip top-left
        ohlc_txt = f"O {last_c[1]:,.2f}   H {last_c[2]:,.2f}   L {last_c[3]:,.2f}   C {last_c[4]:,.2f}"
        cv2.putText(chart, ohlc_txt, (PAD_L + 10, PAD_T + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.68, p_col, 2, cv2.LINE_AA)

        cursor_pos: tuple[int, int] | None = None

        # Phase 1 (0.4 - 2.4s): Trace real flagpole
        if t >= 0.4:
            p = _ease_in_out((t - 0.4) / 1.8)
            cx, cy = _draw_dashed_line(chart, pole_p0, pole_p1, line_dark, thickness=4, progress=p)
            if t < 2.2:
                cursor_pos = (cx, cy)

        # Phase 2 (2.2 - 5.2s): Trace zig-zag flag swings
        if t >= 2.2:
            total_s = len(swings_xy) - 1
            sp = _ease_in_out((t - 2.2) / 2.8) * total_s
            for si in range(total_s):
                if sp >= si:
                    seg_p = min(1.0, sp - si)
                    cx, cy = _draw_dashed_line(chart, swings_xy[si], swings_xy[si + 1], line_dark, thickness=4, progress=seg_p)
                    if seg_p < 1.0:
                        cursor_pos = (cx, cy)
                    elif t - (2.2 + ((si + 1) / total_s) * 2.8) < 0.65:
                        _draw_particles(chart, swings_xy[si + 1][0], swings_xy[si + 1][1], t - (2.2 + ((si + 1) / total_s) * 2.8), seed=30 + si)

        # Phase 3 (4.8 - 6.8s): Flag Resistance & Support channel + warm beige/gold fill (TradingView viral style!)
        if t >= 4.8:
            rp = _ease_in_out((t - 4.8) / 1.1)
            poly = np.array([res_p0, res_p1, sup_p1, sup_p0], dtype=np.int32)
            ov = chart.copy()
            cv2.fillPoly(ov, [poly], (170, 215, 245) if is_light else (115, 22, 128))
            chart = cv2.addWeighted(ov, 0.45 * rp, chart, 1.0 - 0.45 * rp, 0)
            rx, ry = int(res_p0[0] + (res_p1[0] - res_p0[0]) * rp), int(res_p0[1] + (res_p1[1] - res_p0[1]) * rp)
            sx, sy = int(sup_p0[0] + (sup_p1[0] - sup_p0[0]) * rp), int(sup_p0[1] + (sup_p1[1] - sup_p0[1]) * rp)
            cv2.line(chart, res_p0, (rx, ry), (35, 35, 190) if is_light else (62, 255, 168), 5, cv2.LINE_AA)
            cv2.line(chart, sup_p0, (sx, sy), (35, 35, 190) if is_light else (0, 230, 255), 5, cv2.LINE_AA)
            if rp > 0.55:
                cv2.putText(chart, "Resistance Line", (res_p0[0] + 40, res_p0[1] - 18), cv2.FONT_HERSHEY_DUPLEX, 0.85, (35, 35, 190) if is_light else (180, 255, 200), 2, cv2.LINE_AA)
                cv2.putText(chart, "Support Line", (sup_p0[0] + 20, sup_p0[1] + 38), cv2.FONT_HERSHEY_DUPLEX, 0.85, (35, 35, 190) if is_light else (180, 245, 255), 2, cv2.LINE_AA)

        # Phase 4 (6.4 - 11.8s): TradingView Long Position Tool + 100% Target Projection!
        if t >= 6.4:
            ep = _ease_out_back((t - 6.4) / 0.6)
            cv2.circle(chart, entry_xy, int(18 * min(1.15, ep)), (45, 28, 175), -1, cv2.LINE_AA)
            cv2.circle(chart, entry_xy, int(24 * min(1.15, ep)), (255, 255, 255), 3, cv2.LINE_AA)
            bx0, by0 = entry_xy[0] + 30, entry_xy[1] - 24
            bx1, by1 = bx0 + int(235 * min(1.0, ep)), by0 + 48
            cv2.rectangle(chart, (bx0, by0), (bx1, by1), (45, 28, 175), -1)
            if ep > 0.6:
                cv2.putText(chart, "ENTRY LONG", (bx0 + 18, by0 + 34), cv2.FONT_HERSHEY_DUPLEX, 0.88, (255, 255, 255), 2, cv2.LINE_AA)
            _draw_particles(chart, entry_xy[0], entry_xy[1], t - 6.4, seed=77)

        if t >= 8.0:
            zp = _ease_in_out((t - 8.0) / 1.2)
            box_r = int(entry_xy[0] + (target_xy[0] + 90 - entry_xy[0]) * zp)
            ov = chart.copy()
            # Authentic TradingView Long Position translucent green target + red stop-loss zones!
            cv2.rectangle(ov, (entry_xy[0], target_xy[1]), (box_r, entry_xy[1]), (165, 215, 130), -1)
            cv2.rectangle(ov, (entry_xy[0], entry_xy[1]), (box_r, stop_xy[1]), (160, 155, 245), -1)
            chart = cv2.addWeighted(ov, 0.34, chart, 0.66, 0)
            cv2.line(chart, (entry_xy[0], target_xy[1]), (box_r, target_xy[1]), (100, 165, 30), 4, cv2.LINE_AA)
            cv2.line(chart, (entry_xy[0], stop_xy[1]), (box_r, stop_xy[1]), (70, 70, 225), 4, cv2.LINE_AA)
            if zp > 0.55:
                cv2.putText(chart, f"TARGET ({meta['target_price']:,.1f})", (entry_xy[0] + 18, target_xy[1] - 14), cv2.FONT_HERSHEY_DUPLEX, 0.82, (80, 140, 20), 2, cv2.LINE_AA)
                cv2.putText(chart, f"STOP-LOSS ({meta['stop_price']:,.1f})", (entry_xy[0] + 18, stop_xy[1] + 34), cv2.FONT_HERSHEY_DUPLEX, 0.82, (60, 60, 210), 2, cv2.LINE_AA)
            # Measured distance vertical arrow
            mx = entry_xy[0] - 26
            cv2.arrowedLine(chart, (mx, entry_xy[1]), (mx, target_xy[1]), (210, 95, 35), 4, cv2.LINE_AA, tipLength=0.05)
            cv2.putText(chart, f"R:R {meta['rr_ratio']:.1f}", (mx - 125, (entry_xy[1] + target_xy[1]) // 2), cv2.FONT_HERSHEY_DUPLEX, 0.78, (210, 95, 35), 2, cv2.LINE_AA)
            # Projected breakout dashed arrow
            cx, cy = _draw_dashed_line(chart, entry_xy, target_xy, (90, 90, 95) if is_light else (235, 240, 245), thickness=4, progress=zp)
            if t < 9.5:
                cursor_pos = (cx, cy)

        # Target hit particles (~t=20.0s)
        if t >= 20.0:
            _draw_particles(chart, target_xy[0], target_xy[1], t - 20.0, seed=99)
            _draw_particles(chart, target_xy[0] - 70, target_xy[1] + 15, t - 20.15, seed=101)

        if cursor_pos:
            _draw_cursor(chart, cursor_pos[0], cursor_pos[1])

        # --- Smooth Camera Pan/Zoom over the crisp TradingView Window ---
        if t < 2.4:
            cam_x, cam_y, zoom = pole_p0[0] + 140, (pole_p0[1] + pole_p1[1]) // 2, 1.18
        elif t < 6.4:
            p = _ease_in_out((t - 2.4) / 3.2)
            cam_x = (pole_p0[0] + 140) + ((res_p0[0] + res_p1[0]) // 2 - (pole_p0[0] + 140)) * p
            cam_y = ((pole_p0[1] + pole_p1[1]) // 2) + ((res_p0[1] + sup_p1[1]) // 2 - (pole_p0[1] + pole_p1[1]) // 2) * p
            zoom = 1.18 - 0.12 * p
        elif t < 16.0:
            p = _ease_in_out((t - 6.4) / 2.6)
            tx = (entry_xy[0] + target_xy[0]) // 2 + 40
            ty = (target_xy[1] + stop_xy[1]) // 2
            cam_x = ((res_p0[0] + res_p1[0]) // 2) + (tx - (res_p0[0] + res_p1[0]) // 2) * p
            cam_y = ((res_p0[1] + sup_p1[1]) // 2) + (ty - (res_p0[1] + sup_p1[1]) // 2) * p
            zoom = 1.06 - 0.14 * p
        else:
            p = _ease_in_out((t - 16.0) / 4.2)
            tx = (entry_xy[0] + target_xy[0]) // 2 + 40
            ty = (target_xy[1] + stop_xy[1]) // 2
            cam_x = tx + (target_xy[0] - 40 - tx) * p
            cam_y = ty + (target_xy[1] + 90 - ty) * p
            zoom = 0.92 + 0.16 * p

        # Crop/zoom TradingView chart neatly into a floating rounded card inside the 1080x1920 vertical canvas!
        card_w, card_h = 1004, 1280
        half_w, half_h = (card_w / 2.0) / zoom, (card_h / 2.0) / zoom
        cam_x = max(half_w, min(CW - half_w, cam_x))
        cam_y = max(half_h, min(CH - half_h, cam_y))
        src = np.float32([
            [cam_x - half_w, cam_y - half_h],
            [cam_x + half_w, cam_y - half_h],
            [cam_x + half_w, cam_y + half_h],
            [cam_x - half_w, cam_y + half_h],
        ])
        dst = np.float32([[0, 0], [card_w, 0], [card_w, card_h], [0, card_h]])
        crop = cv2.warpPerspective(chart, cv2.getPerspectiveTransform(src, dst), (card_w, card_h), flags=cv2.INTER_LANCZOS4)

        # Build vertical 1080x1920 frame (soft light gray studio canvas for TradingView Light, dark slate for Dark)
        outer_bg = (229, 231, 235) if is_light else (15, 23, 42)
        pil_frame = Image.new("RGBA", (width, height), (*outer_bg, 255))
        draw = ImageDraw.Draw(pil_frame)

        # Elevated rounded chart window with soft drop shadow
        cx0, cy0 = (width - card_w) // 2, 226
        draw.rounded_rectangle((cx0 + 10, cy0 + 14, cx0 + card_w + 10, cy0 + card_h + 14), radius=30, fill=(15, 23, 42, 48))
        crop_pil = Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)).convert("RGBA")
        mask = Image.new("L", (card_w, card_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, card_w, card_h), radius=28, fill=255)
        pil_frame.paste(crop_pil, (cx0, cy0), mask)
        draw.rounded_rectangle((cx0, cy0, cx0 + card_w, cy0 + card_h), radius=28, outline=(203, 213, 225, 255) if is_light else (51, 65, 85, 255), width=3)

        # Top crisp title bar
        draw.rounded_rectangle((38, 84, width - 38, 192), radius=24, fill=(15, 23, 42, 245), outline=(37, 99, 235, 255), width=3)
        draw.text((70, 102), f"BIỂU ĐỒ THẬT {meta['exchange']} • {meta['date_label']}", fill=(56, 189, 248, 255), font=_font(20, True))
        draw.text((70, 134), title, fill=(255, 255, 255, 255), font=_font(33, True))

        # Expressive Trader Character Reaction (bottom)
        if t < 6.4:
            mood, react_txt, react_col = "thinking", "Dò cấu trúc nến thật...", (14, 165, 233, 255)
        elif t < 11.8:
            mood, react_txt, react_col = "alert", f"Entry {meta['entry_price']:,.1f} | R:R {meta['rr_ratio']:.1f}:1", (236, 72, 153, 255)
        elif t < 16.0:
            mood, react_txt, react_col = "explain", "Quy tắc từ SecondBrain", (124, 58, 237, 255)
        elif t < 20.0:
            mood, react_txt, react_col = "alert", "Bar Replay: Phá vỡ thật!", (245, 158, 11, 255)
        else:
            mood, react_txt, react_col = "celebrate", f"CHẠM TARGET {meta['target_price']:,.1f}!", (22, 163, 74, 255)

        char_im = _draw_trader_character(mood, size=200, bounce=(t * 1.4) % 1.0)
        pil_frame.alpha_composite(char_im, (42, height - 355))
        draw.rounded_rectangle((256, height - 295, width - 42, height - 210), radius=24, fill=(15, 23, 42, 242), outline=react_col, width=4)
        draw.text((286, height - 270), react_txt, fill=(255, 255, 255, 255), font=_font(31, True))
        draw.text((258, height - 188), "Ghi chú đầy đủ tại cxtungai.github.io/SecondBrain", fill=(71, 85, 105, 255) if is_light else (148, 163, 184, 255), font=_font(23, True))

        # Mid-video SecondBrain Knowledge Card (11.8s -> 15.8s)
        if 11.8 <= t <= 15.8:
            kw, kh = 860, 1020
            card_im = _draw_knowledge_card(
                kw,
                kh,
                (t - 12.1) / 3.3,
                "MÔ HÌNH CỜ TĂNG • BULLISH FLAG",
                f"SECONDBRAIN • DỮ LIỆU THẬT {meta['symbol']} {meta['interval'].upper()}",
                bullets,
            )
            if t < 12.25:
                sc = _ease_out_back((t - 11.8) / 0.45)
                x_off = int((1.0 - min(1.0, sc)) * -320)
            elif t > 15.4:
                op = _ease_in_out((t - 15.4) / 0.4)
                sc = max(0.2, 1.0 - 0.6 * op)
                x_off = int(op * 750)
            else:
                sc, x_off = 1.0, 0
            nw, nh = max(40, int(kw * sc)), max(40, int(kh * sc))
            dim = Image.new("RGBA", (width, height), (15, 23, 42, 115))
            pil_frame = Image.alpha_composite(pil_frame, dim)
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
    parser = argparse.ArgumentParser(description="Render authentic TradingView-style 9:16 chart replay video from real OHLCV candles.")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument("--symbol", default="ETHUSDT", help="Binance symbol (e.g. ETHUSDT, SOLUSDT, BTCUSDT)")
    parser.add_argument("--interval", default="1h", help="Timeframe (15m, 1h, 4h)")
    parser.add_argument("--theme", choices=["tradingview_light", "dark_neon"], default="tradingview_light")
    parser.add_argument("--title", default="", help="Optional custom title")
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

    out_path = render_chart_replay(
        Path(args.out).expanduser().resolve(),
        symbol=args.symbol,
        interval=args.interval,
        theme=args.theme,
        title=args.title,
        bullets=bullets,
        fps=args.fps,
    )
    print(f"OK rendered real TradingView chart_replay ({args.symbol} {args.interval}, {args.theme}) -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
