#!/usr/bin/env python3
"""tool-result-marks: in which shapes do the transcripts under a folder hand the user's words on inside a tool's
result? Counts only; no text of a transcript is printed (item #141, second review of pull request #151).

  python3 tool-result-marks.py FOLDER

Reads every *.jsonl under FOLDER (on the owner's machine: the harness's folder of transcripts for this repository)
and counts the `user` rows that hold tool results, and among them the marks owner-words-export.py copies (an answer
to the question tool, a refused call) and other wordings that would point to a third way. Every count is of rows,
a row counted once however many of its results match. A wording is looked for in the first 3,000 characters of
each result: `the user said:` in a result that is not a refused call, the error wording only in a result marked as
an error. A count above 0 in the last group is a row for a person to read; it is not proof of a third way, since a
tool's own output can hold the same words. Each such row is listed after the counts by its transcript's file name
and line number. A line that holds "tool_result" but is not a `user` row with a tool result in its list of content
is not read, since the harness hands a tool's result to the session in a `user` row; such lines are counted by type.
The output names the run time, the sha256 of this script, and the transcripts by number, bytes and one digest: the
bytes of every file, in the order of their paths sorted as text, fed to one sha256. No path is printed.
Read-only; standard library only. Exit codes: 0; 2 usage, or FOLDER is not a folder.
"""
import collections
import datetime
import hashlib
import json
import pathlib
import re
import sys

ANSWERED = "Your questions have been answered"
REFUSED = "The user doesn't want to"
SAID = "`the user said:` outside a refused call"
ERROR = "an error result that names what the user provided, replied or chose"
OTHER = {SAID: re.compile(r"the user said:", re.I),
         "`User has answered`": re.compile(r"User has answered", re.I),
         ERROR: re.compile(r"\b(user|human) (feedback|provided|responded|replied|answered|chose|selected)", re.I)}
SEARCHED = 3000  # the characters at the start of a result in which a wording of OTHER is looked for


def result_text(block: dict) -> str:
    inner = block.get("content")
    if isinstance(inner, list):
        return "\n".join(str(b.get("text")) for b in inner if isinstance(b, dict) and b.get("type") == "text")
    return inner if isinstance(inner, str) else ""


def searched(name: str, block: dict, text: str) -> bool:
    """Whether the wording `name` is looked for in this result, as its label says."""
    if name == SAID:
        return not text.startswith(REFUSED)
    if name == ERROR:
        return bool(block.get("is_error"))
    return True


def main(argv: list) -> int:
    if len(argv) != 1:
        sys.stderr.write(__doc__)
        return 2
    folder = pathlib.Path(argv[0])
    if not folder.is_dir():
        sys.stderr.write("FOLDER is not a folder\n")
        return 2
    files = sorted(folder.rglob("*.jsonl"), key=str)
    counts, not_read, listed, not_json = collections.Counter(), collections.Counter(), [], 0
    total, digest = 0, hashlib.sha256()
    for path in files:
        data = path.read_bytes()
        total += len(data)
        digest.update(data)
        for number, line in enumerate(data.split(b"\n"), 1):
            if b'"tool_result"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                not_json += 1
                continue
            row = row if isinstance(row, dict) else {"type": "(not an object)"}
            message = row.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            content = content if isinstance(content, list) else []
            blocks = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"]
            if row.get("type") != "user" or not blocks:
                not_read[str(row.get("type"))] += 1
                continue
            counts["rows that hold tool results"] += 1
            texts = [result_text(block) for block in blocks]
            result = row.get("toolUseResult")
            asked = isinstance(result, dict) and ("answers" in result or "questions" in result)
            answered = any(text.startswith(ANSWERED) for text in texts)
            counts["rows with answers to the question tool"] += asked or answered
            counts["rows where only one of the two answer marks is present"] += asked != answered
            counts["rows with a refused call"] += any(text.startswith(REFUSED) for text in texts)
            labels = [name for name, mark in OTHER.items() if any(
                searched(name, block, text) and mark.search(text[:SEARCHED]) for block, text in zip(blocks, texts))]
            counts.update(labels)
            if labels:
                listed.append((path.name, number, labels))
    print(f"tool-result-marks, run {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"this script: sha256 {hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}")
    print(f"tool-result-marks: {len(files)} transcripts, {total} bytes, sha256 over all of them {digest.hexdigest()}")
    for name in ("rows that hold tool results", "rows with answers to the question tool",
                 "rows where only one of the two answer marks is present", "rows with a refused call", *OTHER):
        print(f"{counts[name]:7d}  {name}")
    print(f"{not_json:7d}  lines with a tool result that are not JSON")
    named = ", ".join(f"{kind} {n}" for kind, n in sorted(not_read.items()))
    print(f"{sum(not_read.values()):7d}  lines with \"tool_result\" that are not a `user` row with a tool result, "
          f"not read{': ' + named if named else ''}")
    if listed:
        print("The rows counted under the three wordings, by transcript and line:")
    for name, number, labels in sorted(listed):
        print(f"  {name} line {number}: {', '.join(labels)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
