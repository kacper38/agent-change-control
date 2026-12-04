#!/usr/bin/env python3
"""Print the messages the owner typed in a session between two times, word for word from the session's transcript,
each with the row it was copied from. Read-only; the transcript is the harness's JSON-lines file and stays on the
owner's machine.

  python3 owner-words-export.py TRANSCRIPT.jsonl FROM TO > owner-words-2026-12-03.txt
  FROM and TO are UTC times as the transcript writes them, compared as text: 2026-12-03T16:00 2026-12-03T20:30

Two kinds of row hold a typed message: a `user` row of an external user whose content is plain text, and the
`queue-operation` row with operation `enqueue`, which the harness writes when he types while the session works
(such a message reaches the session inside a later row and has no `user` row of its own). Rows the harness writes
as the user's (a tool result, a command's caveat, a compaction summary) are left out, and so is a queued row that
starts with a tag such as `<agent-message ...>` or `<task-notification>`: the harness queues a subagent's report and
a task's end the same way, and those are no words of his. The last lines count what was left out.
"""
import hashlib
import json
import pathlib
import re
import sys

HEAD = """The owner's words on plan rev 4 (item #141), 2026-12-03

What this is: every message the owner typed in the session that wrote plan rev 4, between the two times named at
the end, copied word for word from the session's transcript by owner-words-export.py, which lies beside this file.
The transcript stays on the owner's machine and is not in this repository; its file name and the rows are named, so
the owner can run the script on it again. The times are UTC, as the transcript records them.
"""
NOT_TYPED = ("<task-notification>", "<system-reminder>", "<command-name>", "<local-command", "Caveat:",
             "[Request interrupted")
TAG = re.compile(r"\s*<[a-z][a-z-]*[ >]")  # what the harness queues itself opens with a tag


def typed(row: dict):
    """The text of a message the owner typed, or None."""
    if row.get("type") == "queue-operation" and row.get("operation") == "enqueue":
        text = row.get("content")
        return text if isinstance(text, str) and not text.startswith(NOT_TYPED) and not TAG.match(text) else None
    if row.get("type") != "user" or row.get("userType") != "external" or row.get("isMeta"):
        return None
    if row.get("isCompactSummary"):
        return None
    content = (row.get("message") or {}).get("content")
    if not isinstance(content, str) or content.startswith(NOT_TYPED):
        return None
    return content


def main(argv: list) -> int:
    if len(argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    path, start, end = pathlib.Path(argv[0]), argv[1], argv[2]
    print(HEAD)
    count = queued_tags = 0
    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        stamp = str(row.get("timestamp") or "")
        if not start <= stamp <= end:
            continue
        text = typed(row)
        if text is None:
            if (row.get("type") == "queue-operation" and row.get("operation") == "enqueue"
                    and isinstance(row.get("content"), str) and TAG.match(row["content"])):
                queued_tags += 1
            continue
        count += 1
        kind = "typed while the session worked" if row.get("type") == "queue-operation" else "typed"
        print(f"Typed: {stamp} ({kind})")
        print(f"Text: {text}")
        print(f"Row {number}, sha256 of the row {hashlib.sha256(line.encode('utf-8')).hexdigest()}")
        print()
    print(f"Messages: {count}, from {start} to {end}")
    print(f"Queued rows left out because they open with a tag (reports of subagents, ends of tasks): {queued_tags}")
    print(f"Copied from: {path.name}")
    print(f"owner-words-export.py sha256 {hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
