#!/usr/bin/env python3
"""Read one exact SecondBrain note or list eligible notes."""
import argparse
import json
import os
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from knowledge import matches, read_note


def collect_notes(sb_dir: Path, query: str, include_draft: bool, limit: int, file=None):
    root = sb_dir / "knowledge"
    if not root.is_dir():
        raise FileNotFoundError(f"Không tìm thấy {root}")
    paths = [Path(file).expanduser()] if file else sorted(root.rglob("*.md"))
    notes = []
    for path in paths:
        if not include_draft and "_inbox" in path.parts:
            continue
        note = read_note(root, path)
        if not note or (note["status"] != "verified" and not include_draft):
            continue
        if not query or matches(note, query):
            notes.append(note)
    if query and len(notes) > 1:
        raise ValueError("Trùng tiêu đề, hãy chọn tệp cụ thể bằng --file.")
    return notes[:limit]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--secondbrain", default=os.getenv("SECONDBRAIN_DIR") or "../SecondBrain")
    parser.add_argument("--query", default="", help="Slug hoặc tiêu đề chính xác")
    parser.add_argument("--file", help="Markdown trong kho SecondBrain")
    parser.add_argument("--include-draft", action="store_true")
    parser.add_argument("--limit", type=int, default=4)
    parser.add_argument("--out")
    args = parser.parse_args()
    root = Path(args.secondbrain).expanduser().resolve()
    if args.limit < 1:
        parser.error("--limit phải dương.")
    try:
        notes = collect_notes(root, args.query, args.include_draft, args.limit, args.file)
    except (ValueError, OSError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    payload = {"query": args.query, "index_detected": (root / "knowledge/INDEX.md").exists(),
               "count": len(notes), "notes": notes}
    rendered = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    if not notes:
        parser.error("Không có ghi chú phù hợp. Kiểm tra slug và trạng thái duyệt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
