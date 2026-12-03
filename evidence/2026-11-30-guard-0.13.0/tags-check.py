"""The rows' new and kept tags against 0.12.3 (item #109, round 6).

usage: python3 tags-check.py <pytest -rA lines>
The input is `pytest tools/guard/tests/test_guard_0130.py -q -p no:randomly -rA` run in a detached worktree of the
head with tools/guard/guard.py replaced by 0.12.3's (`git show f214685:tools/guard/guard.py`), cut to the lines that
start PASSED, FAILED or ERROR. A `kept` row must pass there and a `new` row must fail (round 7: FAILED, an
ERROR counts as neither).
"""
import collections
import re
import sys

ok, bad, untagged, errors = collections.Counter(), [], [], []
for line in open(sys.argv[1]).read().splitlines():
    status, test = line.split(" ", 1)
    m = re.search(r"\[[A-Z]\d+-(new|kept)-", test)
    if status == "ERROR":
        errors.append(line)
    elif not m:
        untagged.append(line)
    elif {"kept": "PASSED", "new": "FAILED"}[m.group(1)] == status:
        ok[m.group(1)] += 1
    else:
        bad.append(line)
print(f"tests: {sum(ok.values()) + len(bad) + len(untagged) + len(errors)}")
print(f"kept rows that pass on 0.12.3: {ok['kept']}; new rows that fail there: {ok['new']}")
print(f"rows against their tag: {len(bad)}; errors: {len(errors)}")
for line in bad + errors + ["untagged:"] + untagged:
    print(" ", line)
