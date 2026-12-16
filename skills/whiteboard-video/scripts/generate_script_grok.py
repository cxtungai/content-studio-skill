#!/usr/bin/env python3
"""Generate whiteboard video script JSON from SecondBrain knowledge using Grok API."""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate video script JSON from SecondBrain knowledge via Grok API.")
    parser.add_argument("--knowledge", required=True, help="Path to /tmp/cs_knowledge.json from read_secondbrain.py")
    parser.add_argument("--out", required=True, help="Output script JSON path")
    parser.add_argument("--format", choices=["short", "long"], default="short", help="short (9:16, ~60s/ep) or long (16:9, full topic)")
    parser.add_argument("--scenes", type=int, default=0, help="Target scene count (default: 7 for short, 24 for long)")
    parser.add_argument("--model", default="grok-4.20-0309-non-reasoning", help="Grok chat model")
    parser.add_argument("--web-url", default="https://cxtungai.github.io/SecondBrain/", help="SecondBrain website CTA URL")
    args = parser.parse_args()

    api_key = os.getenv("XAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Thiếu biến môi trường XAI_API_KEY.")

    raw_kb = json.loads(Path(args.knowledge).expanduser().resolve().read_text(encoding="utf-8"))
    kb_data = raw_kb["notes"][0] if isinstance(raw_kb.get("notes"), list) and raw_kb["notes"] else raw_kb
    if kb_data.get("is_expired"):
        print(f"WARNING: Tri thức trending đã quá hạn valid_until ({kb_data.get('valid_until')}). Hãy cân nhắc cập nhật trước khi dựng.")

    blocks_text = "\n\n".join(
        f"### {b.get('id', '')}: {b.get('claim', '')}\n{b.get('content', '')}"
        for b in (kb_data.get("atomic_blocks") or [])
    )
    body_content = blocks_text or kb_data.get("body_markdown") or kb_data.get("body") or ""

    aspect = "16:9" if args.format == "long" else "9:16"
    target_scenes = args.scenes or (24 if args.format == "long" else 7)
    rate = "+14%" if args.format == "long" else "+16%"

    prompt = f"""Bạn là biên kịch video Whiteboard giáo dục tài chính/tri thức, bám sát 100% nguồn tri thức bên dưới (tuyệt đối không bịa thêm số liệu ngoài nguồn).

YÊU CẦU:
- Định dạng: {"Video ngang YouTube 16:9 toàn chủ đề" if args.format == "long" else "Video dọc 9:16 ngắn ~60 giây"}
- Số phân cảnh: đúng {target_scenes} phân cảnh.
- QUY TẮC MẬT ĐỘ ẢNH (BẮT BUỘC): Mỗi phân cảnh dài 8–12 giây (~22–30 từ tiếng Việt), trình bày ĐÚNG 1 ý duy nhất = 1 sơ đồ/hình vẽ minh họa khớp 1-1 với câu đọc.
- PHỄU VIDEO → WEB: Video tóm gọn khung cốt lõi & góc nhìn sắc bén; cảnh cuối có CTA dẫn người xem đọc bản chi tiết đầy đủ tại {args.web_url} và ghi rõ lưu ý nội dung chia sẻ tri thức, không phải khuyến nghị đầu tư (nếu là chủ đề tài chính).

Trả về DUY NHẤT JSON hợp lệ theo cấu trúc:
{{
  "source_slug": "{kb_data.get('slug', '')}",
  "style": "whiteboard_hand",
  "aspect": "{aspect}",
  "voice": "vi-VN-NamMinhNeural",
  "rate": "{rate}",
  "episodes": [
    {{
      "episode_num": 1,
      "title_vi": "Tiêu đề hấp dẫn, trung thực",
      "caption": "Caption đầy đủ kèm link {args.web_url} và hashtag",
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
Tiêu đề: {kb_data.get('title')}
Tóm tắt: {kb_data.get('core_summary') or kb_data.get('summary')}
Nội dung:
{body_content[:12000]}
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
    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(script_data, ensure_ascii=False, indent=2), encoding="utf-8")
    n_segs = sum(len(ep.get("segments") or []) for ep in script_data.get("episodes") or [])
    print(f"OK generated {n_segs} scenes via {args.model} -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
