"""Search every entry of Claude Code 2.1.324 to 2.1.339 in an uncut CHANGELOG.md for an entry that could name the
change review 1 of pull request #174 found: a nested subagent's hook-blocked call left out of the run's
permission_denials. Second form, after review 3 of that pull request: an entry is a bullet at any indent with its
wrapped lines joined to it, and the tests are order-free word families, so plurals ("subagents", "agents") and
"denies" match. Third form, after review 4: only a level-2 heading ends a version (a "###" subheading
is counted and kept in its version), a version heading may carry text after the number, the bare words "result
message" are kept from the first form, and the counts per version, of subheadings and of joined wrapped lines are
printed. Prints the file's sha256, the count of entries searched, the tests, and every hit with its version.
Usage: python3 -I denial-search.py CHANGELOG.md"""
import hashlib
import re
import sys

path = sys.argv[1]
raw = open(path, "rb").read()
print(f"source sha256 {hashlib.sha256(raw).hexdigest()}, {len(raw)} bytes")
AGENT = r"sub-?agents?|nested|agents?\b|agent's"
REFUSAL = r"deni\w*|deny\w*|refus\w*|block\w*"
TESTS = {
    "the field or its words": [r"denial|denied list|result message"],
    "an agent word and a refusal word": [AGENT, REFUSAL],
    "a result word and a refusal word": [r"\bresults?\b", REFUSAL],
}
version, entries, subheads, wrapped = None, [], 0, 0
for line in raw.decode("utf-8").split("\n"):
    m = re.match(r"^## (\d+)\.(\d+)\.(\d+)\b", line)
    if m:
        version = tuple(int(x) for x in m.groups())
        continue
    if re.match(r"^#{1,2} ", line):
        version = None
        continue
    if version is None or not ((2, 1, 324) <= version <= (2, 1, 339)) or not line.strip():
        continue
    if line.startswith("#"):
        subheads += 1
        continue
    if re.match(r"^\s*[-*] ", line):
        entries.append([version, line.strip()[2:]])
    elif entries and entries[-1][0] == version:
        wrapped += 1
        entries[-1][1] += " " + line.strip()
print(f"entries searched in 2.1.324 to 2.1.339 (bullets at any indent, wrapped lines joined): {len(entries)}")
print(f"subheadings inside those versions: {subheads}; wrapped lines joined: {wrapped}")
counts = {}
for v, _ in entries:
    counts[v] = counts.get(v, 0) + 1
print("entries per version: " + ", ".join(f"{'.'.join(map(str, v))} {n}" for v, n in sorted(counts.items())))
for label, pats in TESTS.items():
    print(f"test ({label}): every one of {pats}")
hits = []
for v, text in entries:
    for label, pats in TESTS.items():
        if all(re.search(p, text, re.I) for p in pats):
            hits.append((".".join(map(str, v)), label, text))
            break
print(f"hits: {len(hits)}")
for v, label, text in hits:
    print(f"- {v} [{label}] {text}")
