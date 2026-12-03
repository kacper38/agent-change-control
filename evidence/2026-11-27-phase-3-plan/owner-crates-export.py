"""Print the owner's acceptance of the 25 vendored crates, word for word from a session's transcript: every question
asked under the label "25 crates", each option with its description, and the answer the harness recorded for that
question, with the rows it was copied from. The other questions of the same dialogs are left out.

Read-only, standard library only. The transcript is the harness's JSON-lines file of the session and stays on the
owner's machine.
usage: python3 owner-crates-export.py <transcript.jsonl> > owner-crates-2026-12-03.txt
"""
import hashlib
import json
import pathlib
import sys

LABEL = "25 crates"
HEAD = """The owner's acceptance of the 25 vendored crates of pull request #120, 2026-12-03

What this is: the two questions a session put to the owner under the label "25 crates" in its dialogs of
2026-12-03, and his answer to each, copied word for word from the session's transcript by owner-crates-export.py,
which lies beside this file. Each dialog held three more questions on other matters; they are left out, and so is
the answer line the harness returned, which names all four answers of a dialog: the answer below is the one the
harness recorded for this question (its structured answers), and the script checks that the answer line holds the
same pair. The transcript stays on the owner's machine and is not in this repository; its file name and the rows are
named at the end, so the owner can run the script on it again. Times are UTC, as the transcript records them.

What this is not: the owner's own hand. He chose an option in the session's dialog; this file is the session's copy of
what the harness recorded. His /approve of the pull request that commits this file stands above it.
"""


def digest(line):
    return hashlib.sha256(line.rstrip("\n").encode("utf-8")).hexdigest()


def main(transcript):
    out = [HEAD]
    rows = []
    asked = {}  # tool_use id -> the texts of its questions under LABEL
    unread = 0  # lines that are not JSON: counted and printed, so a row this script cannot read is not silent
    for line in open(transcript, encoding="utf-8"):
        try:
            row = json.loads(line)
        except ValueError:
            unread += 1
            continue
        content = (row.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use" and part.get("name") == "AskUserQuestion":
                ours = [q for q in part["input"]["questions"] if q.get("header") == LABEL]
                if not ours:
                    continue
                asked[part["id"]] = [q["question"] for q in ours]
                rows.append(("question", row.get("uuid"), digest(line)))
                out.append(f"Asked: {row['timestamp']}\n")
                for q in ours:
                    out.append(f"Question (shown under the label \"{q['header']}\"):\n{q['question']}\n")
                    for o in q["options"]:
                        out.append(f"  Option \"{o['label']}\": {o['description']}")
                    out.append("")
            if part.get("type") == "tool_result" and part.get("tool_use_id") in asked:
                body = part.get("content")
                if isinstance(body, list):
                    body = "".join(p.get("text", "") for p in body if isinstance(p, dict))
                body = body if isinstance(body, str) else ""  # no answer line: the check below then fails
                answers = (row.get("toolUseResult") or {}).get("answers") or {}
                rows.append(("answer", row.get("uuid"), digest(line)))
                out.append(f"Answered: {row['timestamp']}\n")
                for question in asked.pop(part["tool_use_id"]):
                    label = answers.get(question)
                    if label is None or f'"{question}"="{label}"' not in body:
                        sys.exit(f"no answer recorded for the question asked at row {rows[-2][1]}")
                    out.append(f"His answer: \"{label}\"\n")
    if asked or len(rows) != 4:
        sys.exit(f"expected two questions, each with its answer; found {len(rows)} rows, {len(asked)} unanswered")
    out.append(f"Copied from: {pathlib.Path(transcript).name} (the file is named by the session's id);"
               f" lines that are not JSON, skipped: {unread}")
    for what, uuid, sha in rows:
        out.append(f"  row of the {what}: uuid {uuid}, sha256 of its line without the newline {sha}")
    out.append(f"owner-crates-export.py sha256 {hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}")
    print("\n".join(out))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: owner-crates-export.py <transcript.jsonl>")
    main(sys.argv[1])
