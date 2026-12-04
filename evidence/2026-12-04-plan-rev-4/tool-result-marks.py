#!/usr/bin/env python3
"""tool-result-marks: in which shapes do the transcripts under a folder hand the user's words on inside a tool's
result? Counts only; no text of a transcript is printed (item #141, second review of pull request #151).

  python3 tool-result-marks.py FOLDER

Reads every *.jsonl under FOLDER (on the owner's machine: the harness's folder of transcripts for this repository)
and counts the `user` rows that hold tool results, and among them the marks owner-words-export.py copies (an answer
to the question tool, a refused call) and other wordings that would point to a third way. A count above 0 in the
last group is a row for a person to read; it is not proof of a third way, since a tool's own output can hold the
same words. Read-only; standard library only. Exit code 0; 2 usage.
"""
import collections
import json
import pathlib
import re
import sys

ANSWERED = "Your questions have been answered"
REFUSED = "The user doesn't want to"
OTHER = {"`the user said:` outside a refused call": re.compile(r"the user said:", re.I),
         "`User has answered`": re.compile(r"User has answered", re.I),
         "an error result that names what the user provided, replied or chose":
             re.compile(r"\b(user|human) (feedback|provided|responded|replied|answered|chose|selected)", re.I)}


def result_text(block: dict) -> str:
    inner = block.get("content")
    if isinstance(inner, list):
        return "\n".join(str(b.get("text")) for b in inner if isinstance(b, dict) and b.get("type") == "text")
    return inner if isinstance(inner, str) else ""


def main(argv: list) -> int:
    if len(argv) != 1:
        sys.stderr.write(__doc__)
        return 2
    files = sorted(pathlib.Path(argv[0]).rglob("*.jsonl"))
    counts, not_json = collections.Counter(), 0
    for path in files:
        for line in path.read_bytes().split(b"\n"):
            if b'"tool_result"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                not_json += 1
                continue
            if not isinstance(row, dict) or row.get("type") != "user":
                continue
            message = row.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, list):
                continue
            blocks = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"]
            if not blocks:
                continue
            counts["rows that hold tool results"] += 1
            texts = [result_text(block) for block in blocks]
            result = row.get("toolUseResult")
            answered = isinstance(result, dict) and ("answers" in result or "questions" in result)
            if answered or any(text.startswith(ANSWERED) for text in texts):
                counts["rows with answers to the question tool"] += 1
            if answered != any(text.startswith(ANSWERED) for text in texts):
                counts["rows where only one of the two answer marks is present"] += 1
            refused = any(text.startswith(REFUSED) for text in texts)
            counts["rows with a refused call"] += refused
            for name, mark in OTHER.items():
                for block, text in zip(blocks, texts):
                    in_scope = block.get("is_error") or not name.startswith("an error")
                    if in_scope and mark.search(text[:3000]) and not (refused and "said" in name):
                        counts[name] += 1
    print(f"tool-result-marks: {len(files)} transcripts")
    for name in ("rows that hold tool results", "rows with answers to the question tool",
                 "rows where only one of the two answer marks is present", "rows with a refused call", *OTHER):
        print(f"{counts[name]:7d}  {name}")
    print(f"{not_json:7d}  lines with a tool result that are not JSON")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
