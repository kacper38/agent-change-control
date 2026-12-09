"""Search every entry of Claude Code 2.1.324 to 2.1.339 in an uncut CHANGELOG.md (no keyword filter first) for an
entry that could name the change review 1 of pull request #174 found: a nested subagent's hook-blocked call left out
of the run's permission_denials. Prints the file's sha256, the count of entries searched, the patterns, and every hit
with its version. Usage: python3 -I denial_search.py CHANGELOG.md"""
import hashlib
import re
import sys

path = sys.argv[1]
raw = open(path, "rb").read()
text = raw.decode("utf-8")
print(f"source sha256 {hashlib.sha256(raw).hexdigest()}, {len(raw)} bytes")
PATTERNS = {
    "the field or its words": r"permission[_ ]denials|denials|denied list|denial list",
    "a result message or its fields": r"result message|\bresult\b.*\b(denied|denial|refus)",
    "a subagent or agent call that a hook or rule refused": r"(subagent|sub-agent|nested|agent)\b.*\b(denied|denial|deny|refus|block)",
    "a hook or rule refusal inside an agent": r"(denied|denial|deny|refus|block)\w*\b.*\b(subagent|sub-agent|nested agent|agent's)",
}
version, entries, hits = None, 0, []
for line in text.split("\n"):
    m = re.match(r"^## (\d+)\.(\d+)\.(\d+)\s*$", line)
    if m:
        version = tuple(int(x) for x in m.groups())
        continue
    if version is None or not ((2, 1, 324) <= version <= (2, 1, 339)) or not line.startswith("- "):
        continue
    entries += 1
    for label, pat in PATTERNS.items():
        if re.search(pat, line, re.I):
            hits.append((".".join(map(str, version)), label, line[2:]))
            break
print(f"entries searched in 2.1.324 to 2.1.339: {entries}")
for label, pat in PATTERNS.items():
    print(f"pattern ({label}): {pat}")
print(f"hits: {len(hits)}")
for v, label, entry in hits:
    print(f"- {v} [{label}] {entry}")
