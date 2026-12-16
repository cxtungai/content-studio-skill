#!/usr/bin/env python3
"""Render vertical 1080x1920 Dark Documentary x Whiteboard MP4 videos from script JSON.

Guarantees:
  - Single locked Vietnamese voice across the entire video (Edge TTS with 6 retries).
  - Supports 0d SVG/HTML rendering (Chrome headless), OpenAI gpt-image-2, or custom PNGs.
  - Clean bottom subtitles, smooth Ken Burns zoom, subtle progress bar via FFmpeg.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import html
import json
import os
import shutil
import subprocess
import urllib.request
from pathlib import Path
from typing import Any


def _probe_duration(media_path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)],
        text=True,
    ).strip()
    return float(out)


async def _tts_segment_edge(text: str, out_mp3: Path, voice: str, rate: str, max_attempts: int = 6) -> float:
    import edge_tts

    last_err: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            comm = edge_tts.Communicate(text=text, voice=voice, rate=rate)
            await comm.save(str(out_mp3))
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return _probe_duration(out_mp3)
        except Exception as exc:
            last_err = exc
            await asyncio.sleep(min(2.5, 0.5 * attempt))
    raise RuntimeError(f"Edge TTS failed after {max_attempts} attempts: {last_err}")


def _render_svg_card(seg: dict[str, Any], out_png: Path, ep_title: str, idx: int) -> None:
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome:
        raise RuntimeError("Cần cài Google Chrome hoặc Chromium để xuất ảnh chế độ svg 0đ.")

    mode = (seg.get("mode") or ("dark" if idx % 3 == 0 else "whiteboard")).lower()
    headline = html.escape(seg.get("headline") or ep_title)
    points = [html.escape(str(p)) for p in (seg.get("svg_points") or [])][:4]
    if not points:
        raw = str(seg.get("text") or "")
        points = [html.escape(s.strip()) for s in raw.split(".") if s.strip()][:3]

    items_html = "".join(f"<li>{p}</li>" for p in points)
    if mode == "dark":
        doc = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8"><style>
        *{{box-sizing:border-box;margin:0;padding:0}}
        body{{width:1080px;height:1920px;background:radial-gradient(circle at 50% 22%,rgba(220,38,38,.22),transparent 55%),linear-gradient(180deg,#07090f,#0f172a);
        color:#f8fafc;font-family:'Noto Sans','DejaVu Sans',sans-serif;padding:150px 76px 340px;display:flex;flex-direction:column;justify-content:center}}
        .tag{{color:#f87171;font-size:28px;font-weight:800;letter-spacing:3px;text-transform:uppercase;margin-bottom:28px}}
        h1{{font-size:74px;line-height:1.15;font-weight:900;color:#fbbf24;margin-bottom:46px}}
        ul{{list-style:none;display:grid;gap:26px}}
        li{{background:rgba(15,23,42,.88);border:2px solid rgba(148,163,184,.28);border-left:8px solid #f87171;border-radius:20px;padding:30px 34px;font-size:34px;line-height:1.4;color:#e2e8f0}}
        </style></head><body><div class="tag">● PHÂN TÍCH CHUYÊN SÂU</div><h1>{headline}</h1><ul>{items_html}</ul></body></html>"""
    else:
        doc = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8"><style>
        *{{box-sizing:border-box;margin:0;padding:0}}
        body{{width:1080px;height:1920px;background:#f9f7f1;background-image:linear-gradient(to right,rgba(15,23,42,.06) 1px,transparent 1px),linear-gradient(to bottom,rgba(15,23,42,.06) 1px,transparent 1px);
        background-size:44px 44px;color:#0f172a;font-family:'Noto Sans','DejaVu Sans',sans-serif;padding:150px 76px 340px;display:flex;flex-direction:column;justify-content:center}}
        .tag{{display:inline-block;align-self:flex-start;background:#111827;color:#fbbf24;font-size:26px;font-weight:800;letter-spacing:2px;padding:12px 28px;border-radius:999px;margin-bottom:32px;box-shadow:5px 5px 0 #fbbf24}}
        h1{{font-size:68px;line-height:1.16;font-weight:900;margin-bottom:44px}}
        ul{{list-style:none;display:grid;gap:26px}}
        li{{background:#fff;border:4px solid #111827;border-radius:22px;padding:28px 34px;font-size:33px;font-weight:700;line-height:1.4;box-shadow:8px 8px 0 #111827}}
        </style></head><body><div class="tag">WHITEBOARD · CƠ CHẾ</div><h1>{headline}</h1><ul>{items_html}</ul></body></html>"""

    tmp_html = out_png.with_suffix(".html")
    tmp_html.write_text(doc, encoding="utf-8")
    subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--window-size=1080,1920", "--hide-scrollbars", f"--screenshot={out_png}", tmp_html.as_uri()],
        check=True,
        capture_output=True,
    )


def _render_openai_image(
    seg: dict[str, Any],
    out_png: Path,
    api_key: str,
    style: str = "dark_whiteboard",
    aspect: str = "9:16",
) -> None:
    if style == "whiteboard_hand":
        prefix = (
            "Pure solid white #FFFFFF background, clean black-ink hand-drawn whiteboard explainer doodle illustration "
            "(VideoScribe style) with bold crisp black marker outlines, minimal selective green and red accent strokes, "
            "clear visual metaphors and simple stick/editorial characters, centered with generous white margin, "
            "strictly zero text, zero letters, zero words, zero numbers: "
        )
    else:
        mode = (seg.get("mode") or "whiteboard").lower()
        prefix = (
            "Vertical 9:16 dark documentary cinematic editorial illustration, dramatic lighting, moody obsidian and amber palette, zero text: "
            if mode == "dark"
            else "Vertical 9:16 crisp hand-drawn whiteboard explainer illustration on clean off-white paper, bold black ink marker and gold/red accents, zero text: "
        )
    size = "1536x1024" if aspect == "16:9" else "1024x1536"
    prompt = prefix + str(seg.get("visual_prompt") or seg.get("headline") or "")
    body = json.dumps({"model": "gpt-image-2", "prompt": prompt, "size": size, "quality": "medium"}).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/images/generations",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode())
    b64 = data["data"][0]["b64_json"]
    out_png.write_bytes(base64.b64decode(b64))


def _render_grok_image(
    seg: dict[str, Any],
    out_png: Path,
    api_key: str,
    style: str = "whiteboard_hand",
    aspect: str = "9:16",
    model: str = "grok-imagine-image",
) -> None:
    if style == "whiteboard_hand":
        prefix = (
            "Pure solid white #FFFFFF background, clean black-ink hand-drawn whiteboard explainer doodle illustration "
            "(VideoScribe style) with bold crisp black marker outlines, minimal selective green and red accent strokes, "
            "clear visual metaphors and simple editorial characters, centered with generous white margin, "
            "strictly zero text, zero letters, zero words, zero numbers: "
        )
    else:
        prefix = (
            "Editorial finance infographic illustration, minimalist high-contrast dark slate or clean whiteboard sketch "
            "with subtle emerald and crimson accents, zero text, zero letters, zero numbers: "
        )
    prompt = prefix + str(seg.get("visual_prompt") or seg.get("headline") or "")
    body = json.dumps(
        {
            "model": model,
            "prompt": prompt,
            "aspect_ratio": aspect,
            "response_format": "b64_json",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://api.x.ai/v1/images/generations",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "content-studio-skill/2.0",
        },
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode())
    b64 = data["data"][0]["b64_json"]
    out_png.write_bytes(base64.b64decode(b64))


def _render_openai_grid_2x2(
    batch_segs: list[dict[str, Any]],
    out_pngs: list[Path],
    api_key: str,
    style: str = "whiteboard_hand",
    aspect: str = "9:16",
    grid_out: Path | None = None,
) -> None:
    """Generate up to 4 scenes in a single 2x2 grid API call (4x cheaper) and slice cleanly into 4 PNGs."""
    from PIL import Image

    slots = ["TOP-LEFT", "TOP-RIGHT", "BOTTOM-LEFT", "BOTTOM-RIGHT"]
    panel_descs = []
    for idx, slot in enumerate(slots):
        if idx < len(batch_segs):
            desc = str(batch_segs[idx].get("visual_prompt") or batch_segs[idx].get("headline") or "")
        else:
            desc = "Simple minimalist blank white space"
        panel_descs.append(f"{slot} quadrant: {desc}")

    if style == "whiteboard_hand":
        header = (
            "A clean 2x2 storyboard grid of 4 completely separate illustrations arranged in 4 equal quadrants "
            "with generous pure solid white #FFFFFF gutters separating them, NO grid lines, NO borders, NO panel numbers, "
            "strictly ZERO text, ZERO letters, ZERO words, ZERO digits. "
            "Style across all 4 quadrants: crisp black-ink hand-drawn whiteboard explainer doodle (VideoScribe style) "
            "on pure #FFFFFF white background with minimal selective green and red accent strokes. "
        )
    else:
        header = (
            "A clean 2x2 storyboard grid of 4 completely separate editorial illustrations arranged in 4 equal quadrants "
            "with thin clean separation, NO borders, NO panel numbers, strictly ZERO text. "
        )

    prompt = header + " | ".join(panel_descs)
    size = "1536x1024" if aspect == "16:9" else "1024x1536"
    body = json.dumps({"model": "gpt-image-2", "prompt": prompt, "size": size, "quality": "medium"}).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/images/generations",
        data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode())
    raw_bytes = base64.b64decode(data["data"][0]["b64_json"])

    tmp_grid = grid_out or out_pngs[0].with_name(f"_grid_{out_pngs[0].stem}.png")
    tmp_grid.write_bytes(raw_bytes)

    with Image.open(tmp_grid) as im:
        w, h = im.size
        mx, my = w // 2, h // 2
        pad_x, pad_y = int(w * 0.025), int(h * 0.025)
        boxes = [
            (pad_x, pad_y, mx - pad_x, my - pad_y),
            (mx + pad_x, pad_y, w - pad_x, my - pad_y),
            (pad_x, my + pad_y, mx - pad_x, h - pad_y),
            (mx + pad_x, my + pad_y, w - pad_x, h - pad_y),
        ]
        for out_p, box in zip(out_pngs, boxes):
            im.crop(box).save(out_p)


def _write_srt(timings: list[tuple[float, float, str]], srt_path: Path) -> None:
    def _fmt(sec: float) -> str:
        ms = int(round(sec * 1000))
        h, rem = divmod(ms, 3600000)
        m, rem = divmod(rem, 60000)
        s, rem = divmod(rem, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"

    lines: list[str] = []
    idx = 1
    for start, end, text in timings:
        words = text.split()
        chunk_size = 7
        chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)] or [text]
        span = max(0.2, (end - start) / len(chunks))
        for ci, ch in enumerate(chunks):
            c_start = start + ci * span
            c_end = min(end, c_start + span)
            lines.append(f"{idx}\n{_fmt(c_start)} --> {_fmt(c_end)}\n{ch}\n")
            idx += 1
    srt_path.write_text("\n".join(lines), encoding="utf-8")


async def render_episode(
    ep: dict[str, Any],
    voice: str,
    rate: str,
    image_mode: str,
    assets_dir: Path | None,
    out_dir: Path,
    style: str = "dark_whiteboard",
    aspect: str = "9:16",
    grid_2x2: bool = False,
    grok_model: str = "grok-imagine-image",
) -> Path:
    ep_num = int(ep.get("episode_num") or 1)
    ep_dir = out_dir / f"ep{ep_num:02d}"
    ep_dir.mkdir(parents=True, exist_ok=True)
    width, height = (1920, 1080) if aspect == "16:9" else (1080, 1920)

    segments: list[dict[str, Any]] = ep.get("segments") or []
    if not segments:
        raise ValueError(f"Tập {ep_num} không có phân cảnh nào.")

    audio_files: list[Path] = []
    durations: list[float] = []
    timings: list[tuple[float, float, str]] = []
    cursor = 0.0

    for i, seg in enumerate(segments):
        mp3 = ep_dir / f"seg_{i:02d}.mp3"
        dur = await _tts_segment_edge(seg["text"], mp3, voice=voice, rate=rate)
        audio_files.append(mp3)
        durations.append(dur)
        timings.append((cursor, cursor + dur, seg["text"]))
        cursor += dur

    concat_audio = ep_dir / "audio_concat.txt"
    concat_audio.write_text("\n".join(f"file '{p.resolve()}'" for p in audio_files), encoding="utf-8")
    full_audio = ep_dir / "narration.mp3"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_audio), "-c", "copy", str(full_audio)], check=True, capture_output=True)

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    xai_key = os.getenv("XAI_API_KEY", "").strip()
    pregenerated: set[int] = set()
    if grid_2x2 and (image_mode == "openai" or (image_mode == "auto" and not xai_key and api_key)):
        if not api_key:
            raise RuntimeError("Cần OPENAI_API_KEY để dùng chế độ --grid-2x2.")
        for b_start in range(0, len(segments), 4):
            batch_idx = list(range(b_start, min(b_start + 4, len(segments))))
            batch_segs = [segments[k] for k in batch_idx]
            batch_pngs = [ep_dir / f"scene_{k:02d}.png" for k in batch_idx]
            _render_openai_grid_2x2(
                batch_segs,
                batch_pngs,
                api_key=api_key,
                style=style,
                aspect=aspect,
                grid_out=ep_dir / f"grid_{b_start // 4:02d}.png",
            )
            pregenerated.update(batch_idx)

    scene_clips: list[Path] = []
    for i, (seg, dur) in enumerate(zip(segments, durations)):
        img_png = ep_dir / f"scene_{i:02d}.png"
        custom_candidate = (assets_dir / f"scene_{i:02d}.png") if assets_dir else None

        if i in pregenerated:
            pass
        elif image_mode == "custom" or (image_mode == "auto" and custom_candidate and custom_candidate.exists()):
            if not custom_candidate or not custom_candidate.exists():
                raise FileNotFoundError(f"Thiếu ảnh custom: {custom_candidate}")
            if custom_candidate.resolve() != img_png.resolve():
                shutil.copyfile(custom_candidate, img_png)
        elif image_mode == "grok" or (image_mode == "auto" and xai_key):
            if not xai_key:
                raise RuntimeError("Cần XAI_API_KEY để dùng chế độ --image-mode grok.")
            _render_grok_image(seg, img_png, xai_key, style=style, aspect=aspect, model=grok_model)
        elif image_mode == "openai" or (image_mode == "auto" and api_key):
            _render_openai_image(seg, img_png, api_key, style=style, aspect=aspect)
        else:
            _render_svg_card(seg, img_png, ep.get("title_vi", ""), i)

        clip_mp4 = ep_dir / f"clip_{i:02d}.mp4"
        if style == "whiteboard_hand":
            from whiteboard_hand import render_whiteboard_hand_clip

            render_whiteboard_hand_clip(
                sketch_path=img_png,
                out_mp4=clip_mp4,
                duration=dur,
                headline=str(seg.get("headline") or ""),
                step_badge=str(seg.get("badge") or f"MỤC {i + 1}/{len(segments)}"),
                key_points=seg.get("svg_points") or [],
                width=width,
                height=height,
                fps=24,
                hand_cache=ep_dir / "_hand_sprite.png",
            )
        else:
            frames = max(30, int(round(dur * 30)))
            vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},zoompan=z='min(zoom+0.0007,1.08)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps=30"
            subprocess.run(
                ["ffmpeg", "-y", "-loop", "1", "-i", str(img_png), "-t", f"{dur:.3f}", "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", str(clip_mp4)],
                check=True,
                capture_output=True,
            )
        scene_clips.append(clip_mp4)

    concat_vid = ep_dir / "video_concat.txt"
    concat_vid.write_text("\n".join(f"file '{p.resolve()}'" for p in scene_clips), encoding="utf-8")
    raw_vid = ep_dir / "visuals.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_vid), "-c", "copy", str(raw_vid)], check=True, capture_output=True)

    srt_path = ep_dir / "subtitles.srt"
    _write_srt(timings, srt_path)
    final_mp4 = ep_dir / "final_remake_vi.mp4"
    sub_style = (
        "FontName=DejaVu Sans,FontSize=11,Bold=1,PrimaryColour=&H00FFFFFF,BackColour=&H99000000,BorderStyle=4,Outline=0,Shadow=0,MarginV=18,Alignment=2"
        if style == "whiteboard_hand" and height > width
        else "FontName=DejaVu Sans,FontSize=15,Bold=1,PrimaryColour=&H00FFFFFF,BackColour=&H99000000,BorderStyle=4,Outline=0,Shadow=0,MarginV=58,Alignment=2"
    )
    escaped_srt = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:")
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_vid), "-i", str(full_audio),
            "-vf", f"subtitles='{escaped_srt}':force_style='{sub_style}'",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(final_mp4),
        ],
        check=True,
        capture_output=True,
    )
    return final_mp4


async def _amain(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.script).read_text(encoding="utf-8"))
    if data.get("preview_only"):
        raise ValueError("Kịch bản chỉ để xem thử. Cần duyệt và tạo lại trước khi dựng video.")
    voice = args.voice or data.get("voice") or "vi-VN-NamMinhNeural"
    rate = args.rate or data.get("rate") or "+18%"
    style = args.style or data.get("style") or "dark_whiteboard"
    aspect = args.aspect or data.get("aspect") or "9:16"
    out_dir = Path(args.out_dir).expanduser().resolve()
    assets_dir = Path(args.assets_dir).expanduser().resolve() if args.assets_dir else None
    image_mode = args.image_mode

    if args.batch:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("Cần OPENAI_API_KEY để dùng chế độ --batch.")
        from batch_images import run_batch_and_wait

        run_batch_and_wait(data, out_dir=out_dir, api_key=api_key, style=style, aspect=aspect)
        image_mode = "custom"

    for ep in data.get("episodes") or []:
        ep_num = int(ep.get("episode_num") or 1)
        ep_assets = (out_dir / f"ep{ep_num:02d}") if args.batch else assets_dir
        mp4 = await render_episode(
            ep,
            voice=voice,
            rate=rate,
            image_mode=image_mode,
            assets_dir=ep_assets,
            out_dir=out_dir,
            style=style,
            aspect=aspect,
            grid_2x2=args.grid_2x2 and not args.batch,
            grok_model=args.grok_model,
        )
        dur = _probe_duration(mp4)
        print(f"OK ep{ep.get('episode_num', 1):02d} -> {mp4} ({dur:.1f}s)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Render Dark Documentary x Whiteboard or Whiteboard Hand-Draw MP4 videos.")
    parser.add_argument("--script", required=True, help="Path to script JSON")
    parser.add_argument("--style", choices=["dark_whiteboard", "whiteboard_hand"], default="", help="Visual style preset")
    parser.add_argument("--aspect", choices=["9:16", "16:9"], default="", help="Aspect ratio (9:16 vertical or 16:9 landscape)")
    parser.add_argument("--image-mode", choices=["auto", "svg", "openai", "grok", "custom"], default="auto")
    parser.add_argument("--grok-model", default="grok-imagine-image", help="Grok image model (grok-imagine-image or grok-imagine-image-2.0)")
    parser.add_argument("--batch", action="store_true", help="Use OpenAI Batch API (50%% cheaper, full 1536x1024/1024x1536 resolution per scene)")
    parser.add_argument("--grid-2x2", action="store_true", help="Generate 4 scenes per OpenAI API call in a 2x2 grid and auto-slice (4x cheaper)")
    parser.add_argument("--assets-dir", default="", help="Directory containing custom scene_00.png..scene_NN.png")
    parser.add_argument("--voice", default="", help="Edge TTS voice override")
    parser.add_argument("--rate", default="", help="Edge TTS rate override (e.g. +18%%)")
    parser.add_argument("--out-dir", default="./output", help="Output folder (kept outside git)")
    return asyncio.run(_amain(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
