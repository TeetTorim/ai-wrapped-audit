#!/usr/bin/env python3
"""Offline metadata-only collectors. Outputs one source object as JSON to stdout."""

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta, timezone
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import zipfile


UTC = timezone.utc
JSON_LIMIT = 128 * 1024 * 1024
LINE_LIMIT = 16 * 1024 * 1024
CHAT_MEMBER = re.compile(r"conversations(?:[-_]\d+)?\.json\Z", re.I)
AUTOMATED_SOURCES = {"subagent", "guardian_review", "agent_created_thread", "cloud_threads.create"}


class InputError(Exception):
    """Public error messages must not echo any inputs or filesystem locations."""


class CompressedReadError(Exception):
    """Keep decompress diagnostics containing local paths out of output."""


def object_or_empty(value):
    return value if isinstance(value, dict) else {}


def stable_id(value):
    if isinstance(value, str) and 0 < len(value) <= 256:
        return value
    return None


def timestamp(value):
    """Accept UNIX seconds/milliseconds and ISO 8601 with explicit offset."""
    try:
        if type(value) in (float, int) and math.isfinite(value):
            return datetime.fromtimestamp(value / 1000 if abs(value) >= 1e11 else value, UTC)
        if isinstance(value, str) and 1 <= len(value) <= 64:
            dt = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
            if dt.tzinfo is not None:
                return dt.astimezone(UTC)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def in_period(value, start, end):
    return value is not None and start <= value < end


def source(label, start, end, coverage, metrics, monthly, notes):
    return {
        "label": label,
        "period": f"{start.date()} to {(end - timedelta(days=1)).date()} (UTC)",
        "coverage": coverage,
        "metrics": [{"label": k, "value": v} for k, v in metrics],
        "series": [{"label": k, "value": v} for k, v in sorted(monthly.items())],
        "notes": notes,
    }


def read_chat_documents(path):
    if path.suffix.lower() == ".json":
        if path.stat().st_size > JSON_LIMIT:
            raise InputError("ChatGPT JSON exceeds the 128 MiB per-file limit.")
        with path.open("rb") as stream:
            yield json.load(stream)
        return
    if path.suffix.lower() != ".zip":
        raise InputError("Provide a ChatGPT JSON file or an export ZIP.")
    with zipfile.ZipFile(path) as archive:
        matches = [
            item for item in archive.infolist()
            if not item.is_dir() and CHAT_MEMBER.fullmatch(PurePosixPath(item.filename).name)
        ]
        if not matches:
            raise InputError("The ZIP has no recognized conversations JSON member.")
        for item in matches:
            if item.file_size > JSON_LIMIT:
                raise InputError("A ChatGPT conversation ZIP member exceeds 128 MiB.")
            with archive.open(item) as stream:
                raw = stream.read(JSON_LIMIT + 1)
            if len(raw) > JSON_LIMIT:
                raise InputError("A ChatGPT conversation ZIP member exceeds 128 MiB.")
            yield json.loads(raw)


def collect_chatgpt(path, start, end):
    conversations = set()
    created = set()
    active = set()
    seen_messages = set()
    monthly = Counter()
    missing = 0
    for doc in read_chat_documents(path):
        if isinstance(doc, dict):
            doc = doc.get("conversations")
        if not isinstance(doc, list):
            raise InputError("The ChatGPT export must contain a list of conversations.")
        for convo in doc:
            convo = object_or_empty(convo)
            cid = stable_id(convo.get("id")) or stable_id(convo.get("conversation_id"))
            if cid is None:
                missing += 1
                continue
            conversations.add(cid)
            if in_period(timestamp(convo.get("create_time")), start, end):
                created.add(cid)
            for node_id, node in object_or_empty(convo.get("mapping")).items():
                msg = object_or_empty(object_or_empty(node).get("message"))
                if object_or_empty(msg.get("author")).get("role") != "user":
                    continue
                msg_id = stable_id(msg.get("id")) or stable_id(node_id)
                moment = timestamp(msg.get("create_time"))
                if msg_id is None or moment is None:
                    missing += 1
                    continue
                key = (cid, msg_id)
                if not in_period(moment, start, end) or key in seen_messages:
                    continue
                seen_messages.add(key)
                active.add(cid)
                monthly[moment.strftime("%Y-%m")] += 1
    if not conversations:
        raise InputError("The selected ChatGPT export contains no identifiable conversations.")
    return source(
        "ChatGPT", start, end, f"{len(conversations)} distinct conversations in supplied export",
        [("Conversations created", len(created)), ("Conversations with user messages", len(active)),
         ("Recorded user messages", len(seen_messages))], monthly,
        ["Message counts include different branches if present, with duplicate message IDs removed.",
         f"{missing} rows with missing IDs or user-message timestamps were skipped. Deleted or unexported activity is not counted."],
    )


def rollout_files(paths):
    """Do not follow symlinks or infer a default data location."""
    result = set()
    for path in paths:
        if path.is_symlink() or not path.exists():
            raise InputError("A supplied Codex path does not exist or is a symlink.")
        if path.is_file():
            candidates = [path]
        elif path.is_dir():
            candidates = (
                Path(directory) / filename
                for directory, _, filenames in os.walk(path, followlinks=False)
                for filename in filenames
            )
        else:
            raise InputError("A supplied Codex path is not a regular file or directory.")
        for item in candidates:
            if item.name.endswith((".jsonl", ".jsonl.zst")) and item.is_file() and not item.is_symlink():
                result.add(item.resolve())
    return sorted(result)


def integer_tokens(value):
    return value if type(value) is int and 0 <= value <= 10**12 else None


@contextmanager
def codex_stream(path, zstd):
    if not path.name.endswith(".zst"):
        with path.open("rb") as stream:
            yield stream
        return
    try:
        with subprocess.Popen(
            [zstd, "-dc", "--", str(path.resolve())],
            shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as process:
            with process.stdout as stream:
                yield stream
            if process.wait() != 0:
                raise CompressedReadError()
    except OSError as exc:
        raise CompressedReadError() from exc


def codex_metadata(path, start, end, zstd=None):
    meta = {}
    structured = {}
    legacy = set()
    responses = {}
    malformed = 0
    with codex_stream(path, zstd) as stream:
        while raw := stream.readline(LINE_LIMIT + 1):
            if len(raw) > LINE_LIMIT:
                while raw and not raw.endswith(b"\n"):
                    raw = stream.readline(LINE_LIMIT + 1)
                malformed += 1
                continue
            try:
                entry = object_or_empty(json.loads(raw))
            except (ValueError, UnicodeError, RecursionError):
                malformed += 1
                continue
            kind = entry.get("type")
            payload = object_or_empty(entry.get("payload"))
            if kind == "session_meta" and not meta:
                meta = {
                    k: payload.get(k) for k in (
                        "id", "timestamp", "thread_source", "source", "forked_from_id",
                        "parent_thread_id", "agent_path"
                    )
                }
                meta["timestamp"] = meta["timestamp"] or entry.get("timestamp")
                continue
            moment = timestamp(entry.get("timestamp"))
            sid = stable_id(meta.get("id"))
            if not sid or not in_period(moment, start, end):
                continue
            if kind == "event_msg":
                item_type = payload.get("type")
                item = object_or_empty(payload.get("item"))
                if item_type == "item_completed" and item.get("type") == "UserMessage":
                    owner = stable_id(payload.get("thread_id"))
                    if (owner and owner != sid) or (
                        not owner and (meta.get("forked_from_id") or meta.get("parent_thread_id"))
                    ):
                        continue
                    mid = stable_id(item.get("client_id")) or stable_id(item.get("id"))
                    if mid:
                        structured.setdefault(mid, moment)
                elif item_type == "user_message" and not (
                    meta.get("forked_from_id") or meta.get("parent_thread_id")
                ):
                    legacy.add(moment)
            elif kind == "token_usage_record" and stable_id(payload.get("thread_id")) == sid:
                rid = stable_id(payload.get("response_id"))
                usage = object_or_empty(payload.get("usage"))
                a = integer_tokens(usage.get("input_tokens"))
                b = integer_tokens(usage.get("output_tokens"))
                if rid and a is not None and b is not None:
                    responses.setdefault(rid, (a, b))
    return meta, structured, legacy, responses, malformed


def collect_codex(paths, start, end):
    files = rollout_files(paths)
    compressed = sum(p.name.endswith(".zst") for p in files)
    zstd = shutil.which("zstd") if compressed else None
    if zstd:
        zstd = str(Path(zstd).resolve())
    if not files:
        raise InputError("No Codex .jsonl or .jsonl.zst files found in the supplied paths.")
    if compressed == len(files) and not zstd:
        raise InputError("Only compressed Codex logs found; install zstd yourself or supply uncompressed JSONL.")
    session_ids = set()
    created = set()
    active = set()
    structured_by_thread = {}
    legacy_by_thread = {}
    responses = {}
    malformed = skipped = duplicates = compressed_read = compressed_skipped = compressed_failed = 0
    for p in files:
        if p.name.endswith(".zst") and not zstd:
            compressed_skipped += 1
            continue
        try:
            meta, structured, legacy, response_rows, failures = codex_metadata(p, start, end, zstd)
        except CompressedReadError:
            compressed_failed += 1
            continue
        compressed_read += p.name.endswith(".zst")
        malformed += failures
        sid = stable_id(meta.get("id"))
        raw_source = meta.get("source")
        source_name = meta.get("thread_source") or (raw_source if isinstance(raw_source, str) else None)
        if sid is None or (isinstance(source_name, str) and source_name in AUTOMATED_SOURCES) or (
            isinstance(raw_source, dict) and "subagent" in raw_source
        ) or meta.get("parent_thread_id") or meta.get("agent_path"):
            skipped += 1
            continue
        if sid in session_ids:
            duplicates += 1
        session_ids.add(sid)
        if in_period(timestamp(meta.get("timestamp")), start, end):
            created.add(sid)
        target = structured_by_thread.setdefault(sid, {})
        for mid, when in structured.items():
            target.setdefault(mid, when)
        legacy_by_thread.setdefault(sid, set()).update(legacy)
        for rid, totals in response_rows.items():
            responses.setdefault((sid, rid), totals)
    if not session_ids:
        if compressed_failed:
            raise InputError("No eligible Codex sessions could be read; one or more compressed logs failed to decompress.")
        raise InputError("No identifiable non-automated sessions in supplied Codex logs.")
    monthly = Counter()
    for sid, ids in structured_by_thread.items():
        # Older logs often contain only legacy events; when both forms appear,
        # prefer structured events to avoid counting the same message twice.
        events = ids.values() if ids else legacy_by_thread[sid]
        for moment in events:
            active.add(sid)
            monthly[moment.strftime("%Y-%m")] += 1
    metrics = [
        ("Sessions created", len(created)), ("Sessions with user-message events", len(active)),
        ("Recorded user-message events", sum(monthly.values())),
    ]
    if responses:
        metrics.extend([
            ("Tokens in eligible per-response records", sum(a + b for a, b in responses.values())),
            ("Distinct eligible token response records", len(responses)),
        ])
    notes = [
        "Only supplied local JSONL and readable .jsonl.zst logs were used. Known automated threads are excluded; recorded user-message events are not proof of human authorship.",
        "User-message events are de-duplicated by identifiers where available, or by timestamp for legacy records. If both formats occur in one session, only structured records count.",
        "Token records count only explicitly attributed, in-period responses, not cumulative snapshots, estimated charges or missing telemetry.",
        f"Compressed files: {compressed_read} read via installed zstd, {compressed_skipped} skipped because zstd was unavailable and {compressed_failed} failed to decompress.",
        f"Skipped {skipped} automated/unidentified files and {malformed} malformed/oversize records; combined {duplicates} repeated session logs.",
    ]
    return source("Codex", start, end, f"{len(session_ids)} distinct eligible sessions in supplied logs", metrics, monthly, notes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="collector", required=True)
    for name in ("chatgpt", "codex"):
        command = sub.add_parser(name)
        command.add_argument("--year", type=int, required=True, help="Calendar year (UTC)")
        command.add_argument("--through", type=date.fromisoformat, help="Optional final day, inclusive (YYYY-MM-DD, UTC)")
        command.add_argument("paths", type=Path, nargs=1 if name == "chatgpt" else "+", help="Explicit local source path(s)")
    args = parser.parse_args(argv)
    if not 1970 <= args.year <= 9998 or (args.through and args.through.year != args.year):
        parser.error("Use a supported year and a through-date in that calendar year.")
    start = datetime(args.year, 1, 1, tzinfo=UTC)
    end = datetime.combine(args.through + timedelta(days=1), time.min, tzinfo=UTC) if args.through else datetime(args.year + 1, 1, 1, tzinfo=UTC)
    try:
        data = (collect_chatgpt(args.paths[0], start, end) if args.collector == "chatgpt"
                else collect_codex(args.paths, start, end))
        json.dump(data, sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
    except InputError as exc:
        parser.exit(2, f"{exc}\n")
    except (OSError, ValueError, UnicodeError, RecursionError, RuntimeError, zipfile.BadZipFile):
        parser.exit(2, "Could not read the selected source. Check its format and access.\n")


if __name__ == "__main__":
    main()
