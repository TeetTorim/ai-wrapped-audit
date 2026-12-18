import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile


COLLECTOR = Path(__file__).resolve().parents[1] / "collect.py"
CANARY = "PRIVATE-CONTENT-CANARY-never-output"
IN = "2026-03-03T00:00:00Z"
END = "2026-03-04T00:00:00Z"


def run(*args, env=None):
    return subprocess.run(
        [sys.executable, "-B", str(COLLECTOR), *map(str, args)],
        capture_output=True, check=False, text=True, env=env,
    )


def metrics(data):
    return {entry["label"]: entry["value"] for entry in data["metrics"]}


def event(kind, payload, timestamp=IN):
    return {"type": kind, "timestamp": timestamp, "payload": payload}


def write_events(path, *events):
    path.write_text("".join(json.dumps(item) + "\n" for item in events))


class CollectTest(unittest.TestCase):
    def test_chatgpt_zip_duplicates_branches_and_half_open_cutoff(self):
        def message(mid, role, when):
            return {"message": {"id": mid, "author": {"role": role}, "create_time": when,
                                "content": {"parts": [CANARY]}}}

        chat = {"id": "chatid-" + CANARY, "title": CANARY, "create_time": IN,
                "mapping": {"a": message("same", "user", IN),
                            "b": message("same", "user", IN),
                            "c": message("response", "assistant", IN),
                            "d": message("after", "user", END),
                            "e": message("previous", "user", "2025-12-31T23:59:59Z"),
                            "f": message("bad", "user", None)}}
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "account.zip"
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("a/conversations.json", json.dumps([chat]))
                archive.writestr("b/conversations_1.json", json.dumps([chat]))
                archive.writestr("ignored_private_entry.json", CANARY)
            result = run("chatgpt", "--year", 2026, "--through", "2026-03-03", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(CANARY, result.stdout)
        parsed = json.loads(result.stdout)
        self.assertEqual(metrics(parsed), {"Conversations created": 1,
                          "Conversations with user messages": 1, "Recorded user messages": 1})
        self.assertEqual(parsed["series"], [{"label": "2026-03", "value": 1}])
        self.assertTrue(parsed["period"].endswith("2026-03-03 (UTC)"))

    def test_codex_own_responses_dedup_without_cumulative_or_inherited_counts(self):
        sid = "primary-" + CANARY
        meta = event("session_meta", {"id": sid, "timestamp": IN, "thread_source": "user"})
        child = event("session_meta", {"id": "automatic", "timestamp": IN, "thread_source": "subagent", "parent_thread_id": sid})
        def record(rid, owner=sid, when=IN):
            return event("token_usage_record", {"thread_id": owner, "response_id": rid,
                         "usage": {"input_tokens": 70, "cached_input_tokens": 50, "output_tokens": 11},
                         "thread_token_usage": {"total_tokens": 999999}}, when)
        def message(mid, owner=sid, when=IN):
            return event("event_msg", {"type": "item_completed", "thread_id": owner,
                         "item": {"type": "UserMessage", "id": mid, "content": [CANARY]}}, when)
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            events = (
                meta, message("owned"), message("owned"), message("foreign", "parent"),
                message("future", when=END), record("only"), record("only"),
                record("foreign", "parent"), record("future", when=END),
                event("event_msg", {"type": "token_count", "info": {"total_token_usage": {"total_tokens": 999999}}}),
            )
            write_events(folder / "a.jsonl", *events)
            write_events(folder / "same-session.jsonl", *events)
            write_events(folder / "child.jsonl", child, message("ignored", "automatic"), record("ignored", "automatic"))
            (folder / "archived.jsonl.zst").write_bytes(b"unsupported format")
            result = run("codex", "--year", 2026, "--through", "2026-03-03", folder)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(CANARY, result.stdout)
        self.assertNotIn("999999", result.stdout)
        parsed = json.loads(result.stdout)
        self.assertEqual(metrics(parsed), {"Sessions created": 1, "Sessions with user-message events": 1,
                         "Recorded user-message events": 1, "Tokens in eligible per-response records": 81,
                         "Distinct eligible token response records": 1})
        self.assertTrue(any("1 failed to decompress" in note or "1 skipped because zstd" in note
                            for note in parsed["notes"]))

    def test_invalid_export_does_not_echo_contents(self):
        with tempfile.TemporaryDirectory() as work:
            file = Path(work) / "malformed.json"
            file.write_text(CANARY)
            result = run("chatgpt", "--year", 2026, file)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(CANARY, result.stdout + result.stderr)

    def test_compressed_only_cannot_claim_zero_activity(self):
        with tempfile.TemporaryDirectory() as work:
            file = Path(work) / "archive.jsonl.zst"
            file.write_bytes(b"unsupported")
            result = run("codex", "--year", 2026, file, env={**os.environ, "PATH": ""})
        self.assertEqual(result.returncode, 2)
        self.assertIn("install zstd yourself", result.stderr)

    @unittest.skipUnless(shutil.which("zstd"), "requires already installed zstd")
    def test_compressed_codex_synthetic_archive(self):
        sid = "synthetic-archive"
        # A Zstandard single-segment frame containing a last, raw (uncompressed) block.
        # The two-byte frame content size stores decompressed size minus 256.
        payload = ("\n".join(map(json.dumps, (
            event("session_meta", {"id": sid, "timestamp": IN, "thread_source": "user"}),
            event("event_msg", {"thread_id": sid, "type": "item_completed",
                                "item": {"type": "UserMessage", "id": "1", "content": CANARY}}),
        ))) + "\n").encode()
        frame = (b"\x28\xb5\x2f\xfd\x60" + (len(payload) - 256).to_bytes(2, "little")
                 + ((len(payload) << 3) | 1).to_bytes(3, "little") + payload)
        with tempfile.TemporaryDirectory() as work:
            file = Path(work) / "synthetic.jsonl.zst"
            file.write_bytes(frame)
            result = run("codex", "--year", 2026, file)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(CANARY, result.stdout)
        parsed = json.loads(result.stdout)
        self.assertEqual(metrics(parsed)["Recorded user-message events"], 1)
        self.assertTrue(any("1 read via installed zstd" in note for note in parsed["notes"]))


if __name__ == "__main__":
    unittest.main()
