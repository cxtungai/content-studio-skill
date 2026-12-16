#!/usr/bin/env python3
"""Generate whiteboard video script JSON from SecondBrain knowledge using Grok API."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from knowledge import add_source_args, load_source, require_text, signed_caption


def validate_script(data, aspect, count):
    require_text(data, "style", "aspect", "voice", "rate")
    if data["style"] != "whiteboard_hand" or data["aspect"] != aspect:
        raise ValueError("Sai kiểu video hoặc tỷ lệ khung hình.")
    if not isinstance(data.get("episodes"), list) or len(data["episodes"]) != 1:
        raise ValueError("Cần đúng một tập.")
    ep = data["episodes"][0]
    require_text(ep, "title_vi", "caption_vi")
    if ep.get("episode_num") != 1 or not isinstance(ep.get("segments"), list) or len(ep["segments"]) != count:
        raise ValueError("Sai tập hoặc số phân cảnh.")
    for scene in ep["segments"]:
        require_text(scene, "badge", "headline", "text", "visual_prompt")
        points = scene.get("svg_points")
        if not isinstance(points, list) or not points or not all(isinstance(p, str) and p.strip() for p in points):
            raise ValueError("Thiếu ý chính trong phân cảnh.")

def main() -> int:
    parser = argparse.ArgumentParser(description="Generate video script JSON from SecondBrain knowledge via Grok API.")
    parser.add_argument("--knowledge", required=True, help="Path to /tmp/cs_knowledge.json from read_secondbrain.py")
    parser.add_argument("--out", required=True, help="Output script JSON path")
    parser.add_argument("--format", choices=["short", "long"], default="short", help="short (9:16, ~60s/ep) or long (16:9, full topic)")
    parser.add_argument("--scenes", type=int, default=0, help="Target scene count (default: 7 for short, 24 for long)")
    parser.add_argument("--model", default="grok-4.20-0309-non-reasoning", help="Grok chat model")
    parser.add_argument("--web-url", default="https://cxtungai.github.io/SecondBrain/", help="SecondBrain website CTA URL")
    add_source_args(parser)
    args = parser.parse_args()
    provenance, body_content = load_source(args)
    url = provenance["web_url"]

    api_key = os.getenv("XAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Thiếu biến môi trường XAI_API_KEY.")

    aspect = "16:9" if args.format == "long" else "9:16"
    target_scenes = args.scenes or (24 if args.format == "long" else 7)
    rate = "+14%" if args.format == "long" else "+16%"

    prompt = f"""Bạn là biên kịch video Whiteboard giáo dục tài chính/tri thức, bám sát 100% nguồn tri thức bên dưới (tuyệt đối không bịa thêm số liệu ngoài nguồn).

YÊU CẦU:
- Định dạng: {"Video ngang YouTube 16:9 toàn chủ đề" if args.format == "long" else "Video dọc 9:16 ngắn ~60 giây"}
- Số phân cảnh: đúng {target_scenes} phân cảnh.
- QUY TẮC MẬT ĐỘ ẢNH (BẮT BUỘC): Mỗi phân cảnh dài 8–12 giây (~22–30 từ tiếng Việt), trình bày ĐÚNG 1 ý duy nhất = 1 sơ đồ/hình vẽ minh họa khớp 1-1 với câu đọc.
- {f'Cảnh cuối dẫn đến {url}.' if url else 'Nháp nội bộ, không chèn link.'} Chủ đề tài chính phải ghi rõ không phải khuyến nghị đầu tư.

Trả về DUY NHẤT JSON hợp lệ theo cấu trúc:
{{
  "source_slug": "{provenance['source_slug']}",
  "style": "whiteboard_hand",
  "aspect": "{aspect}",
  "voice": "vi-VN-NamMinhNeural",
  "rate": "{rate}",
  "episodes": [
    {{
      "episode_num": 1,
      "title_vi": "Tiêu đề hấp dẫn, trung thực",
      "caption_vi": "Caption kèm {url} và #TungDiLac",
      "segments": [
        {{
          "badge": "NHÃN NGẮN VIẾT HOA",
          "headline": "Tiêu đề ngắn tiếng Việt <= 9 từ",
          "text": "Lời đọc tiếng Việt tự nhiên 22-30 từ",
          "svg_points": ["Ý chốt 1 <= 9 từ", "Ý chốt 2 <= 9 từ"],
          "visual_prompt": "Detailed English whiteboard hand-drawn doodle visual metaphor (strictly zero text, zero letters, zero numbers) matching this exact sentence"
        }}
      ]
    }}
  ]
}}

TRI THỨC SECONDBRAIN:
{body_content}
"""

    body = json.dumps(
        {
            "model": args.model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.4,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.x.ai/v1/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "content-studio-skill/3.0",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        raw = json.loads(resp.read().decode())

    script_data = json.loads(raw["choices"][0]["message"]["content"])
    validate_script(script_data, aspect, target_scenes)
    if script_data.get("source_slug") != provenance["source_slug"]:
        raise ValueError("Kịch bản không khớp ghi chú đã chọn.")
    episode = script_data["episodes"][0]
    episode["caption_vi"] = signed_caption(episode["caption_vi"], provenance)
    script_data.update(provenance)
    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(script_data, ensure_ascii=False, indent=2), encoding="utf-8")
    n_segs = sum(len(ep.get("segments") or []) for ep in script_data.get("episodes") or [])
    print(f"OK generated {n_segs} scenes via {args.model} -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
