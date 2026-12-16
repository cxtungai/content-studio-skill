#!/usr/bin/env python3
"""Render authentic TradingView 9:16 chart-replay videos powered by TradingView's official
Lightweight Charts engine + REAL historical OHLCV data (BTC/USDT via Binance, XAU/USD via Yahoo Finance)
+ exact priceToCoordinate/timeToCoordinate alignment + Bar Replay + character reactions + SecondBrain card.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import wave
from bisect import bisect_right
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/tahomabd.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
_FONT_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = _FONT_BOLD_CANDIDATES if bold else _FONT_REG_CANDIDATES
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def _ease_out_back(t: float) -> float:
    t = max(0.0, min(1.0, t))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


_TF_LADDER = ["1d", "4h", "1h", "15m", "5m"]
_INTERVAL_SECONDS = {"1d": 86400, "4h": 14400, "1h": 3600, "15m": 900, "5m": 300}
_YF_RANGES = {"1d": "2y", "1h": "60d", "15m": "60d", "5m": "30d"}


def _parse_date_ts(date_str: str, end_of_day: bool = False) -> int:
    """Parse YYYY-MM-DD or DD/MM/YYYY into UTC epoch seconds."""
    s = date_str.strip()
    fmt = "%d/%m/%Y" if "/" in s else "%Y-%m-%d"
    dt = datetime.datetime.strptime(s, fmt).replace(tzinfo=datetime.timezone.utc)
    if end_of_day:
        dt += datetime.timedelta(hours=23, minutes=59, seconds=59)
    return int(dt.timestamp())


def _fetch_real_ohlcv(
    symbol: str = "BTCUSDT",
    interval: str = "15m",
    start_date: str = "",
    end_date: str = "",
) -> tuple[list[tuple[int, float, float, float, float, float]], str, str]:
    """Fetch real OHLCV candles from Binance (crypto) or Yahoo Finance (XAUUSD / stocks)."""
    sym = symbol.upper().replace("/", "")
    if bool(start_date) != bool(end_date):
        raise ValueError("Cần cả ngày bắt đầu và kết thúc.")
    if start_date and _parse_date_ts(start_date) > _parse_date_ts(end_date):
        raise ValueError("Khoảng ngày bị đảo ngược.")
    if sym in ("XAUUSD", "GOLD", "GC=F"):
        yf_sym = "GC=F"
        if interval not in _YF_RANGES:
            raise ValueError(f"Yahoo Finance không hỗ trợ khung {interval} cho {yf_sym}")
        if start_date and end_date:
            p1, p2 = _parse_date_ts(start_date), _parse_date_ts(end_date, end_of_day=True)
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_sym}?period1={p1}&period2={p2}&interval={interval}"
        else:
            rng = _YF_RANGES[interval]
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_sym}?range={rng}&interval={interval}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        yj = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())["chart"]["result"][0]
        ts = yj["timestamp"]
        q = yj["indicators"]["quote"][0]
        ks = [
            (int(ts[k]), float(q["open"][k]), float(q["high"][k]), float(q["low"][k]), float(q["close"][k]), float(q["volume"][k] or 0.0))
            for k in range(len(ts))
            if q["open"][k] is not None and q["close"][k] is not None and q["high"][k] is not None and q["low"][k] is not None
        ]
        if len(ks) != len(ts) or any(a[0] >= b[0] for a, b in zip(ks, ks[1:])):
            raise ValueError("Dữ liệu Yahoo thiếu OHLC, trùng nến hoặc sai thứ tự.")
        return ks, "GC=F (Gold futures)", "COMEX / YAHOO FINANCE"

    if start_date and end_date:
        t1_ms = _parse_date_ts(start_date) * 1000
        t2_ms = _parse_date_ts(end_date, end_of_day=True) * 1000
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval={interval}&startTime={t1_ms}&endTime={t2_ms}&limit=1000"
    else:
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval={interval}&limit=1000"
    req = urllib.request.Request(url, headers={"User-Agent": "content-studio-skill/3.2"})
    raw = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())
    if start_date and (not raw or raw[0][0] > t1_ms or raw[-1][6] < t2_ms):
        raise ValueError("Binance không trả đủ khoảng yêu cầu. Giới hạn 1.000 nến; rút ngắn khoảng hoặc tăng khung.")
    if any(a[6] + 1 != b[0] for a, b in zip(raw, raw[1:])):
        raise ValueError("Thiếu nến trong chuỗi Binance.")
    if raw and raw[-1][6] >= datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000:
        raw.pop()
    ks = [(int(r[0]) // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])) for r in raw]
    disp = f"{sym[:-4]}/{sym[-4:]}" if sym.endswith("USDT") else sym
    return ks, disp, "BINANCE"


def _line_price(line, i):
    (a, x), (b, y) = line
    if a >= b:
        raise ValueError("Hai điểm neo phải khác nhau và theo thứ tự thời gian.")
    return x + (y - x) * (i - a) / (b - a)


def _crosses(ks, line, i):
    return i > 0 and ks[i - 1][4] <= _line_price(line, i - 1) and ks[i][4] > _line_price(line, i)


def _verify_events(ks, meta):
    bi = meta["breakout_idx"]
    ei = meta.get("entry_idx", bi)
    simulated = meta.get("simulated", False)
    entry, stop, target = (meta[k + "_price"] for k in ("entry", "stop", "target"))
    if not (0 < stop < entry < target < math.inf):
        raise ValueError("Cần 0 < stop < entry < target.")
    if not (0 < bi < len(ks) and 0 < ei < len(ks)):
        raise ValueError("Mốc phá vỡ hoặc vào lệnh ngoài dữ liệu.")
    if not ks[ei][3] <= entry <= ks[ei][2]:
        raise ValueError("Giá vào lệnh ngoài biên nến entry.")
    if not _crosses(ks, meta["res_line"], bi):
        raise ValueError("Nến breakout không đóng vượt kháng cự từ bên dưới.")
    if not simulated:
        for i in range(meta["pole_top"][0], bi):
            lower, upper = _line_price(meta["sup_line"], i), _line_price(meta["res_line"], i)
            if lower >= upper or not all(lower <= p <= upper for p in (ks[i][1], ks[i][4])):
                raise ValueError(f"Biên cờ sai hoặc cắt thân nến tại chỉ số {i}.")
    # Entry is confirmed at candle close. If both levels hit on the same
    # subsequent bar OHLC cannot establish which came first: do not claim a win.
    hit = stopped = None
    for i in range(ei + 1, len(ks)):
        if ks[i][3] <= stop:
            stopped = i
            break
        if ks[i][2] >= target:
            hit = i
            break
    meta.update(simulated=simulated, flag_breakout_idx=None if simulated else bi,
                entry_idx=ei, target_hit_idx=hit, stop_hit_idx=stopped)
    meta.setdefault("neckline_breakout_idx", None)
    return ks, meta


def _fit_exact_channel(
    ks: list[tuple[int, float, float, float, float, float]],
    top_idx: int,
    brk_idx: int,
    pole_h: float,
) -> dict[str, Any] | None:
    """Fit exact tangent Resistance (upper highs) & Support (lower lows) trendlines with zero candle violation."""
    seg = ks[top_idx:brk_idx]
    n = len(seg)
    if n < 14:
        return None
    highs = [b[2] for b in seg]
    lows = [b[3] for b in seg]
    ch_h = max(highs) - min(lows)
    if ch_h <= 1e-9:
        return None
    tol_viol = ch_h * 0.025  # max tiny wick overshoot allowed
    tol_touch = ch_h * 0.085  # distance to count as an exact touch

    # Real local swing highs & lows (window radius=2)
    piv_hi = [0]
    for k in range(2, n - 1):
        if highs[k] >= max(highs[max(0, k - 2) : min(n, k + 3)]):
            if k - piv_hi[-1] >= 3:
                piv_hi.append(k)
    piv_lo: list[int] = []
    for k in range(1, n - 1):
        if lows[k] <= min(lows[max(0, k - 2) : min(n, k + 3)]):
            if not piv_lo or k - piv_lo[-1] >= 3:
                piv_lo.append(k)
    if len(piv_hi) < 2 or len(piv_lo) < 2:
        return None

    # 1. Best Upper Resistance Trendline passing through exact swing highs
    best_res = None
    for idx_a in range(len(piv_hi)):
        a = piv_hi[idx_a]
        if a > 4:
            continue  # must start near flagpole top
        for idx_b in range(idx_a + 1, len(piv_hi)):
            b = piv_hi[idx_b]
            if b - a < max(5, n // 3):
                continue
            slope = (highs[b] - highs[a]) / (b - a)
            # Flag/Wedge resistance must be flat or downward-sloping
            if slope > pole_h * 0.008 or slope < -pole_h * 0.06:
                continue
            # Strictly tangent: NO candle high inside flag pokes noticeably above resistance
            viol = max(highs[k] - (highs[a] + slope * (k - a)) for k in range(n))
            if viol > tol_viol or any(max(bar[1], bar[4]) > highs[a] + slope * (k - a) for k, bar in enumerate(seg)):
                continue
            touches = [p for p in piv_hi if abs(highs[p] - (highs[a] + slope * (p - a))) <= tol_touch]
            if len(touches) < 2:
                continue
            # Prefer more touches, wider span, tighter fit
            r_score = len(touches) * 20.0 + (b - a) * 0.5 - max(0.0, viol) / ch_h * 30.0
            if best_res is None or r_score > best_res[0]:
                best_res = (r_score, a, highs[a], slope, touches)
    if best_res is None:
        return None

    # 2. Best Lower Support Trendline passing through exact swing lows
    _, ra, ry0, r_slope, r_touches = best_res
    best_sup = None
    for idx_c in range(len(piv_lo)):
        c = piv_lo[idx_c]
        for idx_d in range(idx_c + 1, len(piv_lo)):
            d = piv_lo[idx_d]
            if d - c < max(5, n // 3):
                continue
            slope = (lows[d] - lows[c]) / (d - c)
            # Roughly parallel or gently converging with resistance
            if slope > pole_h * 0.015 or slope < -pole_h * 0.06:
                continue
            if abs(slope - r_slope) > pole_h * 0.035:
                continue
            # Strictly tangent: NO candle low inside flag pokes noticeably below support
            viol = max((lows[c] + slope * (k - c)) - lows[k] for k in range(1, n))
            if viol > tol_viol or any(min(bar[1], bar[4]) < lows[c] + slope * (k - c) for k, bar in enumerate(seg)):
                continue
            # Support must stay cleanly below Resistance across entire channel
            gap_start = (ry0 + r_slope * (0 - ra)) - (lows[c] + slope * (0 - c))
            gap_end = (ry0 + r_slope * (n - ra)) - (lows[c] + slope * (n - c))
            if gap_start <= ch_h * 0.25 or gap_end <= ch_h * 0.18:
                continue
            touches = [p for p in piv_lo if abs(lows[p] - (lows[c] + slope * (p - c))) <= tol_touch]
            if len(touches) < 2:
                continue
            s_score = len(touches) * 20.0 + (d - c) * 0.5 - abs(slope - r_slope) / max(1e-6, pole_h) * 250.0
            if best_sup is None or s_score > best_sup[0]:
                best_sup = (s_score, c, lows[c], slope, touches)
    if best_sup is None:
        return None

    _, sc, sy0, s_slope, s_touches = best_sup
    res_at = lambda x: ry0 + r_slope * (x - ra)
    sup_at = lambda x: sy0 + s_slope * (x - sc)

    # 3. Build alternating real zig-zag swings STRICTLY from touched peaks & troughs
    events: list[tuple[int, str, float]] = []
    for p in r_touches:
        events.append((p, "H", highs[p]))
    for p in s_touches:
        events.append((p, "L", lows[p]))
    events.sort(key=lambda e: e[0])

    # Ensure strictly alternating H -> L -> H -> L starting from H at top_idx (0)
    swings_rel: list[tuple[int, float]] = [(0, highs[0])]
    last_kind = "H"
    for idx_e, kind, price in events:
        if idx_e == 0:
            continue
        if kind != last_kind:
            swings_rel.append((idx_e, price))
            last_kind = kind
        else:
            # Keep the more extreme peak/trough if consecutive same-side
            prev_i, prev_p = swings_rel[-1]
            if (kind == "H" and price > prev_p) or (kind == "L" and price < prev_p):
                swings_rel[-1] = (idx_e, price)
    if len(swings_rel) < 4:
        return None
    # End zig-zag cleanly at the exact breakout point on Resistance Line
    entry_val = res_at(n)
    swings_rel.append((n, entry_val))

    return {
        "res_start": (top_idx, res_at(0)),
        "res_end": (brk_idx, entry_val),
        "sup_start": (top_idx + sc, lows[sc]) if sc <= 3 else (top_idx, sup_at(0)),
        "sup_end": (brk_idx, sup_at(n)),
        "entry": entry_val,
        "swings": [(top_idx + r_i, p) for r_i, p in swings_rel],
        "res_touches": [(top_idx + p, highs[p]) for p in r_touches],
        "sup_touches": [(top_idx + p, lows[p]) for p in s_touches],
        "touch_score": len(r_touches) + len(s_touches),
    }


def _find_best_flag_setup(
    ks: list[tuple[int, float, float, float, float, float]],
    disp_symbol: str,
    exchange: str,
    interval: str,
    min_window_bars: int = 65,
) -> tuple[list[tuple[int, float, float, float, float, float]], dict[str, Any]]:
    min_pct_map = {"1d": 0.05, "4h": 0.025, "1h": 0.015, "15m": 0.008, "5m": 0.005}
    min_pct = min_pct_map.get(interval, 0.012)
    if "XAU" in disp_symbol:
        min_pct *= 0.65

    best = None
    for i in range(20, len(ks) - 50):
        for pole_len in range(10, 25):
            p0_low = ks[i][3]
            top_idx = i + pole_len
            p1_high = ks[top_idx][2]
            pole_h = p1_high - p0_low
            if p0_low <= 0 or pole_h / p0_low < min_pct:
                continue
            bulls = sum(1 for k in ks[i : top_idx + 1] if k[4] >= k[1])
            if bulls / (pole_len + 1) < 0.52:
                continue
            for flag_len in range(14, 34):
                brk_idx = top_idx + flag_len
                if brk_idx + 20 >= len(ks):
                    continue
                flag_bars = ks[top_idx + 1 : brk_idx]
                f_low = min(k[3] for k in flag_bars)
                f_high = max(k[2] for k in flag_bars)
                retrace = (p1_high - f_low) / pole_h
                if not (0.15 <= retrace <= 0.55) or f_high > p1_high * 1.005:
                    continue
                ch = _fit_exact_channel(ks, top_idx, brk_idx, pole_h)
                if ch is None:
                    continue
                entry = ch["entry"]
                # Breakout candle must clearly close ABOVE the sloped resistance line
                if ks[brk_idx][4] <= entry * 1.0005:
                    continue
                # Previous candle must still be below/at resistance line
                if not _crosses(ks, (ch["res_start"], ch["res_end"]), brk_idx) or ks[brk_idx][3] > entry:
                    continue
                entry = ks[brk_idx][4]
                stop = f_low - pole_h * 0.06
                target = entry + pole_h * 0.78
                if target <= entry or entry <= stop:
                    continue
                end = min(len(ks), brk_idx + 46)
                if end - brk_idx >= 9:
                    total_bars = end - max(0, i - 20)
                    if total_bars < min_window_bars:
                        continue
                    density_bonus = min(18.0, (pole_len + flag_len) * 0.30)
                    touch_bonus = ch["touch_score"] * 12.0
                    score = (pole_h / p0_low) * 100 - abs(retrace - 0.35) * 30 + density_bonus + touch_bonus
                    if best is None or score > best[0]:
                        best = (score, i, top_idx, brk_idx, end, p0_low, p1_high, entry, stop, target, ch)

    if not best:
        raise RuntimeError(
            f"Không tìm thấy mẫu hình Bullish Flag có đường trendline chạm đúng đỉnh/đáy (>={min_window_bars} nến) trên {disp_symbol} khung {interval}."
        )

    _, i, top_idx, brk_idx, w_end, p0_low, p1_high, entry, stop, target, ch = best
    w_start = max(0, i - 20)
    window = ks[w_start:w_end]

    pi, ti, bi = i - w_start, top_idx - w_start, brk_idx - w_start
    swings = [(idx_s - w_start, pr) for idx_s, pr in ch["swings"]]
    res_p0 = (ch["res_start"][0] - w_start, ch["res_start"][1])
    res_p1 = (ch["res_end"][0] - w_start, ch["res_end"][1])
    sup_p0 = (ch["sup_start"][0] - w_start, ch["sup_start"][1])
    sup_p1 = (ch["sup_end"][0] - w_start, ch["sup_end"][1])
    res_touches = [(idx_t - w_start, pr) for idx_t, pr in ch["res_touches"]]
    sup_touches = [(idx_t - w_start, pr) for idx_t, pr in ch["sup_touches"]]

    rr = (target - entry) / max(1e-6, entry - stop)
    dt_start = datetime.datetime.fromtimestamp(window[pi][0], datetime.timezone.utc).strftime("%d/%m/%Y")
    meta = {
        "symbol": disp_symbol,
        "interval": interval,
        "exchange": exchange,
        "date_label": dt_start,
        "pole_start": (pi, p0_low),
        "pole_top": (ti, p1_high),
        "flag_swings": swings,
        "res_line": (res_p0, res_p1),
        "sup_line": (sup_p0, sup_p1),
        "res_touches": res_touches,
        "sup_touches": sup_touches,
        "breakout_idx": bi,
        "entry_price": entry,
        "stop_price": stop,
        "target_price": target,
        "rr_ratio": rr,
        "pole_pct": (p1_high - p0_low) / p0_low * 100.0,
    }
    return _verify_events(window, meta)


def _replay_timeline(meta, size, fps):
    if fps <= 0:
        raise ValueError("FPS phải dương.")
    breakout, entry = meta["breakout_idx"], meta["entry_idx"]
    neck = meta["neckline_breakout_idx"]
    first = min(entry, breakout)
    counts = []
    for f in range(30 * fps):
        t = f / fps
        if neck is not None and t < 9.9:
            count = neck
        elif neck is not None and t < 11:
            count = min(first, neck + 1 + int((first - neck) * (t - 9.9) / 1.1))
        elif t < 21:
            count = first + int(entry < breakout)
        else:
            count = breakout + 1 + int(_ease_in_out((t - 21) / 4.9) * (size - breakout - 1))
        counts.append(count)
    times = {}
    for key in ("neckline_breakout_idx", "entry_idx", "breakout_idx", "target_hit_idx", "stop_hit_idx"):
        idx = meta[key]
        times[key] = None if idx is None else next(f / fps for f, n in enumerate(counts) if n > idx)
    return counts, times


def _swing_timeline(swings, counts, fps, start, duration):
    initial = sum(i < counts[0] for i, _ in swings)
    step = duration / max(1, initial - 1)
    segments = []
    for n, (idx, _) in enumerate(swings[1:]):
        if n + 1 < initial:
            segments.append((start + n * step, step))
        else:
            segments.append((bisect_right(counts, idx) / fps, 0.35))
    return segments


def _render_tradingview_snapshots(
    window: list[tuple[int, float, float, float, float, float]],
    meta: dict[str, Any],
    theme: str,
    tmp_dir: Path,
    cw: int = 1960,
    ch: int = 1380,
    counts: list[int] | None = None,
) -> tuple[dict[int, np.ndarray], dict[str, Any]]:
    """Render genuine TradingView Lightweight Charts PNG snapshots + extract exact pixel coords."""
    from playwright.sync_api import sync_playwright

    chrome_bin = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    is_light = theme == "tradingview_light"

    # Build full data arrays for Lightweight Charts
    all_candles = [
        {"time": c[0], "open": c[1], "high": c[2], "low": c[3], "close": c[4]}
        for c in window
    ]
    all_vols = [
        {
            "time": c[0],
            "value": c[5],
            "color": "rgba(38, 166, 154, 0.35)" if c[4] >= c[1] else "rgba(239, 83, 80, 0.35)",
        }
        for c in window
    ]
    p_min = min(min(c[3] for c in window), meta["stop_price"])
    p_max = max(max(c[2] for c in window), meta["target_price"])
    pad = (p_max - p_min) * 0.10

    bg = "#ffffff" if is_light else "#131722"
    txt = "#131722" if is_light else "#d1d4dc"
    grid = "#f0f3fa" if is_light else "#1e222d"
    border = "#e0e3eb" if is_light else "#2a2e39"
    sub_bg = "#f8f9fd" if is_light else "#1e222d"

    html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Trebuchet MS", Roboto, Ubuntu, sans-serif; }}
  body {{ width: {cw}px; height: {ch}px; background: {bg}; color: {txt}; overflow: hidden; }}
  .tv-top {{
    height: 62px; display: flex; align-items: center; justify-content: space-between;
    padding: 0 24px; border-bottom: 2px solid {border}; background: {bg}; font-size: 20px; font-weight: 700;
  }}
  .tv-top-left {{ display: flex; align-items: center; gap: 22px; }}
  .tv-pill {{ background: {sub_bg}; border: 1px solid {border}; border-radius: 8px; padding: 6px 14px; font-size: 17px; font-weight: 600; }}
  .tv-replay {{ color: #2962ff; background: rgba(41,98,255,0.10); border: 1px solid rgba(41,98,255,0.3); border-radius: 8px; padding: 6px 14px; font-size: 17px; }}
  .tv-body {{ display: flex; width: {cw}px; height: {ch - 62}px; }}
  .tv-left {{
    width: 66px; border-right: 2px solid {border}; background: {bg};
    display: flex; flex-direction: column; align-items: center; padding-top: 20px; gap: 24px; color: #787b86; font-size: 24px;
  }}
  #chart-wrap {{ position: relative; width: {cw - 66}px; height: {ch - 62}px; }}
  #ohlc-bar {{
    position: absolute; top: 14px; left: 20px; z-index: 20; font-size: 19px; font-weight: 600;
    background: {"rgba(255,255,255,0.82)" if is_light else "rgba(19,23,34,0.82)"}; padding: 6px 14px; border-radius: 8px;
  }}
  .tv-watermark {{
    position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center;
    pointer-events: none; z-index: 5; opacity: 0.08; font-weight: 800; letter-spacing: 2px;
  }}
</style>
</head>
<body>
  <div class="tv-top">
    <div class="tv-top-left">
      <span style="font-size:23px;">{meta['symbol']}</span>
      <span class="tv-pill">{meta['interval'].upper()}</span>
      <span class="tv-pill">{meta['exchange']}</span>
      <span class="tv-replay">⏪ Bar Replay</span>
    </div>
    <div style="font-size:17px;color:#787b86;font-weight:600;">TradingView Lightweight Charts • TungDiLac</div>
  </div>
  <div class="tv-body">
    <div class="tv-left">
      <span>✛</span><span>╱</span><span>≡</span><span>✎</span><span>T</span><span>⇄</span><span>📏</span><span>🔍</span>
    </div>
    <div id="chart-wrap">
      <div id="ohlc-bar"></div>
      <div class="tv-watermark">
        <div style="font-size:76px;">{meta['symbol']} • {meta['interval'].upper()}</div>
        <div style="font-size:32px;margin-top:8px;letter-spacing:2px;">TungDiLac</div>
      </div>
      <div id="tv-chart" style="width:100%;height:100%;"></div>
    </div>
  </div>
<script src="https://unpkg.com/lightweight-charts@4.2.1/dist/lightweight-charts.standalone.production.js"></script>
<script>
  const ALL_CANDLES = {json.dumps(all_candles)};
  const ALL_VOLS = {json.dumps(all_vols)};
  const chartEl = document.getElementById("tv-chart");
  const chart = LightweightCharts.createChart(chartEl, {{
    width: {cw - 66},
    height: {ch - 62},
    layout: {{ background: {{ color: "{bg}" }}, textColor: "{txt}", fontSize: 17 }},
    grid: {{ vertLines: {{ color: "{grid}" }}, horzLines: {{ color: "{grid}" }} }},
    rightPriceScale: {{ borderColor: "{border}", scaleMargins: {{ top: 0.06, bottom: 0.16 }} }},
    timeScale: {{ borderColor: "{border}", timeVisible: true, secondsVisible: false, rightOffset: 4 }},
    crosshair: {{ mode: 0 }},
  }});
  const candleSeries = chart.addCandlestickSeries({{
    upColor: "#26a69a", downColor: "#ef5350",
    borderVisible: false, wickUpColor: "#26a69a", wickDownColor: "#ef5350",
    autoscaleInfoProvider: () => ({{ priceRange: {{ minValue: {p_min - pad:.4f}, maxValue: {p_max + pad:.4f} }} }}),
  }});
  const volSeries = chart.addHistogramSeries({{
    priceFormat: {{ type: "volume" }},
    priceScaleId: "",
  }});
  volSeries.priceScale().applyOptions({{ scaleMargins: {{ top: 0.84, bottom: 0.0 }} }});

  // Load full series once to lock time/price scales cleanly!
  candleSeries.setData(ALL_CANDLES);
  volSeries.setData(ALL_VOLS);
  chart.timeScale().setVisibleLogicalRange({{ from: -1, to: ALL_CANDLES.length + 2 }});

  window.getCoord = (idx, price) => {{
    const x = chart.timeScale().logicalToCoordinate(Math.round(idx));
    const y = candleSeries.priceToCoordinate(price);
    return [Math.round((x ?? 0) + 66), Math.round((y ?? 0) + 62)];
  }};

  window.setReplayCount = (n) => {{
    const slicedC = ALL_CANDLES.slice(0, n);
    const slicedV = ALL_VOLS.slice(0, n);
    // Keep invisible future whitespace bars so time axis stays 100% locked during Bar Replay!
    const padded = slicedC.concat(ALL_CANDLES.slice(n).map(c => ({{ time: c.time }})));
    candleSeries.setData(padded);
    volSeries.setData(slicedV);
    chart.timeScale().setVisibleLogicalRange({{ from: -1, to: ALL_CANDLES.length + 2 }});
    const last = slicedC[slicedC.length - 1];
    const col = last.close >= last.open ? "#26a69a" : "#ef5350";
    document.getElementById("ohlc-bar").innerHTML =
      `<span style="color:${{col}}">O ${{last.open.toFixed(2)}} &nbsp; H ${{last.high.toFixed(2)}} &nbsp; L ${{last.low.toFixed(2)}} &nbsp; C ${{last.close.toFixed(2)}}</span>`;
  }};
</script>
</body>
</html>"""

    html_path = tmp_dir / "tv_chart.html"
    html_path.write_text(html, encoding="utf-8")

    snaps: dict[int, np.ndarray] = {}
    coords: dict[str, Any] = {}
    with sync_playwright() as p:
        launch_kwargs: dict[str, Any] = {"headless": True, "args": ["--no-sandbox"]}
        if chrome_bin and Path(chrome_bin).exists():
            launch_kwargs["executable_path"] = chrome_bin
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": cw, "height": ch})
        page.goto(html_path.as_uri(), wait_until="networkidle")
        page.wait_for_timeout(350)

        # Extract exact TradingView pixel coordinates for every annotation point!
        coords["pole_start"] = tuple(page.evaluate(f"window.getCoord({meta['pole_start'][0]}, {meta['pole_start'][1]})"))
        coords["pole_top"] = tuple(page.evaluate(f"window.getCoord({meta['pole_top'][0]}, {meta['pole_top'][1]})"))
        coords["flag_swings"] = [tuple(page.evaluate(f"window.getCoord({idx}, {pr})")) for idx, pr in meta["flag_swings"]]
        coords["event_labels"] = [
            (tuple(page.evaluate(f"window.getCoord({idx}, {pr})")), lbl, pos)
            for idx, pr, lbl, pos in meta.get("event_labels", [])
        ]
        coords["res_line"] = (
            tuple(page.evaluate(f"window.getCoord({meta['res_line'][0][0]}, {meta['res_line'][0][1]})")),
            tuple(page.evaluate(f"window.getCoord({meta['res_line'][1][0]}, {meta['res_line'][1][1]})")),
        )
        coords["sup_line"] = (
            tuple(page.evaluate(f"window.getCoord({meta['sup_line'][0][0]}, {meta['sup_line'][0][1]})")),
            tuple(page.evaluate(f"window.getCoord({meta['sup_line'][1][0]}, {meta['sup_line'][1][1]})")),
        )
        if meta.get("neckline"):
            coords["neckline"] = (
                tuple(page.evaluate(f"window.getCoord({meta['neckline'][0][0]}, {meta['neckline'][0][1]})")),
                tuple(page.evaluate(f"window.getCoord({meta['neckline'][1][0]}, {meta['neckline'][1][1]})")),
            )
        coords["entry_xy"] = tuple(page.evaluate(f"window.getCoord({meta['entry_idx']}, {meta['entry_price']})"))
        coords["stop_xy"] = tuple(page.evaluate(f"window.getCoord({meta['entry_idx']}, {meta['stop_price']})"))
        target_x = meta["target_hit_idx"] if meta["target_hit_idx"] is not None else len(window) - 1
        coords["target_xy"] = tuple(page.evaluate(f"window.getCoord({target_x}, {meta['target_price']})"))
        coords["closes"] = page.evaluate("ALL_CANDLES.map((c, i) => window.getCoord(i, c.close))")

        # Capture crisp TradingView screenshots for pre-breakout + each Bar Replay candle
        for count in sorted(set(counts or [len(window)])):
            page.evaluate(f"window.setReplayCount({count})")
            page.wait_for_timeout(45)
            png_bytes = page.screenshot(type="png")
            arr = np.frombuffer(png_bytes, dtype=np.uint8)
            snaps[count] = cv2.imdecode(arr, cv2.IMREAD_COLOR)

        browser.close()
    return snaps, coords


def _draw_trader_character(mood: str = "thinking", size: int = 200, bounce: float = 0.0) -> Image.Image:
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = size // 2, size // 2 + int(math.sin(bounce * math.pi * 2) * 4)
    r = int(size * 0.38)
    rc = {"thinking": (14, 165, 233, 255), "alert": (236, 72, 153, 255), "explain": (124, 58, 237, 255), "celebrate": (22, 163, 74, 255)}.get(mood, (14, 165, 233, 255))
    d.ellipse((cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10), fill=(15, 23, 42, 240), outline=rc, width=6)
    d.pieslice((cx - r + 6, cy + int(r * 0.28), cx + r - 6, cy + r + 24), 180, 360, fill=(30, 41, 59, 255), outline=(226, 232, 240, 255), width=3)
    hr, hy = int(r * 0.56), cy - int(r * 0.08)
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


def _draw_knowledge_card(
    card_w: int,
    card_h: int,
    progress: float,
    title: str,
    subtitle: str,
    bullets: list[str],
    sections: list[tuple[str, str]] | None = None,
    dual_ihs_flag: bool = False,
    simulated: bool = False,
) -> Image.Image:
    im = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((14, 18, card_w - 6, card_h - 6), radius=34, fill=(15, 23, 42, 130))
    d.rounded_rectangle((6, 6, card_w - 14, card_h - 14), radius=34, fill=(255, 255, 255, 252), outline=(37, 99, 235, 255), width=5)
    d.rounded_rectangle((6, 6, card_w - 14, 122), radius=34, fill=(15, 23, 42, 255))
    d.rectangle((6, 86, card_w - 14, 122), fill=(15, 23, 42, 255))
    d.text((38, 22), subtitle, fill=(56, 189, 248, 255), font=_font(20, True))
    d.text((38, 55), title, fill=(255, 255, 255, 255), font=_font(31, True))

    def _wrap(text: str, max_chars: int) -> list[str]:
        words, line, lines = text.split(), "", []
        for w in words:
            if len(line) + len(w) + 1 <= max_chars:
                line = (line + " " + w).strip()
            else:
                if line:
                    lines.append(line)
                line = w
        if line:
            lines.append(line)
        return lines

    y = 140
    if sections:
        accents = [
            ((37, 99, 235, 255), (239, 246, 255, 255)),
            ((217, 119, 6, 255), (255, 251, 235, 255)),
            ((22, 163, 74, 255), (240, 253, 244, 255)),
        ]
        f_hd = _font(22, True)
        f_bd = _font(21, False)
        for idx, (sec_h, sec_b) in enumerate(sections[:3]):
            ac, bg_c = accents[idx % len(accents)]
            wrapped = _wrap(sec_b, 50)
            box_h = 40 + len(wrapped) * 28 + 14
            d.rounded_rectangle((32, y, card_w - 40, y + box_h), radius=16, fill=bg_c, outline=ac, width=2)
            d.rectangle((32, y + 10, 40, y + box_h - 10), fill=ac)
            d.text((52, y + 10), sec_h, fill=ac, font=f_hd)
            ty = y + 40
            for ln in wrapped:
                d.text((52, ty), ln, fill=(15, 23, 42, 255), font=f_bd)
                ty += 28
            y += box_h + 12
    else:
        f_body = _font(24, False)
        for b in bullets[:4]:
            d.ellipse((38, y + 9, 50, y + 21), fill=(16, 185, 129, 255))
            for ln in _wrap(b, 44):
                d.text((64, y), ln, fill=(15, 23, 42, 255), font=f_body)
                y += 32
            y += 12

    bx0, by0, bx1, by1 = 36, y + 6, card_w - 44, card_h - 76
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=20, fill=(248, 250, 252, 255), outline=(203, 213, 225, 255), width=2)

    if simulated:
        pts = [(bx0 + int(x * (bx1 - bx0)), by0 + int(y * (by1 - by0)))
               for x, y in [(0.06, .2), (.18, .78), (.30, .38), (.43, .75), (.53, .45),
                            (.64, .87), (.76, .26), (.83, .39), (.94, .1)]]
        for level in (.38, .78):
            yy = by0 + int(level * (by1 - by0))
            d.line((bx0 + 55, yy, bx1 - 55, yy), fill="#94a3b8", width=2)
        d.line(pts, fill="#2563eb", width=5)
        for idx, label in [(1, "SC"), (2, "AR"), (3, "ST"), (5, "Spring"), (6, "SOS"), (7, "LPS")]:
            x, yy = pts[idx]
            d.text((x - 16, yy - 25), label, fill="#0f172a", font=_font(18))
    elif dual_ihs_flag and (by1 - by0) >= 170:
        w_box, h_box = bx1 - bx0, by1 - by0
        # 1) Subtle Bullish Flag channel (secondary context)
        p0 = (bx0 + int(w_box * 0.05), by1 - int(h_box * 0.14))
        p1 = (bx0 + int(w_box * 0.18), by0 + int(h_box * 0.34))
        d.line((p0, p1), fill=(100, 116, 139, 220), width=3)
        f_r0, f_r1 = p1, (bx0 + int(w_box * 0.72), by0 + int(h_box * 0.50))
        f_s0, f_s1 = (bx0 + int(w_box * 0.22), by0 + int(h_box * 0.76)), (bx0 + int(w_box * 0.70), by0 + int(h_box * 0.90))
        d.polygon([f_r0, f_r1, f_s1, f_s0], fill=(219, 234, 254, 255))
        d.line((f_r0, f_r1), fill=(37, 99, 235, 210), width=2)
        d.line((f_s0, f_s1), fill=(37, 99, 235, 210), width=2)
        d.text((f_r0[0] + 6, f_r0[1] - 24), "Cờ Tăng (Flag)", fill=(37, 99, 235, 255), font=_font(17, True))

        # 2) Inverse Head & Shoulders swings inside the flag
        ls = (bx0 + int(w_box * 0.32), by0 + int(h_box * 0.72))
        pk1 = (bx0 + int(w_box * 0.41), by0 + int(h_box * 0.42))
        hd = (bx0 + int(w_box * 0.49), by0 + int(h_box * 0.88))
        pk2 = (bx0 + int(w_box * 0.57), by0 + int(h_box * 0.55))
        rs = (bx0 + int(w_box * 0.64), by0 + int(h_box * 0.78))
        brk = (bx0 + int(w_box * 0.74), by0 + int(h_box * 0.48))
        b_end = (bx1 - int(w_box * 0.08), by0 + int(h_box * 0.16))
        ihs_pts = [p1, ls, pk1, hd, pk2, rs, brk]
        for k in range(len(ihs_pts) - 1):
            d.line((ihs_pts[k], ihs_pts[k + 1]), fill=(15, 23, 42, 230), width=3)
        f_sm = _font(15, True)
        d.text((ls[0] - 18, ls[1] + 4), "L.S", fill=(71, 85, 105, 255), font=f_sm)
        d.text((hd[0] - 22, hd[1] + 2), "HEAD", fill=(220, 38, 38, 255), font=f_sm)
        d.text((rs[0] - 12, rs[1] + 4), "R.S", fill=(71, 85, 105, 255), font=f_sm)

        # 3) Steeper Inverse H&S Neckline (hero breakout line!)
        nk0 = (pk1[0] - 14, pk1[1] - 11)
        nk1 = (pk2[0] + int(w_box * 0.17), pk2[1] + int(h_box * 0.14))
        d.line((nk0, nk1), fill=(217, 119, 6, 255), width=4)
        d.text((pk2[0] + 10, pk2[1] - 18), "Neckline", fill=(217, 119, 6, 255), font=_font(17, True))

        # 4) Breakout surge -> TARGET
        d.line((brk, b_end), fill=(22, 163, 74, 255), width=5)
        d.line(((bx0 + int(w_box * 0.66), b_end[1]), (bx1 - 18, b_end[1])), fill=(22, 163, 74, 255), width=2)
        d.text((bx1 - 125, b_end[1] - 24), "TARGET", fill=(22, 163, 74, 255), font=_font(19, True))
        pts = [p0, p1, ls, pk1, hd, pk2, rs, brk, b_end]
    else:
        p0, p1 = (bx0 + 60, by1 - 35), (bx0 + 185, by0 + 130)
        d.line((p0, p1), fill=(22, 163, 74, 255), width=5)
        f_res = ((bx0 + 185, by0 + 130), (bx0 + 365, by0 + 162))
        f_sup = ((bx0 + 205, by0 + 200), (bx0 + 360, by0 + 226))
        d.polygon([f_res[0], f_res[1], f_sup[1], f_sup[0]], fill=(251, 191, 36, 75))
        d.line(f_res, fill=(15, 23, 42, 255), width=3)
        d.line(f_sup, fill=(15, 23, 42, 255), width=3)
        b_end = (bx1 - 65, by0 + 48)
        d.line((f_res[1], b_end), fill=(37, 99, 235, 255), width=5)
        d.line(((bx0 + 350, by0 + 48), (bx1 - 30, by0 + 48)), fill=(22, 163, 74, 255), width=3)
        d.text((bx1 - 165, by0 + 14), "TARGET", fill=(22, 163, 74, 255), font=_font(22, True))
        pts = [p0, p1, f_res[1], b_end]

    seg_f = min(len(pts) - 1.001, max(0.0, progress * (len(pts) - 1)))
    si, sf = int(seg_f), seg_f - int(seg_f)
    px = int(pts[si][0] + (pts[si + 1][0] - pts[si][0]) * sf)
    py = int(pts[si][1] + (pts[si + 1][1] - pts[si][1]) * sf)
    d.ellipse((px - 9, py - 9, px + 9, py + 9), fill=(236, 72, 153, 230), outline=(255, 255, 255, 255), width=2)
    d.text((40, card_h - 56), "@TungDiLac • Minh họa, không phải khuyến nghị đầu tư.", fill=(37, 99, 235, 255), font=_font(22, True))
    return im


def _draw_cursor(canvas: np.ndarray, x: int, y: int) -> None:
    """Draw a stylish glowing trader stylus/pen with its tip anchored precisely at (x, y)."""
    # Soft glowing ink spark right at the nib (x, y)
    ov = canvas.copy()
    cv2.circle(ov, (x, y), 14, (80, 225, 255), -1, cv2.LINE_AA)
    cv2.addWeighted(ov, 0.35, canvas, 0.65, 0, canvas)
    cv2.circle(canvas, (x, y), 4, (255, 255, 255), -1, cv2.LINE_AA)

    # Tilted pen geometry pointing down-left to (x, y)
    # Nib cone (silver-gold tip)
    nib = np.array([[x, y], [x + 12, y - 5], [x + 5, y - 12]], dtype=np.int32)
    cv2.fillPoly(canvas, [nib], (235, 240, 248))
    cv2.polylines(canvas, [nib], True, (30, 41, 59), 1, cv2.LINE_AA)

    # Gold metallic collar
    collar = np.array([[x + 12, y - 5], [x + 18, y - 11], [x + 11, y - 18], [x + 5, y - 12]], dtype=np.int32)
    cv2.fillPoly(canvas, [collar], (65, 200, 255))
    cv2.polylines(canvas, [collar], True, (30, 41, 59), 1, cv2.LINE_AA)

    # Sleek cobalt-blue pen barrel
    barrel = np.array([[x + 18, y - 11], [x + 48, y - 41], [x + 39, y - 50], [x + 9, y - 20]], dtype=np.int32)
    cv2.fillPoly(canvas, [barrel], (235, 130, 45))  # BGR: vibrant blue-indigo
    cv2.polylines(canvas, [barrel], True, (245, 250, 255), 2, cv2.LINE_AA)
    # Crisp specular highlight along barrel
    cv2.line(canvas, (x + 16, y - 19), (x + 41, y - 44), (255, 220, 150), 2, cv2.LINE_AA)

    # Vibrant coral-pink top cap / eraser
    cap = np.array([[x + 48, y - 41], [x + 56, y - 49], [x + 47, y - 58], [x + 39, y - 50]], dtype=np.int32)
    cv2.fillPoly(canvas, [cap], (155, 85, 245))  # BGR: neon coral-pink
    cv2.polylines(canvas, [cap], True, (245, 250, 255), 1, cv2.LINE_AA)


def _draw_dashed_line(canvas: np.ndarray, p1: tuple[int, int], p2: tuple[int, int], color: tuple[int, int, int], thickness: int = 4, dash: int = 14, gap: int = 10, progress: float = 1.0) -> tuple[int, int]:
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
        cv2.circle(canvas, (int(cx + math.cos(ang) * spd * age), int(cy + math.sin(ang) * spd * age + 40 * age * age)), r, colors[i % len(colors)], -1, cv2.LINE_AA)


def _synth_electronic_beat(out_wav: Path, duration: float = 24.0, drop_time: float = 16.0) -> None:
    sr, n = 44100, int(44100 * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    sig = np.zeros(n, dtype=np.float64)
    beat_sec = 60.0 / 128.0
    for f in (110.0, 164.81, 220.0, 261.63):
        sig += 0.04 * np.sin(2 * np.pi * f * t)
    for b in range(int(duration / beat_sec)):
        bt, idx0 = b * beat_sec, int(b * beat_sec * sr)
        if bt < drop_time - 2.0:
            kl = int(0.18 * sr)
            if idx0 + kl < n:
                kt = np.linspace(0, 0.18, kl, endpoint=False)
                sig[idx0 : idx0 + kl] += 0.24 * np.exp(-kt * 16) * np.sin(2 * np.pi * (110 * np.exp(-kt * 22) + 42) * kt)
        elif bt < drop_time:
            for sub in range(2):
                s0, sl = idx0 + int(sub * beat_sec * 0.5 * sr), int(0.08 * sr)
                if s0 + sl < n:
                    st = np.linspace(0, 0.08, sl, endpoint=False)
                    sig[s0 : s0 + sl] += 0.20 * np.exp(-st * 30) * np.random.default_rng(b * 10 + sub).uniform(-1, 1, sl)
        else:
            kl = int(0.24 * sr)
            if idx0 + kl < n:
                kt = np.linspace(0, 0.24, kl, endpoint=False)
                sig[idx0 : idx0 + kl] += 0.56 * np.exp(-kt * 11) * np.sin(2 * np.pi * (145 * np.exp(-kt * 24) + 44) * kt)
            h0, hl = idx0 + int(0.5 * beat_sec * sr), int(0.05 * sr)
            if h0 + hl < n:
                ht = np.linspace(0, 0.05, hl, endpoint=False)
                sig[h0 : h0 + hl] += 0.13 * np.exp(-ht * 55) * np.random.default_rng(900 + b).uniform(-1, 1, hl)
            al = int(beat_sec * 0.85 * sr)
            if idx0 + al < n:
                at = np.linspace(0, beat_sec * 0.85, al, endpoint=False)
                sig[idx0 : idx0 + al] += 0.13 * np.exp(-at * 6) * np.sign(np.sin(2 * np.pi * [220.0, 261.63, 329.63, 392.0][b % 4] * at))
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


def _find_window_flag_setup(
    ks: list[tuple[int, float, float, float, float, float]],
    disp_symbol: str,
    exchange: str,
    interval: str,
) -> tuple[list[tuple[int, float, float, float, float, float]], dict[str, Any]]:
    """Fit the macro Bullish Flag / Channel across a user-specified date window (e.g. BTC 23/01/2024 - 30/11/2024)."""
    n = len(ks)
    if n < 40:
        raise RuntimeError(f"Khoảng thời gian chỉ có {n} nến — cần ít nhất 40 nến để vẽ mô hình.")
    # Major pole start in first 18% and major pole peak in first 38%
    pi = min(range(0, max(5, int(n * 0.18))), key=lambda k: ks[k][3])
    ti = max(range(pi + 5, max(pi + 10, int(n * 0.38))), key=lambda k: ks[k][2])
    p0_low, p1_high = ks[pi][3], ks[ti][2]
    pole_h = p1_high - p0_low

    # Scan breakout index in 55%..90% of window for exact tangent channel fit
    best = None
    for brk_idx in range(int(n * 0.55), int(n * 0.90)):
        ch = _fit_exact_channel(ks, ti, brk_idx, pole_h)
        if ch is None:
            continue
        entry = ch["entry"]
        if not _crosses(ks, (ch["res_start"], ch["res_end"]), brk_idx) or ks[brk_idx][3] > entry:
            continue
        entry = ks[brk_idx][4]
        f_low = min(b[3] for b in ks[ti + 1 : brk_idx])
        stop = max(f_low, min(b[3] for b in ks[max(ti + 1, brk_idx - 25) : brk_idx]) - pole_h * 0.03)
        target = entry + pole_h * 0.85
        if stop >= entry or target <= entry * 1.05:
            continue
        score = ch["touch_score"] * 25.0 + (brk_idx - ti) * 0.4 + (target - entry) / max(1e-6, entry - stop) * 15.0
        if best is None or score > best[0]:
            best = (score, brk_idx, entry, stop, target, ch)

    if best is None:
        # Fallback to standard scanner on the fetched window
        return _find_best_flag_setup(ks, disp_symbol, exchange, interval, min_window_bars=min(65, n))

    _, bi, entry, stop, target, ch = best
    rr = (target - entry) / max(1e-6, entry - stop)
    dt_start = datetime.datetime.fromtimestamp(ks[0][0], datetime.timezone.utc).strftime("%d/%m/%Y")
    dt_end = datetime.datetime.fromtimestamp(ks[-1][0], datetime.timezone.utc).strftime("%d/%m/%Y")
    meta = {
        "symbol": disp_symbol,
        "interval": interval,
        "exchange": exchange,
        "date_label": f"{dt_start} – {dt_end}",
        "pole_start": (pi, p0_low),
        "pole_top": (ti, p1_high),
        "flag_swings": ch["swings"],
        "res_line": (ch["res_start"], ch["res_end"]),
        "sup_line": (ch["sup_start"], ch["sup_end"]),
        "res_touches": ch["res_touches"],
        "sup_touches": ch["sup_touches"],
        "breakout_idx": bi,
        "entry_price": entry,
        "stop_price": stop,
        "target_price": target,
        "rr_ratio": rr,
        "pole_pct": (p1_high - p0_low) / p0_low * 100.0,
        "candle_count": n,
    }
    return _verify_events(ks, meta)


def _build_anchored_setup(
    ks: list[tuple[int, float, float, float, float, float]],
    disp_symbol: str,
    exchange: str,
    interval: str,
    anchors: dict[str, Any],
) -> tuple[list[tuple[int, float, float, float, float, float]], dict[str, Any]]:
    """Build exact chart setup from user-provided trendline anchor dates/prices (matching a reference screenshot)."""
    if not ks or not isinstance(anchors, dict) or not all(
        anchors.get(k) for k in ("pole_start", "pole_top", "res_anchors", "sup_anchors", "breakout_date")
    ):
        raise ValueError("Thiếu dữ liệu nến hoặc mốc neo bắt buộc.")
    for key in ("res_anchors", "sup_anchors", "neckline"):
        if key in anchors and (not isinstance(anchors[key], list) or len(anchors[key]) != 2):
            raise ValueError(f"{key} cần đúng hai điểm.")
    times = {c[0]: i for i, c in enumerate(ks)}
    if len(times) != len(ks) or list(times) != sorted(times):
        raise ValueError("Nến bị trùng hoặc sai thứ tự.")
    if exchange == "BINANCE" and interval in _INTERVAL_SECONDS:
        if any(b[0] - a[0] != _INTERVAL_SECONDS[interval] for a, b in zip(ks, ks[1:])):
            raise ValueError("Thiếu nến trong chuỗi Binance.")

    def _idx_for(date_str: str) -> int:
        if "T" in date_str:
            ts = int(datetime.datetime.strptime(date_str, "%Y-%m-%dT%H:%MZ").replace(tzinfo=datetime.timezone.utc).timestamp())
            if ts in times:
                return times[ts]
        elif interval == "1d":
            day = _parse_date_ts(date_str)
            found = [i for ts, i in times.items() if day <= ts < day + 86400]
            if len(found) == 1:
                return found[0]
        raise ValueError(f"Không có đúng một nến cho {date_str}; dùng YYYY-MM-DDTHH:MMZ cho nến trong ngày.")

    def _resolve_pt(pt: list[Any]) -> tuple[int, float]:
        if not isinstance(pt, (list, tuple)) or len(pt) != 2:
            raise ValueError("Điểm neo cần [ngày, giá hoặc trường OHLC].")
        idx = _idx_for(str(pt[0]))
        val = pt[1]
        if type(val) in (int, float):
            price = min(ks[idx][1:5], key=lambda p: abs(p - val))
            if math.isclose(price, val, rel_tol=0.0001):
                return idx, price
        fields = {"open": 1, "high": 2, "low": 3, "close": 4}
        if str(val).lower() in fields:
            return idx, ks[idx][fields[str(val).lower()]]
        raise ValueError(f"Điểm {pt} không khớp OHLC trong sai số 0,01%.")

    p0_i, p0_pr = _resolve_pt(anchors["pole_start"])
    p1_i, p1_pr = _resolve_pt(anchors["pole_top"])
    r_a_i, r_a_pr = _resolve_pt(anchors["res_anchors"][0])
    r_b_i, r_b_pr = _resolve_pt(anchors["res_anchors"][1])
    s_a_i, s_a_pr = _resolve_pt(anchors["sup_anchors"][0])
    s_b_i, s_b_pr = _resolve_pt(anchors["sup_anchors"][1])
    bi = _idx_for(str(anchors["breakout_date"]))
    ei = _idx_for(str(anchors.get("entry_date", anchors["breakout_date"])))
    if not (p0_i < p1_i <= r_a_i < r_b_i < bi and p1_i <= s_a_i < s_b_i < bi and p0_pr < p1_pr):
        raise ValueError("Thứ tự cán cờ, biên cờ hoặc breakout không hợp lệ.")
    if not max(r_b_i, s_b_i) < ei:
        raise ValueError("Entry phải sau khi hình thành kênh.")

    r_slope = (r_b_pr - r_a_pr) / (r_b_i - r_a_i)
    s_slope = (s_b_pr - s_a_pr) / (s_b_i - s_a_i)
    res_at = lambda x: r_a_pr + r_slope * (x - r_a_i)
    sup_at = lambda x: s_a_pr + s_slope * (x - s_a_i)

    res_line = ((p1_i, res_at(p1_i)), (bi, res_at(bi)))
    sup_line = ((p1_i, sup_at(p1_i)), (bi, sup_at(bi)))
    entry = float(anchors.get("entry_price", ks[ei][4]))
    if not math.isclose(entry, ks[ei][4], rel_tol=0.0001):
        raise ValueError("Giá entry phải khớp giá đóng cửa nến entry (sai số 0,01%).")
    stop = float(anchors["stop_price"]) if "stop_price" in anchors else sup_at(bi)
    target = float(anchors["target_price"]) if "target_price" in anchors else entry + (p1_pr - p0_pr) * 0.85

    swings = [_resolve_pt(pt) for pt in anchors.get("swings", [])]
    if not swings:
        # OHLC does not identify the order of extremes within one bar.
        defaults = {s_a_i: s_a_pr, s_b_i: s_b_pr, r_b_i: r_b_pr, p1_i: p1_pr, ei: entry}
        swings = sorted(defaults.items())
    if len(swings) < 2 or any(a[0] >= b[0] for a, b in zip(swings, swings[1:])) or swings[-1][0] > max(ei, bi):
        raise ValueError("Các đỉnh đáy phải theo thứ tự và thuộc giai đoạn hình thành mô hình.")

    neckline = None
    ni = None
    if anchors.get("neckline"):
        n0 = _resolve_pt(anchors["neckline"][0])
        n1 = _resolve_pt(anchors["neckline"][1])
        if not p1_i <= n0[0] < n1[0] < bi:
            raise ValueError("Sai thứ tự hai đỉnh đường cổ.")
        ni = next((i for i in range(n1[0] + 1, bi) if _crosses(ks, (n0, n1), i)), None)
        if ni is None or ni > ei or ("neckline_breakout_date" in anchors and _idx_for(anchors["neckline_breakout_date"]) != ni):
            raise ValueError("Không xác nhận được phá đường cổ trước phá cờ và không muộn hơn entry.")
        if any(max(ks[i][1], ks[i][4]) > _line_price((n0, n1), i) for i in range(n0[0], ni)):
            raise ValueError("Đường cổ cắt thân nến trước thời điểm phá vỡ.")
        if anchors.get("neckline_extend", True):
            n_slope = (n1[1] - n0[1]) / (n1[0] - n0[0])
            ns_i = n0[0]
            ne_i = ni
            neckline = (
                (ns_i, n0[1] + n_slope * (ns_i - n0[0])),
                (ne_i, n0[1] + n_slope * (ne_i - n0[0])),
            )
        else:
            neckline = (n0, n1)
    elif "neckline_breakout_date" in anchors or ei < bi:
        raise ValueError("Entry trước phá cờ cần xác nhận phá đường cổ.")

    event_labels = []
    for ev in anchors.get("event_labels", []):
        if not isinstance(ev, list) or len(ev) not in (3, 4):
            raise ValueError("Nhãn cần ngày, giá và tên.")
        idx, epr = _resolve_pt(ev[:2])
        if idx > max(ei, bi) or (event_labels and idx <= event_labels[-1][0]):
            raise ValueError("Nhãn sự kiện sai thứ tự.")
        event_labels.append((idx, epr, str(ev[2]), str(ev[3]) if len(ev) > 3 else "below"))

    card_sections = [
        (str(s[0]), str(s[1]))
        for s in anchors.get("card_sections", [])
        if isinstance(s, (list, tuple)) and len(s) >= 2
    ]

    rr = (target - entry) / max(1e-6, entry - stop)
    dt_start = datetime.datetime.fromtimestamp(ks[0][0], datetime.timezone.utc).strftime("%d/%m/%Y")
    dt_end = datetime.datetime.fromtimestamp(ks[-1][0], datetime.timezone.utc).strftime("%d/%m/%Y")
    meta = {
        "symbol": disp_symbol,
        "interval": interval,
        "exchange": exchange,
        "date_label": f"{dt_start} – {dt_end}",
        "pattern_name": str(anchors.get("pattern_name") or "MÔ HÌNH CỜ TĂNG • BULLISH FLAG"),
        "pole_start": (p0_i, p0_pr),
        "pole_top": (p1_i, p1_pr),
        "flag_swings": swings,
        "res_line": res_line,
        "sup_line": sup_line,
        "neckline": neckline,
        "event_labels": event_labels,
        "card_sections": card_sections,
        "draw_pole": bool(anchors.get("draw_pole", False)),
        "breakout_idx": bi,
        "neckline_breakout_idx": ni,
        "entry_idx": ei,
        "entry_price": entry,
        "stop_price": stop,
        "target_price": target,
        "rr_ratio": rr,
        "pole_pct": (p1_pr - p0_pr) / max(1e-6, p0_pr) * 100.0,
        "candle_count": len(ks),
    }
    return _verify_events(ks, meta)


def _select_best_timeframe_setup(
    symbol: str,
    interval: str = "auto",
    min_window_bars: int = 65,
    start_date: str = "",
    end_date: str = "",
    anchors: dict[str, Any] | None = None,
) -> tuple[list[tuple[int, float, float, float, float, float]], dict[str, Any]]:
    """Try the requested timeframe first; if too few candles form a clean pattern, step down (1d -> 4h -> 1h -> 15m -> 5m)."""
    req = interval.lower().strip()
    if bool(start_date) != bool(end_date) or (anchors is not None and not start_date):
        raise ValueError("Điểm neo yêu cầu cả --start-date và --end-date.")
    if start_date and end_date:
        tf = "1d" if req == "auto" else req
        ks, disp_sym, exchange = _fetch_real_ohlcv(symbol=symbol, interval=tf, start_date=start_date, end_date=end_date)
        if anchors is not None:
            return _build_anchored_setup(ks, disp_sym, exchange, tf, anchors)
        return _find_window_flag_setup(ks, disp_sym, exchange, tf)

    if req == "auto":
        candidates = ["1h", "15m", "5m"]
    elif req in _TF_LADDER:
        candidates = _TF_LADDER[_TF_LADDER.index(req) :]
    else:
        candidates = [req, "1h", "15m", "5m"]

    last_err: Exception | None = None
    for tf in candidates:
        try:
            ks, disp_sym, exchange = _fetch_real_ohlcv(symbol=symbol, interval=tf)
            window, meta = _find_best_flag_setup(ks, disp_sym, exchange, tf, min_window_bars=min_window_bars)
            meta["candle_count"] = len(window)
            if tf != req and req != "auto":
                print(f"[auto-tf] Khung {req.upper()} ít nến/chưa rõ cấu trúc -> tự động chuyển sang khung {tf.upper()} ({len(window)} nến).")
            return window, meta
        except Exception as exc:
            last_err = exc
            continue
    raise RuntimeError(f"Không tìm được mẫu hình đủ nến cho {symbol} (đã thử {candidates}): {last_err}")


HOT_MUSIC_PRESETS: dict[str, tuple[str, str]] = {
    "vn_tai_sinh": (
        "https://soundcloud.com/hao-music-alp/tai-sinh-remix-tiktok-hao",
        "Tái Sinh Remix TikTok - Hao Remix (Trending VN)",
    ),
    "vn_cat_doi": (
        "https://soundcloud.com/tangduytan-music/c-t-i-n-i-s-u-remix-795929216",
        "Cắt Đôi Nỗi Sầu Remix - Tăng Duy Tân (Trending VN)",
    ),
    "mortals_funk": (
        "https://soundcloud.com/nocopyrightsounds/lxngvx-warriyo-mortals-funk-remix-ncs-release",
        "LXNGVX, Warriyo - Mortals Funk Remix (Viral Phonk/Funk)",
    ),
    "memory_reboot": (
        "https://soundcloud.com/voj_official/narvent-memory-reboot",
        "VØJ & Narvent - Memory Reboot (Viral Dark Synthwave)",
    ),
    "metamorphosis": (
        "https://soundcloud.com/666astra666-ffdd/metamorphosis",
        "INTERWORLD - METAMORPHOSIS (Viral Dark Phonk)",
    ),
    "cyberpunk": (
        "https://soundcloud.com/nocopyrightsounds/max-brhon-cyberpunk-ncs-release",
        "Max Brhon - Cyberpunk (Dark Electronic Bass)",
    ),
    "dangerous_phonk": (
        "https://soundcloud.com/nocopyrightsounds/angelplaya-dangerous-ncs-release",
        "ANGELPLAYA - DANGEROUS (Hard Phonk Drop)",
    ),
}


def _mix_point_sfx(
    wav_path: Path,
    swing_times: list[tuple[float, float]],
    pole_end: float = 2.8,
    channel_t: float = 7.4,
    neckline_t: float = 8.4,
    entry_t: float = 11.0,
    box_t: float = 12.4,
    card_in_t: float = 15.2,
    card_out_t: float = 20.2,
    drop_time: float = 21.0,
    target_time: float | None = None,
    has_neckline: bool = False,
) -> None:
    """Mix crisp point-synced SFX (pivot pops, whoosh, Entry lock-in, Breakout boom, Target victory chime)."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        raw = wf.readframes(wf.getnframes())
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if nch == 2:
        audio = audio.reshape(-1, 2)
    else:
        audio = np.stack([audio, audio], axis=1)
    n_samples = audio.shape[0]
    sfx = np.zeros_like(audio)
    duck = np.ones(n_samples, dtype=np.float32)
    rng = np.random.default_rng(77)

    def _add(t_sec: float, mono: np.ndarray, gain: float = 0.55, duck_amt: float = 0.0) -> None:
        i0 = int(round(t_sec * sr))
        if i0 < 0 or i0 >= n_samples:
            return
        i1 = min(n_samples, i0 + len(mono))
        seg = mono[: i1 - i0] * gain
        sfx[i0:i1, 0] += seg
        sfx[i0:i1, 1] += seg
        if duck_amt > 0:
            env = np.linspace(1.0 - duck_amt, 1.0, i1 - i0, dtype=np.float32)
            duck[i0:i1] = np.minimum(duck[i0:i1], env)

    def _pop(freq: float, dur: float = 0.14) -> np.ndarray:
        t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
        f = freq * (1.0 + 0.55 * np.exp(-t * 45.0))
        sig = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.exp(-t * 28.0)
        sig += 0.35 * np.sin(2.0 * np.pi * freq * 2.0 * t) * np.exp(-t * 42.0)
        return sig

    def _whoosh(dur: float = 0.38, up: bool = True) -> np.ndarray:
        n = int(sr * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
        noise = rng.normal(0.0, 1.0, n).astype(np.float32)
        f0, f1 = (260.0, 1400.0) if up else (1200.0, 280.0)
        f = np.linspace(f0, f1, n, dtype=np.float32)
        env = np.sin(np.pi * t / dur) ** 1.4
        tone = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * 0.45
        air = np.convolve(noise, np.ones(16, dtype=np.float32) / 16.0, mode="same") * 0.55
        return (tone + air) * env

    def _entry_ping() -> np.ndarray:
        dur = 0.42
        t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
        p1 = np.sin(2 * np.pi * 880.0 * t) * np.exp(-t * 18.0)
        p2 = np.where(t >= 0.08, np.sin(2 * np.pi * 1318.5 * (t - 0.08)) * np.exp(-(t - 0.08) * 14.0), 0.0)
        sub_f = 130.0 * np.exp(-t * 18.0) + 52.0
        sub = np.sin(2 * np.pi * np.cumsum(sub_f) / sr) * np.exp(-t * 10.0) * 0.75
        return 0.55 * p1 + 0.65 * p2 + sub

    def _breakout_boom() -> np.ndarray:
        dur = 0.75
        t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
        sub_f = 160.0 * np.exp(-t * 14.0) + 42.0
        boom = np.sin(2 * np.pi * np.cumsum(sub_f) / sr) * np.exp(-t * 4.2)
        punch = np.sin(2 * np.pi * 520.0 * t) * np.exp(-t * 35.0) * 0.5
        return boom * 0.95 + punch

    def _target_chime() -> np.ndarray:
        dur = 1.05
        t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
        out = np.zeros_like(t)
        notes = [(0.00, 1046.5), (0.07, 1318.5), (0.14, 1568.0), (0.22, 2093.0)]
        for st, fq in notes:
            m = t >= st
            dt = t[m] - st
            bell = (np.sin(2 * np.pi * fq * dt) + 0.4 * np.sin(2 * np.pi * fq * 2.0 * dt)) * np.exp(-dt * 5.2)
            out[m] += bell * 0.42
        return out

    if pole_end > 0:
        _add(pole_end, _pop(660.0), gain=0.56)
    for si, (start, duration) in enumerate(swing_times):
        t_pt = start + duration
        freq = 587.33 * (2.0 ** (si / 12.0))
        _add(t_pt, _pop(freq, dur=0.16), gain=0.60)
    _add(channel_t, _whoosh(0.45, up=True), gain=0.40)
    if has_neckline:
        _add(neckline_t, _pop(987.77, dur=0.18), gain=0.62)
    _add(entry_t, _entry_ping(), gain=0.72, duck_amt=0.25)
    _add(box_t, _pop(1174.66, dur=0.14), gain=0.50)
    _add(card_in_t, _whoosh(0.34, up=True), gain=0.35)
    _add(card_out_t, _whoosh(0.30, up=False), gain=0.32)
    _add(drop_time, _breakout_boom(), gain=0.82, duck_amt=0.22)
    if target_time is not None:
        _add(target_time, _target_chime(), gain=0.80, duck_amt=0.28)

    mixed = audio * duck[:, None] * 0.86 + sfx
    mixed = np.tanh(mixed * 1.15) * 0.94
    pcm = (np.clip(mixed, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _detect_bass_drop_sec(audio_path: Path, min_drop_sec: float = 16.0, tail_needed: float = 8.0) -> float:
    """Detect the sharpest build-up -> bass-drop transition in a track using low-frequency RMS energy."""
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-i", str(audio_path),
            "-af", "lowpass=f=220", "-ac", "1", "-ar", "8000", "-f", "s16le", "-",
        ],
        capture_output=True,
        check=True,
    )
    samples = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    sr = 8000
    total_sec = len(samples) / sr
    if total_sec < min_drop_sec + 4.0:
        return max(0.0, total_sec - tail_needed)

    win = int(0.25 * sr)
    n_wins = len(samples) // win
    if n_wins < 20:
        return min_drop_sec
    rms = np.sqrt(np.mean(samples[: n_wins * win].reshape(n_wins, win) ** 2, axis=1))
    times = np.arange(n_wins) * 0.25

    best_score = -1.0
    best_t = min_drop_sec
    max_search_t = min(total_sec - tail_needed, 90.0)
    for i in range(12, n_wins - 12):
        t = float(times[i])
        if t < min_drop_sec or t > max_search_t:
            continue
        pre = float(np.mean(rms[i - 8 : i])) + 1e-4
        post = float(np.mean(rms[i : i + 10]))
        # Favor sharp energy jump into high-energy bass drop
        score = (post - pre) * (post / pre) * post
        if score > best_score:
            best_score = score
            best_t = t
    return best_t


def _prepare_synced_music(
    music_spec: str,
    out_wav: Path,
    duration: float = 24.0,
    drop_time: float = 16.0,
    manual_drop_sec: float = 0.0,
) -> bool:
    """Download/load a hot track and align its exact bass drop to `drop_time` (breakout launch)."""
    spec = (music_spec or "").strip()
    if not spec or spec.lower() == "synth":
        return False

    cache_dir = Path(tempfile.gettempdir()) / "chart_replay_music_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    src_audio: Path | None = None
    label = spec

    if spec.lower() in HOT_MUSIC_PRESETS:
        url, label = HOT_MUSIC_PRESETS[spec.lower()]
        cached = cache_dir / f"{spec.lower()}.mp3"
        if not cached.exists():
            subprocess.run(
                [sys.executable, "-m", "yt_dlp", "-q", "-x", "--audio-format", "mp3", "--audio-quality", "0", "-o", str(cache_dir / f"{spec.lower()}.%(ext)s"), url],
                check=True,
            )
        src_audio = cached
    elif spec.startswith(("http://", "https://")):
        key = str(abs(hash(spec)))[:12]
        cached = cache_dir / f"url_{key}.mp3"
        if not cached.exists():
            subprocess.run(
                [sys.executable, "-m", "yt_dlp", "-q", "-x", "--audio-format", "mp3", "--audio-quality", "0", "-o", str(cache_dir / f"url_{key}.%(ext)s"), spec],
                check=True,
            )
        src_audio = cached
    else:
        p = Path(spec).expanduser().resolve()
        if p.exists():
            src_audio = p

    if src_audio is None or not src_audio.exists():
        return False

    drop_at = manual_drop_sec if manual_drop_sec > 0 else _detect_bass_drop_sec(src_audio, min_drop_sec=drop_time, tail_needed=max(4.0, duration - drop_time))
    start_sec = max(0.0, drop_at - drop_time)
    fade_out_st = max(0.5, duration - 1.3)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{start_sec:.2f}", "-t", f"{duration:.2f}", "-i", str(src_audio),
            "-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_st:.2f}:d=1.3,loudnorm=I=-14:TP=-1.5:LRA=11",
            "-ar", "44100", "-ac", "2", str(out_wav),
        ],
        check=True,
    )
    print(f"[music] Đã ghép nhạc '{label}' | tự khớp bass drop tại {drop_at:.1f}s -> đúng nhịp breakout {drop_time:.1f}s (cắt từ {start_sec:.1f}s).")
    return True


def _generate_realistic_ohlcv_from_waypoints(
    waypoints: list[tuple[int, float, float, str]],
    start_ts: int,
    step_sec: int = 86400,
    volatility: float = 0.012,
    base_vol: float = 18000.0,
    seed: int = 42,
) -> list[tuple[int, float, float, float, float, float]]:
    """Generate realistic OHLCV candles via Brownian-bridge micro-waves + market-like wicks & volume."""
    rng = random.Random(seed)
    n_bars = waypoints[-1][0] + 1
    closes = [0.0] * n_bars
    vol_mults = [1.0] * n_bars
    tags = [""] * n_bars

    for wi in range(len(waypoints) - 1):
        i0, p0, vm0, tag0 = waypoints[wi]
        i1, p1, vm1, tag1 = waypoints[wi + 1]
        span = max(1, i1 - i0)
        closes[i0] = p0
        vol_mults[i0] = vm0
        tags[i0] = tag0
        # Brownian bridge between waypoint i0 and i1 so price hits exact structural pivots naturally
        noise = [0.0]
        for k in range(1, span):
            noise.append(noise[-1] + rng.gauss(0.0, volatility * p0))
        end_noise = noise[-1] + rng.gauss(0.0, volatility * p0)
        for k in range(1, span):
            frac = k / span
            bridge = noise[k] - frac * end_noise
            # Dampen bridge near endpoints so pivots stay clean
            env = math.sin(frac * math.pi)
            closes[i0 + k] = max(p0 * 0.5, p0 + (p1 - p0) * frac + bridge * 0.55 * env)
            vol_mults[i0 + k] = vm0 + (vm1 - vm0) * frac
        closes[i1] = p1
        vol_mults[i1] = vm1
        tags[i1] = tag1

    ks: list[tuple[int, float, float, float, float, float]] = []
    for i in range(n_bars):
        ts = start_ts + i * step_sec
        c = closes[i]
        o = closes[i - 1] * (1.0 + rng.gauss(0.0, 0.0012)) if i > 0 else c * 1.008
        body_hi, body_lo = max(o, c), min(o, c)
        body = abs(c - o)
        # Exponential wick lengths (realistic market microstructure)
        up_wick = body_hi * (0.0025 + rng.expovariate(1.0 / (volatility * 0.55)))
        dn_wick = body_lo * (0.0025 + rng.expovariate(1.0 / (volatility * 0.55)))
        tag = tags[i]
        if tag == "SC":
            # Selling Climax: wide spread panic drop with strong lower absorption wick
            o = max(o, c * 1.045)
            body_hi, body_lo = max(o, c), min(o, c)
            dn_wick = c * 0.032
            up_wick = c * 0.006
        elif tag == "SPRING":
            # Spring shakeout: pokes below support and closes strongly back inside range
            dn_wick = c * 0.036
            o = c * 0.992
            body_hi, body_lo = max(o, c), min(o, c)
            up_wick = c * 0.007
        elif tag == "SOS":
            # Sign of Strength: wide bullish candle with small wicks
            o = min(o, c * 0.965)
            body_hi, body_lo = max(o, c), min(o, c)
            up_wick = c * 0.005
            dn_wick = c * 0.006
        h = body_hi + up_wick
        l = max(1.0, body_lo - dn_wick)
        spread_factor = 0.75 + 1.4 * (body / max(c * 0.01, 1e-6))
        vol = base_vol * vol_mults[i] * spread_factor * rng.uniform(0.75, 1.35)
        ks.append((ts, round(o, 2), round(h, 2), round(l, 2), round(c, 2), round(vol, 1)))
    return ks


def _build_simulated_wyckoff_accumulation(
    symbol: str = "BTCUSDT",
    interval: str = "1d",
) -> tuple[list[tuple[int, float, float, float, float, float]], dict[str, Any]]:
    """Build a hyper-realistic simulated Wyckoff Accumulation (Phases A-E) grounded in SecondBrain."""
    base = 60000.0 if "BTC" in symbol.upper() else (2600.0 if "XAU" in symbol.upper() else 3000.0)
    disp_sym = "BTC/USDT" if "BTC" in symbol.upper() else ("XAU/USD" if "XAU" in symbol.upper() else symbol.upper())
    if interval not in _INTERVAL_SECONDS:
        raise ValueError("Khung thời gian mô phỏng không hợp lệ.")
    step_sec = _INTERVAL_SECONDS[interval]
    start_ts = int(datetime.datetime(2025, 1, 10, tzinfo=datetime.timezone.utc).timestamp())

    # Classic Wyckoff Accumulation waypoints (bar_idx, close_price, vol_mult, event_tag)
    # Phase A: Downtrend -> PS -> SC (Support) -> AR (Resistance) -> ST
    # Phase B: Range oscillation with drying volume
    # Phase C: Spring (shakeout below Support!) -> Test
    # Phase D: SOS (breakout above Resistance) -> LPS (pullback onto Support = ENTRY LONG!)
    # Phase E: Markup rally to TARGET
    sup = base * 0.84
    res = base * 0.96
    waypoints = [
        (0, base * 1.18, 1.0, ""),
        (8, base * 1.05, 1.1, ""),
        (14, base * 0.92, 1.5, "PS"),
        (18, base * 0.97, 1.0, ""),
        (24, sup * 1.01, 3.2, "SC"),      # Selling Climax (massive volume + lower wick)
        (33, res * 0.995, 1.7, "AR"),     # Automatic Rally (defines Resistance)
        (43, sup * 1.015, 0.72, "ST"),    # Secondary Test (low volume)
        (53, res * 0.985, 0.85, ""),      # Phase B upper test
        (61, sup * 1.02, 0.58, "ST2"),    # Supply drying up
        (69, sup * 0.992, 1.35, "SPRING"),# Phase C: Spring shakeout below Support!
        (76, sup * 1.055, 0.55, "TEST"),  # Low-volume higher-low Test
        (86, res * 1.045, 2.25, "SOS"),   # Phase D: Sign of Strength ("Nhảy qua lạch")
        (93, res * 1.005, 0.52, "LPS"),   # Last Point of Support (retest Resistance -> Support = ENTRY!)
        (103, base * 1.11, 1.75, ""),     # Phase E: Markup wave 1
        (108, base * 1.08, 0.75, ""),     # Micro pullback
        (120, base * 1.24, 2.1, ""),
    ]
    ks = _generate_realistic_ohlcv_from_waypoints(waypoints, start_ts=start_ts, step_sec=step_sec, volatility=0.011, seed=2026)

    sc_idx, ar_idx, st_idx, sp_idx, sos_idx, lps_idx = 24, 33, 43, 69, 86, 93
    sup_price = min(ks[sc_idx][3], ks[st_idx][3])
    res_price = ks[ar_idx][2]
    entry_price = ks[lps_idx][4]
    stop_price = ks[sp_idx][3] * 0.995
    target_price = entry_price + (res_price - sup_price) * 2.15
    rr = (target_price - entry_price) / max(entry_price - stop_price, 1e-6)

    t0_s = datetime.datetime.fromtimestamp(ks[0][0], tz=datetime.timezone.utc).strftime("%d/%m/%Y")
    t1_s = datetime.datetime.fromtimestamp(ks[-1][0], tz=datetime.timezone.utc).strftime("%d/%m/%Y")
    meta = {
        "symbol": f"{disp_sym} (MÔ PHỎNG)",
        "exchange": "MÔ PHỎNG • WYCKOFF",
        "simulated": True,
        "interval": interval,
        "date_label": f"{t0_s} – {t1_s}",
        "pattern_name": "MÔ PHỎNG • WYCKOFF TÍCH LŨY (PHA A–E)",
        "pole_start": (0, ks[0][2]),
        "pole_top": (sc_idx, ks[sc_idx][3]),
        "flag_swings": [
            (sc_idx, ks[sc_idx][3]),
            (ar_idx, ks[ar_idx][2]),
            (st_idx, ks[st_idx][3]),
            (53, ks[53][2]),
            (sp_idx, ks[sp_idx][3]),
            (sos_idx, ks[sos_idx][2]),
            (lps_idx, ks[lps_idx][3]),
        ],
        "res_line": ((sc_idx, res_price), (lps_idx + 4, res_price)),
        "sup_line": ((sc_idx, sup_price), (lps_idx + 4, sup_price)),
        "event_labels": [
            (14, ks[14][3], "PS", "below"),
            (sc_idx, ks[sc_idx][3], "SC", "below"),
            (ar_idx, ks[ar_idx][2], "AR", "above"),
            (st_idx, ks[st_idx][3], "ST", "below"),
            (sp_idx, ks[sp_idx][3], "SPRING!", "below"),
            (sos_idx, ks[sos_idx][2], "SOS", "above"),
            (lps_idx, ks[lps_idx][3], "LPS", "below"),
        ],
        "breakout_idx": next((i for i in range(sp_idx + 1, lps_idx)
                              if ks[i - 1][4] <= res_price < ks[i][4]), -1),
        "entry_idx": lps_idx,
        "entry_price": entry_price,
        "stop_price": stop_price,
        "target_price": target_price,
        "pole_pct": ((res_price - sup_price) / sup_price) * 100.0,
        "rr_ratio": rr,
        "candle_count": len(ks),
    }
    return _verify_events(ks, meta)


def render_chart_replay(
    out_mp4: Path,
    symbol: str = "BTCUSDT",
    interval: str = "auto",
    theme: str = "tradingview_light",
    title: str = "",
    bullets: list[str] | None = None,
    start_date: str = "",
    end_date: str = "",
    anchors: dict[str, Any] | None = None,
    pattern: str = "flag",
    music: str = "mortals_funk",
    music_drop_sec: float = 0.0,
    enable_sfx: bool = True,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Path:
    custom_bullets = bullets is not None
    if pattern.lower() in ("wyckoff", "wyckoff_accumulation"):
        window, meta = _build_simulated_wyckoff_accumulation(symbol=symbol, interval="1d" if interval == "auto" else interval)
        title = "MÔ PHỎNG • " + (title or "WYCKOFF TÍCH LŨY (PHA A–E)")
        if bullets is None:
            bullets = [
                "Pha A–B: Bán tháo (SC) + Hồi tự động (AR) tạo biên Hỗ trợ/Kháng cự; ST khối lượng nhỏ dần cho thấy cung cạn.",
                "Pha C (Spring): Giá quét thủng nhẹ hỗ trợ bẫy phe bán cuối cùng rồi rút chân quay lại vùng gom.",
                "Pha D (SOS → LPS): Giá vượt kháng cự rồi lùi lại kiểm tra. LPS là điểm vào minh họa.",
                "Pha E: Giá rời vùng tích lũy. Đây là dữ liệu mô phỏng, không phải lịch sử giao dịch.",
            ]
    else:
        window, meta = _select_best_timeframe_setup(symbol=symbol, interval=interval, start_date=start_date, end_date=end_date, anchors=anchors)
        if not title:
            title = meta.get("pattern_name") or f"{meta['symbol']} ({meta['interval'].upper()}) • CỜ TĂNG +{meta['pole_pct']:.1f}%"
        if bullets is None:
            bullets = [
                f"Biểu đồ thật {meta['symbol']} khung {meta['interval'].upper()} ({meta['date_label']}): cán cờ +{meta['pole_pct']:.1f}%.",
                "Phá cờ được xác nhận khi nến đóng trên biên kháng cự.",
                f"Điểm vào minh họa {meta['entry_price']:,.1f} → mục tiêu {meta['target_price']:,.1f} (R:R ≈ {meta['rr_ratio']:.1f}:1).",
                "Nội dung minh họa kiến thức, không phải khuyến nghị đầu tư.",
            ]

    CW, CH = 1960, 1380
    is_light = theme == "tradingview_light"
    line_dark = (35, 30, 25) if is_light else (240, 244, 248)

    counts, times = _replay_timeline(meta, len(window), fps)
    with tempfile.TemporaryDirectory(prefix="tv_snaps_") as td:
        snaps, coords = _render_tradingview_snapshots(window, meta, theme, Path(td), cw=CW, ch=CH, counts=counts)

    pole_p0, pole_p1 = coords["pole_start"], coords["pole_top"]
    swings_xy = coords["flag_swings"]
    event_labels_xy = coords.get("event_labels", [])
    res_p0, res_p1 = coords["res_line"]
    sup_p0, sup_p1 = coords["sup_line"]
    neck_xy = coords.get("neckline")
    entry_xy, stop_xy, target_xy = coords["entry_xy"], coords["stop_xy"], coords["target_xy"]

    duration = 30.0
    drop_t = times["breakout_idx"]
    target_t = times["target_hit_idx"]
    total_frames = int(duration * fps)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    raw_mp4 = out_mp4.parent / "_tv_lwc_raw.mp4"
    wav_path = out_mp4.parent / "_tv_lwc_beat.wav"
    music_ok = False
    try:
        music_ok = _prepare_synced_music(music, wav_path, duration=duration, drop_time=drop_t, manual_drop_sec=music_drop_sec)
    except Exception as exc:
        print(f"[music] Không tải được nhạc '{music}' ({exc}) -> chuyển về beat điện tử tích hợp.")
    if not music_ok:
        _synth_electronic_beat(wav_path, duration=duration, drop_time=drop_t)
    draw_pole = bool(meta.get("draw_pole", True))
    swings_start = 2.8 if draw_pole else 0.6
    swings_dur = 4.6 if draw_pole else 6.8
    swing_times = _swing_timeline(meta["flag_swings"], counts, fps, swings_start, swings_dur)
    if enable_sfx:
        _mix_point_sfx(
            wav_path,
            swing_times=swing_times,
            pole_end=2.8 if draw_pole else -1.0,
            channel_t=7.4,
            neckline_t=times["neckline_breakout_idx"],
            entry_t=times["entry_idx"],
            box_t=12.4,
            card_in_t=15.2,
            card_out_t=20.2,
            drop_time=drop_t,
            target_time=target_t,
            has_neckline=neck_xy is not None,
        )
    writer = cv2.VideoWriter(str(raw_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))

    max_card_w, max_card_h = 1012, 1260
    full_card_w = max_card_w
    full_card_h = int(round(full_card_w * CH / CW))
    # Persistent smoothed camera state starting cleanly at the first active stroke point
    init_pt = pole_p0 if draw_pole or not swings_xy else swings_xy[0]
    sm_cam_x = max(560.0, min(CW - 560.0, float(init_pt[0])))
    sm_cam_y = max(520.0, min(CH - 520.0, float(init_pt[1])))
    sm_src_w = 1120.0
    sm_card_h = float(max_card_h)
    sm_tilt = 0.0

    for f_idx in range(total_frames):
        t = f_idx / fps
        vis_count = counts[f_idx]
        base_chart = snaps[vis_count].copy()
        chart = base_chart.copy()
        cursor_pos: tuple[int, int] | None = None

        # Visual hierarchy colors (secondary lines stay slender/subtle so hero lines & candles pop)
        pole_col = (110, 118, 130) if is_light else (160, 175, 195)
        zig_col = (55, 75, 140) if is_light else (185, 210, 245)
        res_col = (45, 95, 200) if is_light else (72, 210, 165)
        sup_col = (45, 95, 200) if is_light else (70, 195, 235)
        neck_col = (210, 100, 15) if is_light else (55, 195, 255)  # BGR: bright amber-gold on dark!

        # Phase 1 (optional Flagpole — skipped when draw_pole=False so pattern swings start seamlessly on beat)
        if draw_pole and t >= 0.5:
            p = _ease_in_out((t - 0.5) / 2.3)
            cx, cy = _draw_dashed_line(chart, pole_p0, pole_p1, pole_col, thickness=2, dash=12, gap=9, progress=p)
            if t < 2.8:
                cursor_pos = (cx, cy)

        # Phase 2: Zig-zag swings (per-segment smoothstep easing for slow, readable connections!)
        if len(swings_xy) >= 2 and t >= swings_start:
            for si, (seg_t0, seg_dur) in enumerate(swing_times):
                if t >= seg_t0:
                    raw_p = min(1.0, (t - seg_t0) / seg_dur)
                    seg_p = _ease_in_out(raw_p)
                    cx, cy = _draw_dashed_line(chart, swings_xy[si], swings_xy[si + 1], zig_col, thickness=2, dash=11, gap=8, progress=seg_p)
                    if raw_p < 1.0:
                        cursor_pos = (cx, cy)
                    elif t - (seg_t0 + seg_dur) < 0.70:
                        _draw_particles(chart, swings_xy[si + 1][0], swings_xy[si + 1][1], t - (seg_t0 + seg_dur), seed=30 + si)

        # Phase 3a (7.4s–9.6s): Bullish Flag channel (SECONDARY context: very light 0.10 fill + slender 2px lines!)
        if t >= 7.4:
            rp = _ease_in_out((t - 7.4) / 2.0)
            poly = np.array([res_p0, res_p1, sup_p1, sup_p0], dtype=np.int32)
            ov = chart.copy()
            cv2.fillPoly(ov, [poly], (175, 215, 245) if is_light else (110, 45, 130))
            chart = cv2.addWeighted(ov, 0.11 * rp, chart, 1.0 - 0.11 * rp, 0)
            rx, ry = int(res_p0[0] + (res_p1[0] - res_p0[0]) * rp), int(res_p0[1] + (res_p1[1] - res_p0[1]) * rp)
            sx, sy = int(sup_p0[0] + (sup_p1[0] - sup_p0[0]) * rp), int(sup_p0[1] + (sup_p1[1] - sup_p0[1]) * rp)
            cv2.line(chart, res_p0, (rx, ry), res_col, 2, cv2.LINE_AA)
            cv2.line(chart, sup_p0, (sx, sy), sup_col, 2, cv2.LINE_AA)
            if t < 8.4:
                cursor_pos = (rx, ry)
            if rp > 0.65:
                cv2.putText(chart, "Flag Resistance", (res_p0[0] + 18, res_p0[1] - 12), cv2.FONT_HERSHEY_DUPLEX, 0.68, res_col, 1, cv2.LINE_AA)
                cv2.putText(chart, "Flag Support", (sup_p0[0] + 15, sup_p0[1] + 28), cv2.FONT_HERSHEY_DUPLEX, 0.68, sup_col, 1, cv2.LINE_AA)

        # Phase 3b (8.4s–10.0s): Inverse H&S Neckline (PRIMARY hero breakout line drawn cleanly ON TOP!)
        if neck_xy is not None and t >= 8.4:
            np_prog = _ease_in_out((t - 8.4) / 1.5)
            nx, ny = _draw_dashed_line(chart, neck_xy[0], neck_xy[1], neck_col, thickness=3, dash=14, gap=8, progress=np_prog)
            if t < 9.9:
                cursor_pos = (nx, ny)
            if np_prog > 0.55:
                lbl_nk = "NECKLINE (H&S)"
                (ntw, nth), _ = cv2.getTextSize(lbl_nk, cv2.FONT_HERSHEY_DUPLEX, 0.62, 2)
                lx = max(16, neck_xy[0][0] - 10)
                ly = max(36, neck_xy[0][1] - 18)
                cv2.rectangle(chart, (lx - 8, ly - nth - 6), (lx + ntw + 8, ly + 6), (30, 38, 52), -1)
                cv2.rectangle(chart, (lx - 8, ly - nth - 6), (lx + ntw + 8, ly + 6), neck_col, 1, cv2.LINE_AA)
                cv2.putText(chart, lbl_nk, (lx, ly), cv2.FONT_HERSHEY_DUPLEX, 0.62, neck_col, 2, cv2.LINE_AA)

        # Structural event badges (L.SHOULDER, HEAD, R.SHOULDER, RETEST / Wyckoff events) synced smoothly to swing phase
        ev_start = swings_start + 0.65
        ev_span = max(2.0, swings_dur - 0.9)
        if event_labels_xy and t >= ev_start:
            n_ev = len(event_labels_xy)
            ev_prog = _ease_in_out((t - ev_start) / ev_span) * n_ev
            for ei, ((ex, ey), lbl, pos) in enumerate(event_labels_xy):
                if ev_prog >= ei and meta["event_labels"][ei][0] < vis_count:
                    is_spring = "SPRING" in lbl.upper() or "HEAD" in lbl.upper()
                    is_sos = "SOS" in lbl.upper() or "RETEST" in lbl.upper()
                    bg = (35, 110, 235) if is_spring else ((20, 150, 90) if is_sos else (50, 62, 82))
                    dy = -34 if pos == "above" else 36
                    cv2.circle(chart, (ex, ey), 6, bg, -1, cv2.LINE_AA)
                    cv2.circle(chart, (ex, ey), 8, (255, 255, 255), 1, cv2.LINE_AA)
                    (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_DUPLEX, 0.56, 1)
                    px0, py0 = max(12, ex - tw // 2 - 10), max(12, ey + dy - th - 6)
                    px1, py1 = min(CW - 12, px0 + tw + 20), py0 + th + 14
                    cv2.rectangle(chart, (px0, py0), (px1, py1), bg, -1)
                    cv2.rectangle(chart, (px0, py0), (px1, py1), (220, 230, 240), 1, cv2.LINE_AA)
                    cv2.putText(chart, lbl, (px0 + 10, py1 - 6), cv2.FONT_HERSHEY_DUPLEX, 0.56, (255, 255, 255), 1, cv2.LINE_AA)

        # Phase 4 (11.0s–14.4s): Entry + TradingView Long Position Tool (clean subtle fill, slender borders)
        if t >= times["entry_idx"]:
            ep = _ease_out_back((t - times["entry_idx"]) / 0.75)
            cv2.circle(chart, entry_xy, int(13 * min(1.12, ep)), (45, 28, 175), -1, cv2.LINE_AA)
            cv2.circle(chart, entry_xy, int(17 * min(1.12, ep)), (255, 255, 255), 2, cv2.LINE_AA)
            bx0, by0 = entry_xy[0] + 24, entry_xy[1] - 20
            bx1, by1 = bx0 + int(205 * min(1.0, ep)), by0 + 40
            cv2.rectangle(chart, (bx0, by0), (bx1, by1), (45, 28, 175), -1)
            if ep > 0.6:
                cv2.putText(chart, "ENTRY LONG", (bx0 + 14, by0 + 28), cv2.FONT_HERSHEY_DUPLEX, 0.72, (255, 255, 255), 2, cv2.LINE_AA)
            _draw_particles(chart, entry_xy[0], entry_xy[1], t - times["entry_idx"], seed=77)

        if t >= 12.4:
            zp = _ease_in_out((t - 12.4) / 1.8)
            box_r = int(entry_xy[0] + (target_xy[0] + 95 - entry_xy[0]) * zp)
            ov = chart.copy()
            cv2.rectangle(ov, (entry_xy[0], target_xy[1]), (box_r, entry_xy[1]), (135, 210, 120), -1)
            cv2.rectangle(ov, (entry_xy[0], entry_xy[1]), (box_r, stop_xy[1]), (145, 140, 235), -1)
            chart = cv2.addWeighted(ov, 0.18, chart, 0.82, 0)
            cv2.line(chart, (entry_xy[0], target_xy[1]), (box_r, target_xy[1]), (85, 210, 110) if not is_light else (90, 155, 25), 2, cv2.LINE_AA)
            cv2.line(chart, (entry_xy[0], stop_xy[1]), (box_r, stop_xy[1]), (110, 110, 235) if not is_light else (70, 70, 215), 2, cv2.LINE_AA)
            if zp > 0.55:
                cv2.putText(chart, f"TARGET ({meta['target_price']:,.0f})", (entry_xy[0] + 16, target_xy[1] - 12), cv2.FONT_HERSHEY_DUPLEX, 0.72, (110, 245, 155) if not is_light else (70, 135, 20), 2, cv2.LINE_AA)
                cv2.putText(chart, f"SL ({meta['stop_price']:,.0f})", (entry_xy[0] + 16, stop_xy[1] + 28), cv2.FONT_HERSHEY_DUPLEX, 0.68, (130, 135, 245) if not is_light else (60, 60, 210), 2, cv2.LINE_AA)
            mx = entry_xy[0] - 24
            cv2.arrowedLine(chart, (mx, entry_xy[1]), (mx, target_xy[1]), (65, 165, 245), 2, cv2.LINE_AA, tipLength=0.04)
            cv2.putText(chart, f"R:R {meta['rr_ratio']:.1f}", (mx - 108, (entry_xy[1] + target_xy[1]) // 2), cv2.FONT_HERSHEY_DUPLEX, 0.68, (65, 165, 245), 2, cv2.LINE_AA)
            cx, cy = _draw_dashed_line(chart, entry_xy, target_xy, (95, 100, 108) if is_light else (200, 215, 230), thickness=2, dash=12, gap=9, progress=zp)
            if t < 14.3:
                cursor_pos = (cx, cy)

        # Phase 5 (Breakout Bar Replay, t >= drop_t):
        # Fade secondary drawings smoothly to 18% so live running candles + Target line are 100% hero!
        if t >= drop_t:
            fade_p = _ease_in_out((t - drop_t) / 1.4)
            draw_alpha = 1.0 - 0.82 * fade_p
            chart = cv2.addWeighted(chart, draw_alpha, base_chart, 1.0 - draw_alpha, 0)
            box_r = target_xy[0] + 95
            _draw_dashed_line(chart, (entry_xy[0] - 40, target_xy[1]), (box_r, target_xy[1]), (85, 235, 140) if not is_light else (75, 160, 25), thickness=2, progress=1.0)
            cv2.putText(chart, f"TARGET {meta['target_price']:,.0f}", (entry_xy[0] + 16, target_xy[1] - 12), cv2.FONT_HERSHEY_DUPLEX, 0.80, (120, 255, 175) if not is_light else (60, 145, 20), 2, cv2.LINE_AA)

        if target_t is not None and t >= target_t:
            _draw_particles(chart, target_xy[0], target_xy[1], t - target_t, seed=99)
            _draw_particles(chart, target_xy[0] - 70, target_xy[1] + 15, t - (target_t + 0.15), seed=101)
        if cursor_pos:
            _draw_cursor(chart, cursor_pos[0], cursor_pos[1])

        # Silky-smooth 4-Stage Camera with low-pass exponential damping (zero abrupt snaps!)
        if cursor_pos is not None:
            active_x, active_y = float(cursor_pos[0]), float(cursor_pos[1])
        elif t < 10.2:
            active_x = float((res_p0[0] + res_p1[0]) * 0.5)
            active_y = float((res_p0[1] + sup_p1[1]) * 0.5)
        else:
            active_x, active_y = CW * 0.5, CH * 0.5

        if t < 9.6:
            tgt_card_h = float(max_card_h)
            tgt_src_w = 1100.0
            tgt_cam_x = max(580.0, min(CW - 580.0, active_x))
            tgt_cam_y = max(520.0, min(CH - 520.0, active_y))
            tgt_tilt = 0.0
            lerp_a = 0.085
        elif t < 11.4:
            zoom_out_p = _ease_in_out((t - 9.6) / 1.8)
            tgt_cam_x = CW * 0.5
            tgt_cam_y = CH * 0.5
            tgt_card_h = max_card_h + (full_card_h - max_card_h) * zoom_out_p
            tgt_src_w = 1100.0 + (CW - 1100.0) * zoom_out_p
            tgt_tilt = 0.0
            lerp_a = 0.11
        elif t < drop_t:
            tgt_cam_x, tgt_cam_y = CW * 0.5, CH * 0.5
            tgt_card_h = float(full_card_h)
            tgt_src_w = float(CW)
            tgt_tilt = 0.0
            lerp_a = 0.12
        else:
            zoom_in_p = _ease_in_out(min(1.0, (t - drop_t) / 1.8))
            live_x, live_y = coords["closes"][vis_count - 1]
            tgt_cam_x = CW * 0.5 + (live_x - CW * 0.5) * zoom_in_p
            tgt_cam_y = CH * 0.5 + (live_y - CH * 0.5) * zoom_in_p
            tgt_card_h = full_card_h + (max_card_h - full_card_h) * zoom_in_p
            tgt_src_w = float(CW) + (780.0 - float(CW)) * zoom_in_p
            tgt_tilt = 22.0 * zoom_in_p
            lerp_a = 0.10

        sm_cam_x += (tgt_cam_x - sm_cam_x) * lerp_a
        sm_cam_y += (tgt_cam_y - sm_cam_y) * lerp_a
        sm_src_w += (tgt_src_w - sm_src_w) * lerp_a
        sm_card_h += (tgt_card_h - sm_card_h) * lerp_a
        sm_tilt += (tgt_tilt - sm_tilt) * lerp_a

        card_w = max_card_w
        card_h = int(round(sm_card_h))
        src_w = sm_src_w
        tilt_px = sm_tilt
        src_h = min(float(CH), src_w * (card_h / card_w))
        half_w, half_h = src_w * 0.5, src_h * 0.5
        cam_x = max(half_w, min(CW - half_w, sm_cam_x))
        cam_y = max(half_h, min(CH - half_h, sm_cam_y))
        src = np.float32([
            [cam_x - half_w, cam_y - half_h],
            [cam_x + half_w, cam_y - half_h],
            [cam_x + half_w, cam_y + half_h],
            [cam_x - half_w, cam_y + half_h],
        ])
        dst = np.float32([
            [tilt_px, 0],
            [card_w - tilt_px * 0.35, tilt_px * 0.45],
            [card_w, card_h],
            [tilt_px * 0.35, card_h - tilt_px * 0.45],
        ])
        crop = cv2.warpPerspective(chart, cv2.getPerspectiveTransform(src, dst), (card_w, card_h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
        # Brief cinematic RGB chromatic pop when candles smash into Target!
        if target_t is not None and target_t <= t <= target_t + 0.9:
            pop = math.sin(((t - target_t) / 0.9) * math.pi)
            shift = max(2, int(round(7 * pop)))
            b, g, r = cv2.split(crop)
            r_s = np.roll(r, shift, axis=1)
            b_s = np.roll(b, -shift, axis=1)
            crop = cv2.merge([b_s, g, r_s])

        outer_bg = (229, 231, 235) if is_light else (15, 23, 42)
        pil_frame = Image.new("RGBA", (width, height), (*outer_bg, 255))
        draw = ImageDraw.Draw(pil_frame)
        stage_top, stage_h = 220, 1280
        cx0 = (width - card_w) // 2
        cy0 = stage_top + (stage_h - card_h) // 2
        draw.rounded_rectangle((cx0 + 10, cy0 + 14, cx0 + card_w + 10, cy0 + card_h + 14), radius=30, fill=(15, 23, 42, 48))
        crop_pil = Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)).convert("RGBA")
        mask = Image.new("L", (card_w, card_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, card_w, card_h), radius=28, fill=255)
        pil_frame.paste(crop_pil, (cx0, cy0), mask)
        draw.rounded_rectangle((cx0, cy0, cx0 + card_w, cy0 + card_h), radius=28, outline=(203, 213, 225, 255) if is_light else (56, 189, 248, 160), width=3)

        # Top crisp title bar
        draw.rounded_rectangle((38, 84, width - 38, 192), radius=24, fill=(15, 23, 42, 245), outline=(37, 99, 235, 255), width=3)
        draw.text((70, 102), f"{meta['exchange']} • {meta['date_label']}", fill=(56, 189, 248, 255), font=_font(20, True))
        draw.text((70, 134), title, fill=(255, 255, 255, 255), font=_font(32, True))

        if times["neckline_breakout_idx"] is not None and times["neckline_breakout_idx"] <= t < 11:
            mood, react_txt, react_col = "alert", "Nến đóng trên đường cổ", (245, 158, 11, 255)
        elif t < 11.0:
            mood, react_txt, react_col = "thinking", f"Dò cấu trúc nến {meta['symbol']}...", (14, 165, 233, 255)
        elif t < 15.2:
            mood, react_txt, react_col = "alert", f"Giá vào dự kiến {meta['entry_price']:,.0f} | R:R {meta['rr_ratio']:.1f}:1", (236, 72, 153, 255)
        elif t < 21:
            mood, react_txt, react_col = "explain", "Phân tích mô hình • TungDiLac", (124, 58, 237, 255)
        elif target_t is not None and t >= target_t:
            mood, react_txt, react_col = "celebrate", f"CHẠM TARGET {meta['target_price']:,.0f}!", (22, 163, 74, 255)
        elif times["stop_hit_idx"] is not None and t >= times["stop_hit_idx"]:
            mood, react_txt, react_col = "alert", "ĐÃ CHẠM DỪNG LỖ", (220, 70, 70, 255)
        elif vis_count == len(window):
            mood, react_txt, react_col = "explain", "CHƯA ĐẠT TARGET", (245, 158, 11, 255)
        elif t < drop_t:
            mood, react_txt, react_col = "alert", "Đã vào lệnh • Chưa phá cờ", (245, 158, 11, 255)
        else:
            label = "Mô phỏng • Vượt kháng cự" if meta["simulated"] else "Nến đóng trên biên cờ"
            mood, react_txt, react_col = "alert", label, (245, 158, 11, 255)

        pil_frame.alpha_composite(_draw_trader_character(mood, size=200, bounce=(t * 1.3) % 1.0), (42, height - 355))
        draw.rounded_rectangle((256, height - 295, width - 42, height - 210), radius=24, fill=(15, 23, 42, 242), outline=react_col, width=4)
        draw.text((286, height - 270), react_txt, fill=(255, 255, 255, 255), font=_font(31, True))
        draw.text((258, height - 188), "@TungDiLac • Kiến thức Trading & Tài chính", fill=(71, 85, 105, 255) if is_light else (148, 163, 184, 255), font=_font(23, True))

        if 15.2 <= t <= 20.6:
            kw, kh = 900, 1120
            card_title = meta.get("pattern_name", "MÔ HÌNH CỜ TĂNG • BULLISH FLAG")
            card_im = _draw_knowledge_card(
                kw,
                kh,
                (t - 15.6) / 4.4,
                card_title,
                f"TungDiLac • {meta['symbol']} {meta['interval'].upper()}",
                bullets,
                sections=None if custom_bullets else meta.get("card_sections") or None,
                dual_ihs_flag=neck_xy is not None,
                simulated=meta["simulated"],
            )
            if t < 15.75:
                ep_c = _ease_out_back((t - 15.2) / 0.55)
                sc, x_off = ep_c, int((1.0 - min(1.0, ep_c)) * -300)
            elif t > 20.05:
                op = _ease_in_out((t - 20.05) / 0.55)
                sc, x_off = max(0.2, 1.0 - 0.55 * op), int(op * 740)
            else:
                sc, x_off = 1.0, 0
            nw, nh = max(40, int(kw * sc)), max(40, int(kh * sc))
            pil_frame = Image.alpha_composite(pil_frame, Image.new("RGBA", (width, height), (15, 23, 42, 125)))
            pil_frame.alpha_composite(card_im.resize((nw, nh), Image.LANCZOS), ((width - nw) // 2 + x_off, (height - nh) // 2 - 30))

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


def dump_real_pivots(
    symbol: str = "BTCUSDT",
    interval: str = "1d",
    start_date: str = "",
    end_date: str = "",
    radius: int = 3,
) -> None:
    """Print real OHLCV local swing highs & lows so agents/users can pick exact anchor dates with zero drift."""
    ks, disp_symbol, exchange = _fetch_real_ohlcv(symbol, "1d" if interval == "auto" else interval, start_date=start_date, end_date=end_date)
    n = len(ks)
    print(f"=== REAL SWING PIVOTS: {disp_symbol} ({interval}, {exchange}) | {n} bars ===")
    pivots: list[tuple[str, str, float, float, float]] = []
    for i in range(radius, n - radius):
        hi_w = max(ks[k][2] for k in range(i - radius, i + radius + 1))
        lo_w = min(ks[k][3] for k in range(i - radius, i + radius + 1))
        fmt = "%Y-%m-%d" if interval in ("1d", "auto") else "%Y-%m-%dT%H:%MZ"
        dt = datetime.datetime.fromtimestamp(ks[i][0], datetime.timezone.utc).strftime(fmt)
        if ks[i][2] >= hi_w:
            pivots.append((dt, "HIGH", ks[i][2], ks[i][3], ks[i][4]))
        if ks[i][3] <= lo_w:
            pivots.append((dt, "LOW ", ks[i][2], ks[i][3], ks[i][4]))
    for dt, kind, h, l, c in pivots:
        print(f"  {dt} | {kind} | H={h:,.2f}  L={l:,.2f}  C={c:,.2f}")


def render_preview_png(
    out_png: Path,
    symbol: str = "BTCUSDT",
    interval: str = "auto",
    theme: str = "dark_neon",
    start_date: str = "",
    end_date: str = "",
    anchors: dict[str, Any] | None = None,
    pattern: str = "flag",
) -> Path:
    """Fast ~2s overview PNG preview showing all trendlines, neckline, swings & Entry/SL/Target before rendering video."""
    if pattern.lower() in ("wyckoff", "wyckoff_accumulation"):
        window, meta = _build_simulated_wyckoff_accumulation(symbol=symbol, interval="1d" if interval == "auto" else interval)
    else:
        window, meta = _select_best_timeframe_setup(symbol=symbol, interval=interval, start_date=start_date, end_date=end_date, anchors=anchors)

    CW, CH = 1960, 1380
    is_light = theme == "tradingview_light"
    with tempfile.TemporaryDirectory(prefix="tv_prev_") as td:
        snaps, coords = _render_tradingview_snapshots(window, meta, theme, Path(td), cw=CW, ch=CH)

    chart = snaps[len(window)].copy()
    swings_xy = coords["flag_swings"]
    res_p0, res_p1 = coords["res_line"]
    sup_p0, sup_p1 = coords["sup_line"]
    neck_xy = coords.get("neckline")
    entry_xy, stop_xy, target_xy = coords["entry_xy"], coords["stop_xy"], coords["target_xy"]

    zig_col = (55, 75, 140) if is_light else (185, 210, 245)
    res_col = (45, 95, 200) if is_light else (72, 210, 165)
    sup_col = (45, 95, 200) if is_light else (70, 195, 235)
    neck_col = (210, 100, 15) if is_light else (55, 195, 255)

    for si in range(len(swings_xy) - 1):
        _draw_dashed_line(chart, swings_xy[si], swings_xy[si + 1], zig_col, thickness=2, dash=11, gap=8, progress=1.0)
    poly = np.array([res_p0, res_p1, sup_p1, sup_p0], dtype=np.int32)
    ov = chart.copy()
    cv2.fillPoly(ov, [poly], (175, 215, 245) if is_light else (110, 45, 130))
    chart = cv2.addWeighted(ov, 0.11, chart, 0.89, 0)
    cv2.line(chart, res_p0, res_p1, res_col, 2, cv2.LINE_AA)
    cv2.line(chart, sup_p0, sup_p1, sup_col, 2, cv2.LINE_AA)
    cv2.putText(chart, "Flag Resistance", (res_p0[0] + 18, res_p0[1] - 12), cv2.FONT_HERSHEY_DUPLEX, 0.68, res_col, 1, cv2.LINE_AA)
    cv2.putText(chart, "Flag Support", (sup_p0[0] + 15, sup_p0[1] + 28), cv2.FONT_HERSHEY_DUPLEX, 0.68, sup_col, 1, cv2.LINE_AA)
    if neck_xy is not None:
        _draw_dashed_line(chart, neck_xy[0], neck_xy[1], neck_col, thickness=3, dash=14, gap=8, progress=1.0)
        cv2.putText(chart, "NECKLINE (H&S)", (max(16, neck_xy[0][0] - 10), max(36, neck_xy[0][1] - 18)), cv2.FONT_HERSHEY_DUPLEX, 0.65, neck_col, 2, cv2.LINE_AA)
    for (ex, ey), lbl, pos in coords.get("event_labels", []):
        dy = -34 if pos == "above" else 36
        cv2.circle(chart, (ex, ey), 6, (35, 110, 235), -1, cv2.LINE_AA)
        cv2.putText(chart, lbl, (max(12, ex - 45), max(24, ey + dy)), cv2.FONT_HERSHEY_DUPLEX, 0.56, (255, 255, 255) if not is_light else (20, 20, 30), 1, cv2.LINE_AA)
    box_r = target_xy[0] + 95
    cv2.circle(chart, entry_xy, 12, (45, 28, 175), -1, cv2.LINE_AA)
    cv2.putText(chart, f"ENTRY {meta['entry_price']:,.0f}", (entry_xy[0] + 18, entry_xy[1] + 6), cv2.FONT_HERSHEY_DUPLEX, 0.68, (255, 255, 255) if not is_light else (45, 28, 175), 2, cv2.LINE_AA)
    cv2.line(chart, (entry_xy[0], target_xy[1]), (box_r, target_xy[1]), (85, 210, 110), 2, cv2.LINE_AA)
    cv2.line(chart, (entry_xy[0], stop_xy[1]), (box_r, stop_xy[1]), (110, 110, 235), 2, cv2.LINE_AA)
    cv2.putText(chart, f"TARGET {meta['target_price']:,.0f} (R:R {meta['rr_ratio']:.1f}:1)", (entry_xy[0] + 16, target_xy[1] - 12), cv2.FONT_HERSHEY_DUPLEX, 0.72, (110, 245, 155) if not is_light else (60, 140, 20), 2, cv2.LINE_AA)
    cv2.putText(chart, f"SL {meta['stop_price']:,.0f}", (entry_xy[0] + 16, stop_xy[1] + 28), cv2.FONT_HERSHEY_DUPLEX, 0.68, (130, 135, 245) if not is_light else (60, 60, 210), 2, cv2.LINE_AA)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_png), chart)
    return out_png


def main() -> int:
    parser = argparse.ArgumentParser(description="Render genuine TradingView 9:16 chart replay video from real BTC/USDT or XAU/USD candles.")
    parser.add_argument("--out", default="", help="Output MP4 path (required unless --preview-png or --dump-pivots is used)")
    parser.add_argument("--preview-png", default="", help="Fast ~2s overview PNG preview to verify trendlines/neckline BEFORE rendering video")
    parser.add_argument("--dump-pivots", action="store_true", help="Print real OHLCV local swing highs & lows (date, high, low, close) to pick exact anchor points")
    parser.add_argument("--symbol", default="BTCUSDT", help="Symbol: BTCUSDT, XAUUSD, ETHUSDT, SOLUSDT")
    parser.add_argument("--interval", default="auto", help="Timeframe: auto, 1d, 4h, 1h, 15m, 5m (auto steps down if too few candles)")
    parser.add_argument("--start-date", default="", help="Optional start date (YYYY-MM-DD or DD/MM/YYYY), e.g. 2024-01-23")
    parser.add_argument("--end-date", default="", help="Optional end date (YYYY-MM-DD or DD/MM/YYYY), e.g. 2024-11-30")
    parser.add_argument("--anchors-json", default="", help="Optional JSON file with exact trendline anchor dates/prices matching user's reference screenshot")
    parser.add_argument("--pattern", default="flag", choices=["flag", "wyckoff_accumulation"], help="Pattern mode: 'flag' (real market chart) or 'wyckoff_accumulation' (hyper-realistic simulated TradingView chart from SecondBrain)")
    parser.add_argument("--theme", choices=["tradingview_light", "dark_neon"], default="tradingview_light")
    parser.add_argument("--title", default="", help="Optional custom title")
    parser.add_argument("--knowledge", default="", help="Optional /tmp/cs_knowledge.json from read_secondbrain.py")
    parser.add_argument("--block", type=str.upper, help="Một khối đã duyệt cho thẻ kiến thức")
    parser.add_argument("--music", default="mortals_funk", help="Hot music preset (vn_tai_sinh, vn_cat_doi, mortals_funk, memory_reboot, metamorphosis, cyberpunk, dangerous_phonk), local MP3/WAV path, URL (TikTok/SoundCloud), or 'synth'")
    parser.add_argument("--music-drop-sec", type=float, default=0.0, help="Optional manual bass-drop timestamp in seconds (0 = auto-detect & sync to 21.0s breakout)")
    parser.add_argument("--no-sfx", action="store_true", help="Disable point-synced sound effects (pivot pops, Entry ping, Breakout boom, Target chime)")
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args()

    if args.pattern != "flag" and (args.anchors_json or args.dump_pivots or args.start_date or args.end_date):
        parser.error("Không dùng mốc nến thật với biểu đồ mô phỏng.")
    if bool(args.knowledge) != bool(args.block):
        parser.error("Cần dùng --knowledge và --block cùng nhau.")
    bullets = None
    if args.knowledge:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from knowledge import load_source
        args.format, args.preview_draft, args.allow_expired = "short", False, False
        args.web_url = "https://cxtungai.github.io/SecondBrain/"
        source, _ = load_source(args)
        context = source["source_context"]
        bullets = [context["title"], context["claim"]]
        if sum(map(len, bullets)) > 400:
            parser.error("Tiêu đề và ý chính quá dài cho thẻ kiến thức.")

    if args.dump_pivots:
        dump_real_pivots(symbol=args.symbol, interval=args.interval, start_date=args.start_date, end_date=args.end_date)
        if not args.preview_png and not args.out:
            return 0

    anchors = None
    if args.anchors_json:
        anchors = json.loads(Path(args.anchors_json).expanduser().resolve().read_text(encoding="utf-8"))

    if args.preview_png:
        prev_path = render_preview_png(
            Path(args.preview_png).expanduser().resolve(),
            symbol=args.symbol,
            interval=args.interval,
            theme=args.theme,
            start_date=args.start_date,
            end_date=args.end_date,
            anchors=anchors,
            pattern=args.pattern,
        )
        print(f"OK rendered 2s trendline preview PNG -> {prev_path}")
        if not args.out:
            return 0

    if not args.out:
        parser.error("--out is required when not using --preview-png or --dump-pivots alone")

    out_path = render_chart_replay(
        Path(args.out).expanduser().resolve(),
        symbol=args.symbol,
        interval=args.interval,
        theme=args.theme,
        title=args.title,
        bullets=bullets,
        start_date=args.start_date,
        end_date=args.end_date,
        anchors=anchors,
        pattern=args.pattern,
        music=args.music,
        music_drop_sec=args.music_drop_sec,
        enable_sfx=not args.no_sfx,
        fps=args.fps,
    )
    print(f"OK chart_replay ({args.pattern}, {args.symbol} {args.interval}, {args.theme}) -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
