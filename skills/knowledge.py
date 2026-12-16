"""SecondBrain note selection and shared checks before requesting a draft."""
import datetime as dt
import json
import re
from pathlib import Path

import yaml


def expired(mode, until):
    if mode == "evergreen":
        return False
    if mode != "trending":
        raise ValueError("Chế độ nghiên cứu không hợp lệ.")
    try:
        return dt.date.today() > dt.date.fromisoformat(str(until))
    except ValueError:
        raise ValueError("Bài trending thiếu hạn dùng hợp lệ (YYYY-MM-DD).") from None


def read_note(root: Path, path: Path, *, query="", include_draft=False):
    path = path.resolve()
    rel = path.relative_to(root.resolve())
    inbox = rel.parts[0] == "_inbox"
    if (path.suffix != ".md" or path.name.lower() in {"index.md", "log.md", "readme.md"}
            or any(p.startswith((".", "_")) for p in rel.parts[int(inbox):])):
        return None
    parts = re.split(r"^---[ \t]*$", path.read_text(encoding="utf-8-sig"), 2, flags=re.M)
    if len(parts) != 3 or parts[0].strip():
        return None
    meta = yaml.safe_load(parts[1])
    if not isinstance(meta, dict) or not meta.get("title"):
        return None
    status = meta.get("status", "draft")
    if status not in ("verified", "draft") or (not include_draft and (inbox or status != "verified")):
        return None
    if query and not matches({"slug": path.stem, "title": meta["title"]}, query):
        return None
    research = meta.get("research") or {}
    mode = research.get("mode", "evergreen")
    until = str(research.get("valid_until") or "") or None
    body = parts[2].strip()
    summary = re.search(r"^## 1\..*?\n(.*?)(?=^## |\Z)", body, re.M | re.S)
    blocks = [
        {"id": kid, "claim": title.strip(), "content": content.strip()}
        for kid, title, content in re.findall(
            r"^### (K\d+)[ \t]*[·:\-][ \t]*([^\n]+)\n(.*?)(?=^#{1,3} |\Z)", body, re.M | re.S
        )
    ]
    return {
        "slug": path.stem, "path": str(path), "relative_path": rel.as_posix(),
        "status": "draft" if inbox else status, "type": meta.get("type", "concept"),
        "title": meta["title"], "summary": meta.get("summary", ""), "tags": meta.get("tags") or [],
        "research_mode": mode, "valid_until": until,
        "time_window": research.get("time_window", "all-time" if mode == "evergreen" else ""),
        "is_expired": expired(mode, until), "sources": meta.get("sources") or [],
        "core_summary": summary[1].strip() if summary else "", "atomic_blocks": blocks, "body": body,
    }


def matches(note, query):
    return query.strip().casefold() in (note["slug"].casefold(), note["title"].casefold())


def add_source_args(parser):
    parser.add_argument("--block", type=str.upper, help="Một mã khối cho nội dung ngắn, ví dụ K02")
    parser.add_argument("--preview-draft", action="store_true", help="Chỉ tạo bản xem thử từ nháp")
    parser.add_argument("--allow-expired", action="store_true", help="Xem thử bài trending quá hạn")


def require_text(obj, *fields):
    for field in fields:
        if not isinstance(obj, dict) or not isinstance(obj.get(field), str) or not obj[field].strip():
            raise ValueError(f"Thiếu nội dung hợp lệ: {field}")


def signed_caption(text, provenance):
    context = provenance["source_context"]
    topic = f"{context['title']} {context.get('tags')} {context.get('claim', '')} {text}".casefold()
    finance = any(keyword in topic for keyword in (
        "trading", "price action", "tài chính", "đầu tư", "tai-chinh", "dau-tu", "chứng khoán",
        "phân tích kỹ thuật", "phan-tich-ky-thuat", "bitcoin", "crypto", "forex", "quản lý vốn",
    ))
    url = provenance["web_url"]
    if url and url not in text:
        text += f"\n{url}"
    if finance and "không phải khuyến nghị đầu tư" not in text.casefold():
        text += "\nNội dung chỉ phục vụ mục đích chia sẻ tri thức, không phải khuyến nghị đầu tư."
    if "TungDiLac" not in text:
        text += "\n— TungDiLac"
    return text


def load_source(args):
    payload = json.loads(Path(args.knowledge).expanduser().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Dữ liệu ghi chú không hợp lệ.")
    notes = payload.get("notes", [payload])
    if not isinstance(notes, list) or len(notes) != 1:
        raise ValueError("Chọn đúng một ghi chú theo slug hoặc tiêu đề.")
    note = notes[0]
    require_text(note, "slug", "title", "status", "body", "research_mode")
    if payload.get("query") and not matches(note, payload["query"]):
        raise ValueError("Ghi chú không khớp chủ đề.")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", note["slug"]):
        raise ValueError("Slug không hợp lệ.")
    draft = note["status"] == "draft" or any(
        "_inbox" in str(note.get(field, "")).replace("\\", "/").split("/") for field in ("relative_path", "path")
    )
    if note["status"] not in ("verified", "draft") or (draft and not args.preview_draft):
        raise ValueError("Ghi chú chưa duyệt hoặc đã lỗi thời.")
    stale = expired(note["research_mode"], note.get("valid_until")) or note.get("is_expired")
    if stale and not args.allow_expired:
        raise ValueError("Tri thức trending đã quá hạn, cần cập nhật nguồn.")
    blocks = note.get("atomic_blocks") or []
    if args.format == "short":
        blocks = [b for b in blocks if b["id"] == args.block]
        if not args.block or len(blocks) != 1:
            raise ValueError("Nội dung ngắn cần --block khớp đúng một khối, ví dụ K01.")
        require_text(blocks[0], "claim", "content")
        body = f"### {args.block} · {blocks[0]['claim']}\n{blocks[0]['content']}"
    else:
        if args.block:
            raise ValueError("Bài dài dùng toàn bài, không chọn --block.")
        body = note["body"]
    url = "" if draft else f"{args.web_url.rstrip('/')}/notes/{note['slug']}/"
    provenance = {
        "source_slug": note["slug"], "block_ids": [b["id"] for b in blocks],
        "web_url": url, "preview_only": bool(draft or stale),
        "source_context": {k: note.get(k) for k in
                           ("title", "relative_path", "status", "research_mode", "time_window", "valid_until", "sources", "tags")},
    }
    provenance["source_context"]["is_expired"] = bool(stale)
    if args.format == "short":
        provenance["source_context"]["claim"] = blocks[0]["claim"]
    sources = json.dumps(note.get("sources", []), ensure_ascii=False)
    return provenance, f"{note['title']}\n{body}\nNguồn đối chiếu: {sources}"
