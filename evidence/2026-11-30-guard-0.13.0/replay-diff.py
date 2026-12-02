"""The changed cells of two replay runs (0.12.3 against a head, each in the own boundary) compared, by cause; counts
only, no command text (the review of round 12: the run at `f594b4d` moved from 71 to 68 occurrences while its
per-rule counts moved far more). A cell's `call` in the log is cut at 2,000 characters, so a call whose cut text
does not name the App's token is looked up in full in the transcripts named, by the same cut.

usage: python3 replay-diff.py <earlier run's own.jsonl> <later run's own.jsonl> <transcript.jsonl> ...
"""
import collections
import json
import os
import sys

OLD, NEW, TRANSCRIPTS = sys.argv[1], sys.argv[2], sys.argv[3:]
TOKEN = "app_token.py token"


def cells(path):
    return collections.Counter(json.dumps(json.loads(line), sort_keys=True) for line in open(path))


def place(call):
    if "/.claude/worktrees/box/" in call:
        return "a file in the worktree `box`, removed since"
    if "/.claude/worktrees/host-identity/" in call:
        return "a file in the worktree `host-identity`, removed since"
    return "a relative path, the call's folder removed since"


full = {}
for t in TRANSCRIPTS:
    for line in open(t):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        for block in (entry.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Bash":
                cmd = str(block["input"].get("command", ""))
                full[json.dumps(cmd)[1:-1][:2000]] = cmd

old, new = cells(OLD), cells(NEW)
gone, added = old - new, new - old
print(f"earlier run: {sum(json.loads(k)['count'] * v for k, v in old.items())} occurrences; "
      f"later run: {sum(json.loads(k)['count'] * v for k, v in new.items())}")
print(f"cells only in the earlier run: {sum(gone.values())}")
for (rule, why), n in sorted(collections.Counter((json.loads(k)["rule"], place(json.loads(k)["call"]))
                                                for k in gone.elements()).items()):
    print(f"  {rule}: {n}, {why}")
print(f"cells only in the later run: {sum(added.values())}")
why = collections.Counter()
for k in added.elements():
    r = json.loads(k)
    if TOKEN in r["call"]:
        why[(r["rule"], r["branch"], "names `" + TOKEN + "` in the logged text")] += 1
    elif TOKEN in full.get(r["call"], ""):
        why[(r["rule"], r["branch"], "names `" + TOKEN + "` after the logged 2,000 characters")] += 1
    else:
        why[(r["rule"], r["branch"], "names no App token" + ("" if r["call"] in full else " (not in the transcripts)"))] += 1
for (rule, branch, w), n in sorted(why.items()):
    print(f"  {rule} on {branch}: {n}, {w}")
print("transcripts read:", ", ".join(os.path.basename(t) for t in TRANSCRIPTS))
