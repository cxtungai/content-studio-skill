#!/usr/bin/env python3
"""Read verified (or draft) Markdown knowledge from a local SecondBrain repo."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    raw_fm, body = parts[1], parts[2].strip()
    meta: dict[str, Any] = {}
    for line in raw_fm.splitlines():
        if ":" in line and not line.startswith((" ", "\t", "-")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, body


def _score_note(path: Path, meta: dict[str, Any], body: str, query: str) -> int:
    q = query.lower().strip()
    if not q:
        return 1
    slug = path.stem.lower()
    title = str(meta.get("title", "")).lower()
    summary = str(meta.get("summary", "")).lower()
    if q == slug or q == title:
        return 100
    score = 0
    for tok in re.findall(r"\w+", q):
        if tok in slug:
            score += 12
        if tok in title:
            score += 10
        if tok in summary:
            score += 6
        if tok in body.lower():
            score += 2
    return score


def collect_notes(sb_dir: Path, query: str, include_draft: bool, limit: int) -> list[dict[str, Any]]:
    kb_dir = sb_dir / "knowledge"
    if not kb_dir.exists():
        raise FileNotFoundError(f"Không tìm thấy thư mục knowledge/ trong {sb_dir}")

    candidates: list[tuple[int, dict[str, Any]]] = []
    for md in kb_dir.rglob("*.md"):
        rel = md.relative_to(kb_dir).as_posix()
        if rel.startswith("_templates/") or "/.obsidian/" in rel or rel.startswith(".obsidian/"):
            continue
        is_inbox = rel.startswith("_inbox/")
        if is_inbox and not include_draft:
            continue
        text = md.read_text(encoding="utf-8", errors="ignore")
        meta, body = _parse_frontmatter(text)
        status = str(meta.get("status", "draft")).lower()
        if status == "outdated":
            continue
        if status != "verified" and not include_draft:
            continue
        score = _score_note(md, meta, body, query)
        if score <= 0:
            continue
        candidates.append(
            (
                score,
                {
                    "slug": md.stem,
                    "path": str(md),
                    "relative_path": rel,
                    "title": meta.get("title") or md.stem,
                    "type": meta.get("type") or "concept",
                    "status": status,
                    "summary": meta.get("summary") or "",
                    "body": body,
                },
            )
        )

    candidates.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in candidates[:limit]]


def main() -> int:
    parser = argparse.ArgumentParser(description="Read knowledge notes from SecondBrain for Content Studio.")
    parser.add_argument("--secondbrain", default="../SecondBrain", help="Path to local SecondBrain repository")
    parser.add_argument("--query", default="", help="Slug or topic keyword")
    parser.add_argument("--file", default="", help="Optional direct path to a single Markdown file")
    parser.add_argument("--include-draft", action="store_true", help="Also allow draft/_inbox notes")
    parser.add_argument("--limit", type=int, default=4, help="Max matching notes")
    parser.add_argument("--out", default="", help="Write JSON output to file")
    args = parser.parse_args()

    if args.file:
        p = Path(args.file).expanduser().resolve()
        text = p.read_text(encoding="utf-8")
        meta, body = _parse_frontmatter(text)
        notes = [
            {
                "slug": p.stem,
                "path": str(p),
                "relative_path": p.name,
                "title": meta.get("title") or p.stem,
                "type": meta.get("type") or "concept",
                "status": meta.get("status") or "external",
                "summary": meta.get("summary") or "",
                "body": body,
            }
        ]
    else:
        notes = collect_notes(Path(args.secondbrain).expanduser().resolve(), args.query, args.include_draft, args.limit)

    payload = {"query": args.query, "count": len(notes), "notes": notes}
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
        print(f"OK loaded {len(notes)} note(s) -> {args.out}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
