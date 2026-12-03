"""Print one message the owner typed in a session, word for word from the session's transcript, with the row it was
copied from. Read-only; the transcript is the harness's JSON-lines file and stays on the owner's machine.
usage: owner-word-export.py <transcript.jsonl> <row number, counted from 1>
    python3 owner-word-export.py <transcript.jsonl> 1179 > owner-word-2026-11-30.txt
"""
import hashlib
import json
import pathlib
import sys

HEAD = """The owner's word on pull request #124 (item #118), 2026-11-30

What this is: a message the owner typed in the session that built item #118, after its report that the pull request
was ready, copied word for word from the session's transcript by owner-word-export.py, which lies beside this file.
The transcript stays on the owner's machine and is not in this repository; its file name and the row are named at the
end, so the owner can run the script on it again. The time is UTC, as the transcript records it.
"""

path, number = pathlib.Path(sys.argv[1]), int(sys.argv[2])
line = path.read_text(encoding="utf-8").split("\n")[number - 1]
row = json.loads(line)
content = (row.get("message") or {}).get("content")
# rows the harness writes as the user's (a command's caveat or expansion, a compaction summary) are no typed message
if (row.get("type") != "user" or row.get("userType") != "external" or row.get("isMeta")
        or row.get("isCompactSummary") or not isinstance(content, str)):
    sys.exit(f"refused: row {number} is no message the owner typed")
print(HEAD)
print(f"Typed: {row['timestamp']}")
print(f"Text: {content}")
print()
print(f"Copied from: {path.name}, row {number}, sha256 of the row {hashlib.sha256(line.encode('utf-8')).hexdigest()}")
print(f"owner-word-export.py sha256 {hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}")
