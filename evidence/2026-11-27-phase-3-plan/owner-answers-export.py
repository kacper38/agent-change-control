"""Print one exchange of a session with the owner, word for word from the session's transcript: the session's two
messages and the owner's two replies of 2026-11-29 on what an install ships in the shadow period, on the work machine
and on the network during a build, each with the row it was copied from.

Read-only. The transcript is the harness's JSON-lines file of the session and stays on the owner's machine. Two
stretches are left out at the owner's word and marked; this script names them by their place, not by their text.
usage: owner-answers-export.py <transcript.jsonl>
    python3 owner-answers-export.py <transcript.jsonl> > owner-answers-2026-11-29.txt
"""
import hashlib
import json
import pathlib
import sys

HEAD = """The owner's answers after the merge of the Phase 3 plan, 2026-11-29: what an install ships in the shadow
period, the work machine, and the network during a build

What this is: four rows of the session's transcript, copied word for word by owner-answers-export.py, which lies
beside this file. Row 1 is the session's message that put three decisions to the owner, row 2 his reply, row 3 the
session's message that explained the second and the third again, row 4 his reply. Rows of the transcript between
them (a note on another session, a status line) are not copied. The transcript stays on the owner's machine and is
not in this repository; its file name and the four rows are named at the end, so the owner can run the script on it
again. Times are UTC, as the transcript records them.

What is left out: one clause of the owner's first reply, about his workplace, and the session's quotation of that
clause in row 3. He asked for it in row 4 ("clause out"). Each place is marked in the text with the number of
characters left out. The digests at the end are of the whole rows as the transcript holds them, so the owner can
check them and a reader of this repository cannot.

What this is not: the owner's own hand. He typed his replies in the session; this file is the session's copy of
what the harness recorded. How the session reads his answers is in DECISIONS.md, in the block of 2026-11-27, and
where that block says "the session's reading" it is not his word.
"""

# The rows in order: uuid, who wrote the row, the row's type in the transcript.
ROWS = [
    ("21c721bc-5722-472e-bcc1-876f7bf2dbec", "the session", "assistant"),
    ("a387f6b3-04c8-48e3-8f07-0c33696b19be", "the owner", "user"),
    ("20bffe2d-2919-4cea-bb72-1d0a03bc8d72", "the session", "assistant"),
    ("c03a4dfc-921e-4c7a-a909-6be146e1d3ad", "the owner", "user"),
]
# uuid -> first character left out, first character kept again, the text just before, the text just after.
CUTS = {
    "a387f6b3-04c8-48e3-8f07-0c33696b19be": (130, 166, "rust, or C++", ". 3. I dont "),
    "20bffe2d-2919-4cea-bb72-1d0a03bc8d72": (2725, 2759, 'y includes "', '". Tell me i'),
}


def digest(line):
    return hashlib.sha256(line.rstrip("\n").encode("utf-8")).hexdigest()


def text_of(row, kind):
    """The text of a row: a message the owner typed, or one message of the session. Any other row ends the run."""
    uuid = row.get("uuid")
    if row.get("type") != kind:
        sys.exit(f"row {uuid}: its type is {row.get('type')!r}, expected {kind!r}")
    content = (row.get("message") or {}).get("content")
    if kind == "user":
        if not isinstance(content, str):
            sys.exit(f"row {uuid}: not a message the owner typed (a tool result or a list of parts)")
        return content
    kinds = [part.get("type") for part in content if isinstance(part, dict)]
    if kinds != ["text"]:
        sys.exit(f"row {uuid}: expected one text part, found {kinds}")
    return content[0]["text"]


def main(transcript):
    wanted = {uuid for uuid, _, _ in ROWS}
    found = {}
    for line in open(transcript, encoding="utf-8"):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        uuid = row.get("uuid")
        if uuid not in wanted:
            continue
        if uuid in found and found[uuid][1] != digest(line):
            sys.exit(f"row {uuid}: in the transcript twice, with two texts")
        found[uuid] = (row, digest(line))
    out, tail = [HEAD], []
    for number, (uuid, who, kind) in enumerate(ROWS, 1):
        if uuid not in found:
            sys.exit(f"row {uuid} is not in this transcript")
        row, sha = found[uuid]
        text = text_of(row, kind)
        if uuid in CUTS:
            start, end, before, after = CUTS[uuid]
            if not (text[:start].endswith(before) and text[end:].startswith(after)):
                sys.exit(f"row {uuid}: the stretch to leave out is not where it was")
            text = f"{text[:start]}[{end - start} characters left out at the owner's word]{text[end:]}"
        out.append(f"===== {number}. {who}, {row['timestamp']} =====\n\n{text}\n")
        tail.append(f"  row {number} ({who}): uuid {uuid}, sha256 of its line without the newline {sha}")
    out.append(f"Copied from: {pathlib.Path(transcript).name} (the file is named by the session's id)")
    print("\n".join(out + tail))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: owner-answers-export.py <transcript.jsonl>")
    main(sys.argv[1])
