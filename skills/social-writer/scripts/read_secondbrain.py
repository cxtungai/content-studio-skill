#!/usr/bin/env python3
"""Read verified (or draft) Markdown knowledge from a local SecondBrain repo.

Supports SecondBrain v2 standard:
- Fast discovery via knowledge/INDEX.md when present
- Extracts research.mode (evergreen/trending) & checks research.valid_until expiry
- Pre-parses core_summary (## 1) and atomic_blocks (### K01..Kn) for downstream skills
"""

from __future__ import annotations

import argparse
import datetime as dt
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
    in_research = False
    for line in raw_fm.splitlines():
        if re.match(r"^[a-zA-Z0-9_-]+:", line):
            in_research = line.startswith("research:")
            k, _, v = line.partition(":")
            v = v.strip().split(" #", 1)[0].strip().strip('"').strip("'")
            if k != "research":
                meta[k.strip()] = v
        elif in_research and re.match(r"^\s+[a-zA-Z0-9_-]+:", line):
            k, _, v = line.strip().partition(":")
            v = v.strip().split(" #", 1)[0].strip().strip('"').strip("'")
            meta[f"research.{k.strip()}"] = v
    return meta, body


def _extract_atomic_structure(body: str) -> tuple[str, list[dict[str, str]]]:
    m_sum = re.search(r"## 1\.\s*Tóm tắt cốt lõi\s+(.+?)(?=\n## 2\.|\Z)", body, re.S)
    core_summary = m_sum.group(1).strip() if m_sum else ""

    k_matches = re.findall(
        r"### (K\d+)\s*[·:\-]\s*(.+?)\n+(.+?)(?=\n### K\d+|\n### Lộ trình|\n## 3\.|\Z)",
        body,
        re.S,
    )
    blocks = [
        {"id": kid.strip(), "claim": title.strip(), "content": content.strip()}
        for kid, title, content in k_matches
    ]
    return core_summary, blocks


def _check_expiry(mode: str, valid_until: str) -> bool:
    if mode != "trending" or not valid_until or valid_until in ("null", "None", "all-time", "—"):
        return False
    try:
        exp = dt.date.fromisoformat(valid_until[:10])
        return dt.date.today() > exp
    except ValueError:
        return False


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


def _build_note_record(md: Path, rel: str, meta: dict[str, Any], body: str) -> dict[str, Any]:
    mode = str(meta.get("research.mode") or "evergreen").lower()
    valid_until = str(meta.get("research.valid_until") or "")
    if valid_until in ("null", "None"):
        valid_until = ""
    core_summary, atomic_blocks = _extract_atomic_structure(body)
    return {
        "slug": md.stem,
        "path": str(md),
        "relative_path": rel,
        "title": meta.get("title") or md.stem,
        "type": meta.get("type") or "concept",
        "status": str(meta.get("status") or "draft").lower(),
        "research_mode": mode,
        "time_window": meta.get("research.time_window") or ("all-time" if mode == "evergreen" else ""),
        "valid_until": valid_until or None,
        "is_expired": _check_expiry(mode, valid_until),
        "summary": meta.get("summary") or "",
        "core_summary": core_summary,
        "atomic_blocks": atomic_blocks,
        "body": body,
    }


def collect_notes(sb_dir: Path, query: str, include_draft: bool, limit: int) -> list[dict[str, Any]]:
    kb_dir = sb_dir / "knowledge"
    if not kb_dir.exists():
        raise FileNotFoundError(f"Không tìm thấy thư mục knowledge/ trong {sb_dir}")

    candidates: list[tuple[int, dict[str, Any]]] = []
    for md in kb_dir.rglob("*.md"):
        rel = md.relative_to(kb_dir).as_posix()
        if (
            rel in ("INDEX.md", "LOG.md", "README.md")
            or rel.startswith("_templates/")
            or "/.obsidian/" in rel
            or rel.startswith(".obsidian/")
        ):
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
        candidates.append((score, _build_note_record(md, rel, meta, body)))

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

    sb_path = Path(args.secondbrain).expanduser().resolve()
    index_exists = (sb_path / "knowledge" / "INDEX.md").exists()

    if args.file:
        p = Path(args.file).expanduser().resolve()
        text = p.read_text(encoding="utf-8")
        meta, body = _parse_frontmatter(text)
        notes = [_build_note_record(p, p.name, meta, body)]
    else:
        notes = collect_notes(sb_path, args.query, args.include_draft, args.limit)

    payload = {
        "query": args.query,
        "index_detected": index_exists,
        "count": len(notes),
        "notes": notes,
    }
    rendered = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
        print(f"OK loaded {len(notes)} note(s) (index={index_exists}) -> {args.out}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
