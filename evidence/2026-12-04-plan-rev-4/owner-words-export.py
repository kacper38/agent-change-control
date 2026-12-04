#!/usr/bin/env python3
"""Copy the messages the owner typed in a session between two times, word for word from the session's transcript,
each with the row it stands in, and count every other row that could have held one. Read-only; the transcript is
the harness's JSON-lines file and stays on the owner's machine.

  python3 owner-words-export.py TRANSCRIPT.jsonl FROM TO > owner-words-2026-12-03.txt
  FROM and TO are UTC times as the transcript writes them, compared as text: 2026-12-03T16:00 2026-12-04T00:00

Two kinds of row can hold a typed message: a `user` row, and a `queue-operation` row, which the harness writes when
he types while the session works (such a message reaches the session inside a later row and has no `user` row of
its own). Rows that only repeat a typed message (the delivery of a queued one, the harness's note of the last
prompt) are not read. Every row of the two kinds between the two times gets exactly one class, and the last lines
count each class, so whatever is left out is left out by name:

  copied       a message he typed: a `user` row of an external user with plain text, or a queued text
  command      a slash command he ran: its name is in the count, its output is not copied
  output       what a slash command printed, and the caveat the harness puts before it
  tool         a tool's result
  summary      a compaction summary (`isCompactSummary`)
  harness      a text the harness marks as its own (`isMeta`): a skill's text, a command's report
  interrupt    the mark the harness writes when he interrupts a turn
  report       a report the harness wrote for the session; it opens with one of the tags in REPORT_TAGS
  bookkeeping  a queue row that takes a message off the queue again (every operation but `enqueue`)
  unknown      a shape this script does not know, such as a message with an image or a tag not listed here

The export fails when it cannot vouch that nothing typed is missing: a line that is not JSON (it cannot be placed
in time), a row of the two kinds without a time, or a row of class `unknown`. It still prints what it has, names
those lines by number for a person to read, ends with a line that starts INCOMPLETE, and exits 1.

The row shapes are the harness's own and are not documented: the classes are the shapes seen in this transcript on
2026-12-04, and a text that fits no other class is copied, never dropped.
Exit codes: 0 complete, 1 incomplete, 2 usage. Standard library only.
"""
import collections
import hashlib
import json
import pathlib
import re
import sys

HEAD = """The owner's words on plan rev 4 (item #141)

What this is: every message the owner typed in the session that wrote plan rev 4, between the two times named at
the end, copied word for word from the session's transcript by owner-words-export.py, which lies beside this file.
The lines after the messages count every other row of that time that could have held a typed message, by class.
The transcript stays on the owner's machine and is not in this repository; its file name and the rows are named, so
the owner can run the script on it again. The times are UTC, as the transcript records them.
"""
CLASSES = (("copied", "a message he typed, copied above"),
           ("command", "a slash command he ran, named here and not copied"),
           ("output", "what a slash command printed, or the caveat before it"),
           ("tool", "a tool's result"),
           ("summary", "a compaction summary"),
           ("harness", "a text the harness marks as its own"),
           ("interrupt", "the mark of an interruption"),
           ("report", "a report the harness wrote for the session"),
           ("bookkeeping", "a queue row that takes a message off the queue"),
           ("unknown", "a shape this script does not know"))
TAG = re.compile(r"\s*<([a-z][a-z-]*)[ >]")
COMMAND_NAME = re.compile(r"<command-name>\s*(\S+?)\s*</command-name>")
SLASH = re.compile(r"/[a-z][a-z0-9:_-]*(?:\s|$)")  # a slash command as he typed it into the queue
OUTPUT_TAGS = ("local-command-stdout", "local-command-stderr", "local-command-caveat")
REPORT_TAGS = ("task-notification", "agent-message", "cross-session-message", "system-reminder")
INTERRUPTED = "[Request interrupted"


def from_text(text, queued: bool) -> tuple:
    """(class, detail) of a row's plain text; for `copied` the detail is the text."""
    if not isinstance(text, str):
        return "unknown", ""
    if text.startswith(INTERRUPTED):
        return "interrupt", ""
    tag = TAG.match(text)
    if tag:
        if tag.group(1) == "command-name":
            name = COMMAND_NAME.search(text)
            return "command", name.group(1) if name else "?"
        if tag.group(1) in OUTPUT_TAGS:
            return "output", ""
        if tag.group(1) in REPORT_TAGS:
            return "report", tag.group(1)
        return "unknown", ""
    if queued and SLASH.match(text):
        return "command", text.split()[0]
    return "copied", text


def classify(row: dict) -> tuple:
    """(class, detail) of a `user` or `queue-operation` row."""
    if row.get("type") == "queue-operation":
        if row.get("operation") != "enqueue":
            return "bookkeeping", str(row.get("operation"))
        return from_text(row.get("content"), queued=True)
    if row.get("userType") != "external" or row.get("isSidechain"):
        return "unknown", ""
    if row.get("isCompactSummary"):
        return "summary", ""
    if row.get("isMeta"):
        return "harness", ""
    message = row.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        kinds = [block.get("type") if isinstance(block, dict) else None for block in content]
        if kinds and all(kind == "tool_result" for kind in kinds):
            return "tool", ""
        if kinds == ["text"] and str(content[0].get("text")).startswith(INTERRUPTED):
            return "interrupt", ""
        return "unknown", ""
    return from_text(content, queued=False)


def numbers(lines: list) -> str:
    return ", ".join(str(n) for n in lines[:20]) + (" and more" if len(lines) > 20 else "")


def main(argv: list) -> int:
    if len(argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    path, start, end = pathlib.Path(argv[0]), argv[1], argv[2]
    print(HEAD)
    counts, details = collections.Counter(), collections.defaultdict(collections.Counter)
    not_json, no_time, unknown = [], [], []
    lines, first, last = 0, "", ""
    for number, line in enumerate(path.read_bytes().split(b"\n"), 1):
        if not line.strip():
            continue
        lines += 1
        try:
            row = json.loads(line)
        except ValueError:  # also a line that is not UTF-8; a transcript still being written can end in one
            row = None
        if not isinstance(row, dict):
            not_json.append(number)
            continue
        stamp = str(row.get("timestamp") or "")
        if stamp:
            first, last = first or stamp, stamp
        if row.get("type") not in ("user", "queue-operation"):
            continue
        if not stamp:
            no_time.append(number)
            continue
        if not start <= stamp <= end:
            continue
        kind, detail = classify(row)
        counts[kind] += 1
        if kind == "unknown":
            unknown.append(number)
        elif kind != "copied":
            if detail:
                details[kind][detail] += 1
        else:
            how = "typed while the session worked" if row.get("type") == "queue-operation" else "typed"
            print(f"Typed: {stamp} ({how})")
            print(f"Text: {detail}")
            print(f"Row {number}, sha256 of the row {hashlib.sha256(line).hexdigest()}")
            print()
    print(f"Messages copied: {counts['copied']}, from {start} to {end}")
    print(f"Rows of the two kinds in that time: {sum(counts.values())}, each in one class:")
    for kind, label in CLASSES:
        named = ", ".join(f"{name} {n}" for name, n in sorted(details[kind].items()))
        print(f"  {counts[kind]:5d}  {label}{': ' + named if named else ''}")
    print(f"The transcript: {path.name}, {lines} lines, the first with a time at {first}, the last at {last}")
    print(f"owner-words-export.py sha256 {hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}")
    problems = []
    if not_json:
        problems.append(f"lines that are not JSON and cannot be placed in time: {len(not_json)} "
                        f"(lines {numbers(not_json)})")
    if no_time:
        problems.append(f"rows of the two kinds without a time: {len(no_time)} (lines {numbers(no_time)})")
    if unknown:
        problems.append(f"rows of a shape this script does not know: {len(unknown)} (lines {numbers(unknown)})")
    if problems:
        print("INCOMPLETE: " + "; ".join(problems) + ". A person reads those lines before this export is relied on.")
        return 1
    print("Complete: every line was read, and every row of the two kinds in that time has a class.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
