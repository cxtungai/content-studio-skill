#!/usr/bin/env python3
"""Generate platform-tailored social posts (Facebook, X, Threads, LinkedIn, Short Video) from SecondBrain via Grok API."""

from __future__ import annotations

import argparse
import json
import os
import unicodedata
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from knowledge import add_source_args, load_source, require_text, signed_caption


def check_x_length(text, article_url):
    # Count the canonical t.co link as 23; conservatively count other links
    # and multi-codepoint emoji without collapsing their components.
    text = unicodedata.normalize("NFC", text)
    if article_url:
        text = text.replace(article_url, "x" * 23)
    weight = sum(1 if (ord(c) <= 0x10FF or 0x2000 <= ord(c) <= 0x200D
                       or 0x2010 <= ord(c) <= 0x201F or 0x2032 <= ord(c) <= 0x2037)
                 else 2 for c in text)
    if weight > 280:
        raise ValueError("Bài X vượt 280 ký tự sau khi thêm link, lưu ý và chữ ký. Hãy rút gọn nội dung.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate multi-platform social posts from SecondBrain knowledge via Grok.")
    parser.add_argument("--knowledge", required=True, help="Path to /tmp/cs_knowledge.json from read_secondbrain.py")
    parser.add_argument("--out-dir", required=True, help="Output directory for social_posts.json and social_posts.md")
    parser.add_argument("--web-url", default="https://cxtungai.github.io/SecondBrain/", help="SecondBrain website CTA URL")
    parser.add_argument("--model", default="grok-4.20-0309-non-reasoning", help="Grok chat model")
    parser.add_argument("--format", choices=["short", "long"], default="long")
    add_source_args(parser)
    args = parser.parse_args()
    provenance, body_content = load_source(args)
    slug, article_url = provenance["source_slug"], provenance["web_url"]
    fields = {
        "x": "Bài X: tối đa 135 ký tự gồm hashtag, chưa tính link, lưu ý và chữ ký; tổng không quá 280",
        "threads": "Threads tự nhiên, đối thoại trực tiếp 90-140 từ",
        "short_video_title": "Tiêu đề video ngắn <= 70 ký tự",
        "short_video_caption": "Caption video ngắn kèm hashtag",
    } if args.format == "short" else {
        "facebook": "Facebook 220-320 từ, mở đầu thu hút, chia đoạn, 3-5 hashtag",
        "linkedin": "LinkedIn 180-260 từ, nhấn mạnh khung tư duy và bằng chứng",
        "cover_image_prompt": "English whiteboard doodle prompt, white background, black ink, no text",
    }

    api_key = os.getenv("XAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Thiếu biến môi trường XAI_API_KEY.")

    prompt = f"""Bạn là chuyên gia nội dung mạng xã hội tiếng Việt. Hãy tạo bản nháp từ nội dung sau.

QUY TẮC BẮT BUỘC:
1. 100% số liệu, tác giả, dẫn chứng phải lấy từ nguồn tri thức bên dưới — tuyệt đối không bịa thêm.
2. {f'Dẫn tới bài đầy đủ tại {article_url}.' if article_url else 'Nháp nội bộ, không chèn link.'}
3. Nếu là chủ đề tài chính/đầu tư, luôn có 1 câu lưu ý ngắn: "Nội dung chỉ phục vụ mục đích chia sẻ tri thức, không phải khuyến nghị đầu tư."
4. Văn phong tiếng Việt tự nhiên, gãy gọn, không sáo rỗng, không lạm dụng emoji.
5. Luôn giữ chữ ký thương hiệu `TungDiLac` (dạng `— TungDiLac` hoặc `#TungDiLac`) ở cuối mọi bài viết và caption video.

Trả về DUY NHẤT JSON hợp lệ theo schema:
{json.dumps(fields, ensure_ascii=False)}

TRI THỨC SECONDBRAIN:
{body_content}
"""

    body = json.dumps(
        {
            "model": args.model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.45,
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

    posts = json.loads(raw["choices"][0]["message"]["content"])
    require_text(posts, *fields)
    posts = {**provenance, **{key: posts[key] for key in fields}}
    for key in fields.keys() - {"short_video_title", "cover_image_prompt"}:
        posts[key] = signed_caption(posts[key], provenance)
    if "x" in posts:
        check_x_length(posts["x"], article_url)
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "social_posts.json"
    json_path.write_text(json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8")

    label = "CHỈ XEM THỬ" if provenance["preview_only"] else "Chờ duyệt"
    md = f"# {label} — {slug} {args.block or ''}\n\n{article_url}\n"
    names = {"x": "X", "threads": "Threads", "facebook": "Facebook", "linkedin": "LinkedIn",
             "short_video_title": "Tiêu đề video", "short_video_caption": "Caption video"}
    for key in fields:
        if key in names:
            md += f"\n## {names[key]}\n\n{posts[key]}\n"
    md_path = out_dir / "social_posts.md"
    md_path.write_text(md, encoding="utf-8")
    print(f"OK generated social posts -> {json_path} & {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
