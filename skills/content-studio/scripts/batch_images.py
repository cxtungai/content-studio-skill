#!/usr/bin/env python3
"""OpenAI Batch API helper for full-resolution scene images (50% cheaper than sync API).

Supports:
  1. submit: build JSONL from script.json, upload to /v1/files, create /v1/batches job
  2. status: check batch progress
  3. wait:   poll until completed and download all decoded scene_XX.png files into out-dir
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any


def build_image_prompt(seg: dict[str, Any], style: str = "whiteboard_hand") -> str:
    if style == "whiteboard_hand":
        prefix = (
            "Pure solid white #FFFFFF background, clean black-ink hand-drawn whiteboard explainer doodle illustration "
            "(VideoScribe style) with bold crisp black marker outlines, minimal selective green and red accent strokes, "
            "clear visual metaphors and simple editorial characters, centered with generous white margin, "
            "strictly zero text, zero letters, zero words, zero numbers: "
        )
    else:
        prefix = (
            "Editorial finance infographic illustration, minimalist high-contrast dark slate or clean whiteboard sketch "
            "with subtle emerald and crimson accents, zero text, zero letters, zero numbers: "
        )
    return prefix + str(seg.get("visual_prompt") or seg.get("headline") or "")


def _upload_batch_file(jsonl_bytes: bytes, api_key: str) -> str:
    boundary = "----ContentStudioBatch" + uuid.uuid4().hex
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n'
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="scenes_batch.jsonl"\r\n'
        "Content-Type: application/jsonl\r\n\r\n"
    ).encode("utf-8") + jsonl_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        "https://api.openai.com/v1/files",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())["id"]


def submit_batch(
    script_data: dict[str, Any],
    out_dir: Path,
    api_key: str,
    style: str = "whiteboard_hand",
    aspect: str = "16:9",
    model: str = "gpt-image-2",
    quality: str = "medium",
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    size = "1536x1024" if aspect == "16:9" else "1024x1536"

    lines: list[str] = []
    manifest: dict[str, str] = {}
    for ep in script_data.get("episodes") or []:
        ep_num = int(ep.get("episode_num") or 1)
        ep_dir = out_dir / f"ep{ep_num:02d}"
        ep_dir.mkdir(parents=True, exist_ok=True)
        for i, seg in enumerate(ep.get("segments") or []):
            cid = f"ep{ep_num:02d}_scene_{i:02d}"
            manifest[cid] = str(ep_dir / f"scene_{i:02d}.png")
            row = {
                "custom_id": cid,
                "method": "POST",
                "url": "/v1/images/generations",
                "body": {
                    "model": model,
                    "prompt": build_image_prompt(seg, style=style),
                    "size": size,
                    "quality": quality,
                },
            }
            lines.append(json.dumps(row, ensure_ascii=False))

    jsonl_path = out_dir / "batch_input.jsonl"
    jsonl_text = "\n".join(lines) + "\n"
    jsonl_path.write_text(jsonl_text, encoding="utf-8")

    file_id = _upload_batch_file(jsonl_text.encode("utf-8"), api_key)
    req = urllib.request.Request(
        "https://api.openai.com/v1/batches",
        data=json.dumps(
            {
                "input_file_id": file_id,
                "endpoint": "/v1/images/generations",
                "completion_window": "24h",
            }
        ).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        batch_obj = json.loads(resp.read().decode())

    state = {
        "batch_id": batch_obj["id"],
        "input_file_id": file_id,
        "status": batch_obj.get("status"),
        "model": model,
        "size": size,
        "quality": quality,
        "count": len(lines),
        "manifest": manifest,
    }
    state_path = out_dir / "batch_state.json"
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def get_batch_status(batch_id: str, api_key: str) -> dict[str, Any]:
    req = urllib.request.Request(
        f"https://api.openai.com/v1/batches/{batch_id}",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def download_batch_results(batch_obj: dict[str, Any], manifest: dict[str, str], api_key: str) -> int:
    output_file_id = batch_obj.get("output_file_id")
    if not output_file_id:
        raise RuntimeError(f"Batch {batch_obj.get('id')} has no output_file_id (status={batch_obj.get('status')}, errors={batch_obj.get('errors')})")

    req = urllib.request.Request(
        f"https://api.openai.com/v1/files/{output_file_id}/content",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw_lines = resp.read().decode("utf-8").splitlines()

    saved = 0
    for line in raw_lines:
        if not line.strip():
            continue
        item = json.loads(line)
        cid = item.get("custom_id", "")
        resp_body = (item.get("response") or {}).get("body") or {}
        data_list = resp_body.get("data") or []
        if cid in manifest and data_list:
            b64 = data_list[0].get("b64_json")
            if b64:
                out_p = Path(manifest[cid])
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_bytes(base64.b64decode(b64))
                saved += 1
    return saved


def run_batch_and_wait(
    script_data: dict[str, Any],
    out_dir: Path,
    api_key: str,
    style: str = "whiteboard_hand",
    aspect: str = "16:9",
    poll_secs: int = 15,
    timeout_secs: int = 3600,
) -> int:
    state = submit_batch(script_data, out_dir, api_key, style=style, aspect=aspect)
    batch_id = state["batch_id"]
    print(f"BATCH SUBMITTED: {batch_id} ({state['count']} full-res {state['size']} images, 50% off)", flush=True)

    deadline = time.time() + timeout_secs
    while time.time() < deadline:
        info = get_batch_status(batch_id, api_key)
        st = info.get("status")
        rc = info.get("request_counts") or {}
        print(f"BATCH {batch_id}: status={st} completed={rc.get('completed', 0)}/{rc.get('total', state['count'])} failed={rc.get('failed', 0)}", flush=True)
        if st == "completed":
            saved = download_batch_results(info, state["manifest"], api_key)
            print(f"BATCH DOWNLOADED: {saved}/{state['count']} PNGs", flush=True)
            return saved
        if st in ("failed", "expired", "cancelled"):
            raise RuntimeError(f"Batch {batch_id} ended with status={st}: {info.get('errors')}")
        time.sleep(poll_secs)

    raise TimeoutError(f"Batch {batch_id} still running after {timeout_secs}s; resume with batch_images.py wait --state {out_dir / 'batch_state.json'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenAI Batch API helper for 50%-off full-resolution scene images.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sub = sub.add_parser("submit")
    p_sub.add_argument("--script", required=True)
    p_sub.add_argument("--style", default="")
    p_sub.add_argument("--aspect", default="")
    p_sub.add_argument("--out-dir", required=True)

    p_wait = sub.add_parser("wait")
    p_wait.add_argument("--state", required=True)
    p_wait.add_argument("--poll", type=int, default=15)
    p_wait.add_argument("--timeout", type=int, default=3600)

    args = parser.parse_args()
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Thiếu OPENAI_API_KEY trong môi trường.")

    if args.cmd == "submit":
        data = json.loads(Path(args.script).read_text(encoding="utf-8"))
        style = args.style or data.get("style") or "whiteboard_hand"
        aspect = args.aspect or data.get("aspect") or "16:9"
        state = submit_batch(data, Path(args.out_dir).expanduser().resolve(), api_key, style=style, aspect=aspect)
        print(json.dumps({"batch_id": state["batch_id"], "count": state["count"], "size": state["size"]}, indent=2))
        return 0

    state_path = Path(args.state).expanduser().resolve()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    batch_id = state["batch_id"]
    deadline = time.time() + args.timeout
    while time.time() < deadline:
        info = get_batch_status(batch_id, api_key)
        st = info.get("status")
        rc = info.get("request_counts") or {}
        print(f"BATCH {batch_id}: status={st} completed={rc.get('completed', 0)}/{rc.get('total', state['count'])} failed={rc.get('failed', 0)}", flush=True)
        if st == "completed":
            saved = download_batch_results(info, state["manifest"], api_key)
            print(f"OK downloaded {saved}/{state['count']} images")
            return 0
        if st in ("failed", "expired", "cancelled"):
            raise RuntimeError(f"Batch {batch_id} failed: {info.get('errors')}")
        time.sleep(args.poll)
    raise TimeoutError(f"Batch {batch_id} timed out after {args.timeout}s")


if __name__ == "__main__":
    raise SystemExit(main())
