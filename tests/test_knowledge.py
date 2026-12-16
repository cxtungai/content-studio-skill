import json
import io
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

SKILLS = Path(__file__).resolve().parents[1] / "skills"
for skill in ("social-writer", "whiteboard-video", "social-publisher"):
    sys.path.insert(0, str(SKILLS / skill / "scripts"))

import read_secondbrain as reader
import generate_social_posts as social
import generate_script_grok as board
import publish_social as publisher
from knowledge import load_source, signed_caption


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.kb = self.root / "knowledge"
        self.kb.mkdir()
        self.path = self.kb / "price-action.md"
        self.path.write_text("""---
title: Price Action
status: verified
sources:
  - title: Book
---
### K01 · First
Wyckoff
### K02 · Second
Two
## 3. Ví dụ
Example
""", encoding="utf-8")
        self.note = self.collect()[0]
        self.data = self.root / "data.json"
        self.args = Namespace(knowledge=self.data, format="short", block="K02", web_url="https://example.org/",
                              preview_draft=False, allow_expired=False)

    def collect(self, query="price-action", draft=False, file=None):
        return reader.collect_notes(self.root, query, draft, 1, file)

    def load(self, *notes):
        self.data.write_text(json.dumps({"notes": notes}), encoding="utf-8")
        return load_source(self.args)

    def test_match(self):
        self.assertEqual(self.collect("price action"), [self.note])
        self.assertFalse(self.collect("wyckoff"))
        self.assertFalse(self.collect("price"))
        (self.kb / "other.md").write_bytes(self.path.read_bytes())
        with self.assertRaises(ValueError):
            self.collect("Price Action")

    def test_unfinished_trending_draft_does_not_block_lookup(self):
        (self.kb / "other.md").write_text(
            "---\ntitle: Other\nstatus: draft\nresearch: {mode: trending}\n---\nDraft", encoding="utf-8")
        self.assertEqual(self.collect(), [self.note])
        self.assertEqual(self.collect(draft=True), [self.note])
        with self.assertRaises(ValueError):
            self.collect("other", draft=True)

    def test_file_policy(self):
        for status in ("draft", "outdated"):
            self.path.write_text(f"---\ntitle: PA\nstatus: {status}\n---\ntext", encoding="utf-8")
            self.assertFalse(self.collect(file=self.path))
            self.assertEqual(bool(self.collect(draft=True, file=self.path)), status == "draft")
        inbox = self.kb / "_inbox"
        inbox.mkdir()
        self.path.rename(inbox / self.path.name)
        self.assertFalse(self.collect(file=inbox / self.path.name))

    def test_bad_inputs(self):
        for notes in ([], [self.note, self.note], [dict(self.note, status="draft")],
                      [dict(self.note, status="outdated")], [dict(self.note, body=" ")],
                      [dict(self.note, research_mode="trending", valid_until="2000-01-01")],
                      [dict(self.note, research_mode="trending", valid_until=None)]):
            with self.assertRaises(ValueError):
                self.load(*notes)
        self.args.preview_draft = True
        meta, _ = self.load(dict(self.note, status="draft"))
        self.assertTrue(meta["preview_only"])
        self.assertFalse(meta["web_url"])

    def test_block_vs_full_note(self):
        meta, body = self.load(self.note)
        self.assertEqual(meta["web_url"], "https://example.org/notes/price-action/")
        self.assertEqual(meta["block_ids"], ["K02"])
        self.assertIn("Two", body)
        self.assertIn("Book", body)
        self.assertNotIn("Wyckoff", body)
        self.assertNotIn("Example", body)
        self.args.block = "K99"
        with self.assertRaises(ValueError):
            self.load(self.note)
        self.args.block, self.args.format = None, "long"
        self.assertIn("Example", self.load(self.note)[1])
        self.args.block = "K01"
        with self.assertRaises(ValueError):
            self.load(self.note)

    @patch.dict("os.environ", XAI_API_KEY="mock")
    @patch("urllib.request.urlopen")
    def test_short_post_and_preview_gate(self, api):
        posts = dict(x="Test", threads="Test", short_video_title="Test", short_video_caption="Test")
        response = {"choices": [{"message": {"content": json.dumps(posts)}}]}
        api.return_value.__enter__.return_value.read.return_value = json.dumps(response).encode()
        self.args.allow_expired = True
        self.load(dict(self.note, research_mode="trending", valid_until="2000-01-01"))
        args = ["gen", "--knowledge", str(self.data), "--format", "short", "--block", "K02",
                "--out-dir", str(self.root)]
        with patch.object(sys, "argv", args), self.assertRaises(ValueError):
            social.main()
        api.assert_not_called()
        with patch.object(sys, "argv", args + ["--allow-expired"]):
            social.main()
        path = self.root / "social_posts.json"
        result = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(result["preview_only"])
        self.assertEqual(result["block_ids"], ["K02"])
        self.assertIn("TungDiLac", result["x"])
        self.assertIn("không phải khuyến nghị đầu tư", result["x"])
        self.assertNotIn("facebook", result)
        with patch.object(sys, "argv", ["publish", "--type", "text", "--from-json", str(path)]), \
                patch("sys.stderr", new_callable=io.StringIO) as err:
            with self.assertRaises(SystemExit):
                publisher.main()
            self.assertIn("không được phép đăng", err.getvalue())

    def test_mixed_platforms_require_matching_drafts(self):
        self.data.write_text(json.dumps({"x": "X post"}), encoding="utf-8")
        for kind in ("text", "photo"):
            for platforms in ("x,facebook", "facebook,x"):
                argv = ["publish", "--type", kind, "--platforms", platforms, "--from-json", str(self.data)]
                with patch.object(sys, "argv", argv), patch("sys.stderr", new_callable=io.StringIO) as err:
                    with self.assertRaises(SystemExit):
                        publisher.main()
                    self.assertIn("Thiếu bản nháp cho: facebook", err.getvalue())

    def test_x_length_after_signing(self):
        source, _ = self.load(self.note)
        url = source["web_url"]
        social.check_x_length("a" * 256 + " " + url, url)
        social.check_x_length(signed_caption("a" * 135, source), url)
        with self.assertRaisesRegex(ValueError, "280"):
            social.check_x_length(signed_caption("a" * 240, source), url)

    def test_publish_dry_run(self):
        with patch.object(sys, "argv", ["publish", "--type", "text", "--title", "Demo"]), \
                patch("sys.stdout", new_callable=io.StringIO) as out, patch("sys.stderr", io.StringIO()):
            self.assertEqual(publisher.main(), 2)
            self.assertEqual(json.loads(out.getvalue())["status"], "DRY_RUN_WAITING_APPROVAL")

    @patch.dict("os.environ", XAI_API_KEY="mock")
    @patch("urllib.request.urlopen")
    def test_empty_response_fails_before_saving(self, api):
        self.load(self.note)
        api.return_value.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"{}"}}]}'
        for generator, flag in ((social, "--out-dir"), (board, "--out")):
            out = self.root / "out"
            with patch.object(sys, "argv", ["gen", "--knowledge", str(self.data), "--format", "short",
                                            "--block", "K02", flag, str(out)]):
                with self.assertRaises(ValueError):
                    generator.main()
            self.assertFalse(out.exists())
        self.assertEqual(api.call_count, 2)
