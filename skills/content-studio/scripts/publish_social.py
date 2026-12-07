#!/usr/bin/env python3
"""Approval-gated multi-platform video publisher via Upload-Post."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish approved video to TikTok, YouTube Shorts, Instagram & Facebook Reels.")
    parser.add_argument("--video", required=True, help="Path to approved MP4 file")
    parser.add_argument("--title", required=True, help="Video title")
    parser.add_argument("--caption", required=True, help="Caption and hashtags")
    parser.add_argument("--platforms", default="tiktok,youtube,instagram,facebook", help="Comma-separated platforms")
    parser.add_argument("--user", default=os.getenv("UPLOAD_POST_USER", "default"), help="Upload-Post profile username")
    parser.add_argument("--confirm", action="store_true", help="Required flag confirming explicit human approval")
    args = parser.parse_args()

    if not args.confirm:
        print("STOP: Chưa có cờ --confirm. Không tự đăng khi người dùng chưa duyệt.", file=sys.stderr)
        return 2

    api_key = os.getenv("UPLOAD_POST_API_KEY", "").strip()
    if not api_key:
        print("ERROR: Thiếu biến môi trường UPLOAD_POST_API_KEY.", file=sys.stderr)
        return 1

    video_path = Path(args.video).expanduser().resolve()
    if not video_path.exists():
        print(f"ERROR: Không tìm thấy file video: {video_path}", file=sys.stderr)
        return 1

    import requests

    platforms = [p.strip() for p in args.platforms.split(",") if p.strip()]
    with video_path.open("rb") as f:
        resp = requests.post(
            "https://api.upload-post.com/api/upload",
            headers={"Authorization": f"Apikey {api_key}"},
            data=[("user", args.user), ("title", args.title), ("description", args.caption)] + [("platform[]", p) for p in platforms],
            files={"video": (video_path.name, f, "video/mp4")},
            timeout=180,
        )
    print(f"HTTP {resp.status_code}: {resp.text}")
    return 0 if resp.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
