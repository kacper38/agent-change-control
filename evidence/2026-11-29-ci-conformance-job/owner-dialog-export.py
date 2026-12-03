"""Print one dialog of a session with the owner, word for word from the session's transcript: each question, each
option with its description, and the answer line the harness returned, with the two rows it was copied from.

Read-only. The transcript is the harness's JSON-lines file of the session and stays on the owner's machine.
A copy of evidence/2026-11-27-phase-3-plan/owner-dialog-export.py as of main f214685; only this docstring's example
and the text of HEAD differ.
usage: owner-dialog-export.py <transcript.jsonl> <start of the question's timestamp>
    python3 owner-dialog-export.py <transcript.jsonl> 2026-11-29T20:14 > owner-dialog-2026-11-29.txt
"""
import hashlib
import json
import pathlib
import sys

HEAD = """The owner's three answers on the plan for item #118 (a CI job of its own for the conformance tests), 2026-11-29

What this is: the dialog the session put to the owner after it showed him the step plan for item #118, copied word
for word from the session's transcript by owner-dialog-export.py, which lies beside this file (the questions, the
options with their descriptions, and the answer line the harness returned). The transcript stays on the owner's
machine and is not in this repository; its file name and the two rows are named at the end, so the owner can run the
script on it again. Times are UTC, as the transcript records them.

What this is not: the owner's own hand. He chose an option in the session's dialog; this file is the session's copy of
what the harness recorded. A line of his own on the pull request would stand above it.
"""


def digest(line):
    return hashlib.sha256(line.rstrip("\n").encode("utf-8")).hexdigest()


def main(transcript, start):
    asked = None
    out = [HEAD]
    rows = []
    for line in open(transcript, encoding="utf-8"):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        content = (row.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            if (part.get("type") == "tool_use" and part.get("name") == "AskUserQuestion"
                    and str(row.get("timestamp", "")).startswith(start)):
                asked = part["id"]
                rows.append(("question", row.get("uuid"), digest(line)))
                out.append(f"Asked: {row['timestamp']}\n")
                for number, q in enumerate(part["input"]["questions"], 1):
                    out.append(f"Question {number} (shown under the label \"{q['header']}\"):\n{q['question']}\n")
                    for o in q["options"]:
                        out.append(f"  Option \"{o['label']}\": {o['description']}")
                    out.append("")
            if part.get("type") == "tool_result" and asked and part.get("tool_use_id") == asked:
                body = part.get("content")
                if isinstance(body, list):
                    body = "".join(p.get("text", "") for p in body if isinstance(p, dict))
                rows.append(("answer", row.get("uuid"), digest(line)))
                out.append(f"Answered: {row['timestamp']}\n")
                out.append(f"The answer line as the harness returned it:\n{body}\n")
                asked = None
    if len(rows) != 2:
        sys.exit(f"expected one question and one answer, found {len(rows)} rows")
    out.append(f"Copied from: {pathlib.Path(transcript).name} (the file is named by the session's id)")
    for what, uuid, sha in rows:
        out.append(f"  row of the {what}: uuid {uuid}, sha256 of its line without the newline {sha}")
    print("\n".join(out))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: owner-dialog-export.py <transcript.jsonl> <start of the question's timestamp>")
    main(sys.argv[1], sys.argv[2])
