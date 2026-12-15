#!/usr/bin/env python3
"""Generate platform-tailored social posts (Facebook, X, Threads, LinkedIn, Short Video) from SecondBrain via Grok API."""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate multi-platform social posts from SecondBrain knowledge via Grok.")
    parser.add_argument("--knowledge", required=True, help="Path to /tmp/cs_knowledge.json from read_secondbrain.py")
    parser.add_argument("--out-dir", required=True, help="Output directory for social_posts.json and social_posts.md")
    parser.add_argument("--web-url", default="https://cxtungai.github.io/SecondBrain/", help="SecondBrain website CTA URL")
    parser.add_argument("--model", default="grok-4.20-0309-non-reasoning", help="Grok chat model")
    args = parser.parse_args()

    api_key = os.getenv("XAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Thiếu biến môi trường XAI_API_KEY.")

    raw_kb = json.loads(Path(args.knowledge).expanduser().resolve().read_text(encoding="utf-8"))
    kb = raw_kb["notes"][0] if isinstance(raw_kb.get("notes"), list) and raw_kb["notes"] else raw_kb
    if kb.get("is_expired"):
        print(f"WARNING: Tri thức trending đã quá hạn valid_until ({kb.get('valid_until')}).")

    slug = kb.get("slug", "")
    article_url = f"{args.web_url.rstrip('/')}/kien-thuc/{slug}/" if slug else args.web_url
    blocks_text = "\n\n".join(
        f"### {b.get('id', '')}: {b.get('claim', '')}\n{b.get('content', '')}"
        for b in (kb.get("atomic_blocks") or [])
    )
    body_content = blocks_text or kb.get("body_markdown") or kb.get("body") or ""

    prompt = f"""Bạn là chuyên gia nội dung mạng xã hội tiếng Việt. Hãy chuyển hóa tri thức đã duyệt sau thành bộ bài đăng tối ưu riêng cho từng nền tảng.

QUY TẮC BẮT BUỘC:
1. 100% số liệu, tác giả, dẫn chứng phải lấy từ nguồn tri thức bên dưới — tuyệt đối không bịa thêm.
2. Áp dụng phễu Social → Web: bài đăng chia sẻ góc nhìn cốt lõi & giá trị ngay lập tức, sau đó điều hướng người đọc sang bài đầy đủ tại {article_url} để xem ví dụ chuyên sâu và tài liệu gốc.
3. Nếu là chủ đề tài chính/đầu tư, luôn có 1 câu lưu ý ngắn: "Nội dung chỉ phục vụ mục đích chia sẻ tri thức, không phải khuyến nghị đầu tư."
4. Văn phong tiếng Việt tự nhiên, gãy gọn, không sáo rỗng, không lạm dụng emoji.
5. Luôn giữ chữ ký thương hiệu `TungDiLac` (dạng `— TungDiLac` hoặc `#TungDiLac`) ở cuối mọi bài viết và caption video.

Trả về DUY NHẤT JSON hợp lệ theo schema:
{{
  "source_slug": "{slug}",
  "web_url": "{article_url}",
  "facebook": "Bài đăng Facebook 220-320 từ, mở đầu hook mạnh từ số liệu thật, chia đoạn thoáng, cuối bài có link {article_url} và 3-5 hashtag",
  "x": "Bài/Thread X (Twitter) ngắn gọn sắc nét, mỗi ý tách dòng rõ, kết thúc bằng link {article_url} và 2-3 hashtag",
  "threads": "Bài đăng Threads 90-140 từ tự nhiên, đối thoại trực tiếp, cuối bài dẫn link {article_url}",
  "linkedin": "Bài đăng LinkedIn chuyên môn 180-260 từ, nhấn mạnh khung tư duy & bằng chứng nghiên cứu gốc, cuối bài dẫn link {article_url}",
  "short_video_title": "Tiêu đề ngắn <= 70 ký tự cho TikTok/Shorts/Reels",
  "short_video_caption": "Caption video ngắn kèm link {article_url} và hashtag",
  "cover_image_prompt": "Detailed English whiteboard hand-drawn doodle diagram prompt (pure #FFFFFF white background, black ink, minimal green/red accents, zero text/letters/numbers) summarizing the core concept for a photo post"
}}

TRI THỨC SECONDBRAIN:
Tiêu đề: {kb.get('title')}
Tóm tắt: {kb.get('core_summary') or kb.get('summary')}
Nội dung:
{body_content[:12000]}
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
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "social_posts.json"
    json_path.write_text(json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8")

    md = f"""# Bộ bài đăng Social — {kb.get('title', slug)}

- **Nguồn SecondBrain:** `{slug}`
- **Link điều hướng:** {posts.get('web_url', article_url)}

---

## 1. Facebook
{posts.get('facebook', '')}

---

## 2. X (Twitter)
{posts.get('x', '')}

---

## 3. Threads
{posts.get('threads', '')}

---

## 4. LinkedIn
{posts.get('linkedin', '')}

---

## 5. Caption Video ngắn (TikTok / Shorts / Reels)
**Tiêu đề:** {posts.get('short_video_title', '')}

{posts.get('short_video_caption', '')}
"""
    md_path = out_dir / "social_posts.md"
    md_path.write_text(md, encoding="utf-8")
    print(f"OK generated social posts -> {json_path} & {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
