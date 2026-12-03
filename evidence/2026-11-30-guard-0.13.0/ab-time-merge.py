"""Interleaved timing of `hook pre` on the host's exact-head merge under `approval: required` (the review of round 12:
the Cost clause's figures were from `0f1eb21`). In the clone guard-probe-round-12.py builds (origin/main with the key
on top of this repository's main), for each guard: the merge of a docs-only head (silent at round 11 and 12), the
merge of an unmerged guard change (silent at round 11, an ask at round 12) and a plain `git status --short`.

usage: python3 ab-time-merge.py <clone> <docs head> <guard head> <scratch dir> <runs> <name>=<guard.py> ...
(the two heads as guard-probe-round-12-f594b4d.txt names them; they are detached commits of the clone)
"""
import json
import os
import statistics
import subprocess
import sys
import time

C, DOCS, GUARD, D, N = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
GUARDS = [a.split("=", 1) for a in sys.argv[6:]]

for h in (DOCS, GUARD):  # a head the clone does not hold would time another path
    subprocess.run(["git", "-C", C, "cat-file", "-e", h + "^{commit}"], check=True)


calls = {"merge, docs-only head": f"gh pr merge 1 --merge --match-head-commit {DOCS}",
         "merge, guard change": f"gh pr merge 1 --merge --match-head-commit {GUARD}",
         "plain command": "git status --short"}
env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "GH_REPO"}
env.update(CLAUDE_PROJECT_DIR=C, KZ_TELEMETRY_DIR=os.path.join(D, "tel"))
times = {(g, c): [] for g, _ in GUARDS for c in calls}
for _ in range(N):
    for g, path in GUARDS:
        for c, cmd in calls.items():
            ev = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": C, "session_id": "time",
                             "tool_input": {"command": cmd}})
            t = time.perf_counter()
            subprocess.run([sys.executable, path, "hook", "pre"], input=ev, capture_output=True, text=True, env=env,
                           cwd=C)
            times[(g, c)].append(time.perf_counter() - t)
for c in calls:
    for g, _ in GUARDS:
        v = times[(g, c)]
        print(f"{c:>22} | {g:>8}: median {statistics.median(v) * 1000:.0f} ms, max {max(v) * 1000:.0f} ms, {len(v)} runs")
