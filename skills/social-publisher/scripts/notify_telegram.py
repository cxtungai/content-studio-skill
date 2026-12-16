#!/usr/bin/env python3
"""Send draft social posts and/or draft video to Telegram for mobile review before publishing."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Send draft posts or video to Telegram for human approval.")
    parser.add_argument("--chat-id", default=os.getenv("TELEGRAM_CHAT_ID", ""), help="Telegram chat ID")
    parser.add_argument("--text-file", default="", help="Markdown/text file containing draft social posts")
    parser.add_argument("--video", default="", help="Optional MP4 video path to send for preview")
    parser.add_argument("--caption", default="Bản nháp chờ duyệt trước khi đăng social", help="Video caption")
    args = parser.parse_args()

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token or not args.chat_id:
        print("ERROR: Cần TELEGRAM_BOT_TOKEN và TELEGRAM_CHAT_ID (hoặc --chat-id).", file=sys.stderr)
        return 1

    import requests

    base = f"https://api.telegram.org/bot{token}"
    if args.text_file:
        text = Path(args.text_file).expanduser().resolve().read_text(encoding="utf-8")
        # Telegram message limit is 4096 chars; split cleanly if longer
        for i in range(0, len(text), 3900):
            chunk = text[i : i + 3900]
            r = requests.post(f"{base}/sendMessage", data={"chat_id": args.chat_id, "text": chunk}, timeout=30)
            if not r.ok:
                print(f"ERROR sendMessage HTTP {r.status_code}: {r.text}", file=sys.stderr)
                return 1
        print("OK sent draft posts to Telegram")

    if args.video:
        vp = Path(args.video).expanduser().resolve()
        if not vp.exists():
            print(f"ERROR: Không tìm thấy file video: {vp}", file=sys.stderr)
            return 1
        with vp.open("rb") as f:
            r = requests.post(
                f"{base}/sendVideo",
                data={"chat_id": args.chat_id, "caption": args.caption[:1000]},
                files={"video": (vp.name, f, "video/mp4")},
                timeout=180,
            )
        if not r.ok:
            print(f"ERROR sendVideo HTTP {r.status_code}: {r.text}", file=sys.stderr)
            return 1
        print("OK sent draft video to Telegram")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
