"""Planted breaks of round 9: each one change to a copy of guard.py in the worktree, the round 8 and 9 A rows run,
the failed ids printed; the guard is restored from the kept copy after each. usage: breaks-r9.py <worktree> <copy>"""
import pathlib
import re
import subprocess
import sys

W, COPY = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
G = W / "tools/guard/guard.py"
GOOD = COPY.read_text()
BREAKS = {
    "no-comment-branch": ('(c in "#=" and (i == 0', '(c == "=" and (i == 0'),
    "no-heredoc-test": ('    if "<<" in line.replace("<<<", ""):\n        return True\n', ""),
    "no-tilde": ('_BUILT = "$`{*?[~("', '_BUILT = "$`{*?[("'),
    "no-paren": ('_BUILT = "$`{*?[~("', '_BUILT = "$`{*?[~"'),
    "no-equals-start": ('return word[:1] == "=" or any(', 'return any('),
    "no-equals-line": ('(c in "#=" and (i == 0', '(c == "#" and (i == 0'),
    "no-short-groups": ('        out.append((letter, "true"))\n    return out\n', '        return []\n    return out\n'),
    "no-short-equals": ('        if len(rest) > 1 and rest[0] == "=":\n            return out + [(letter, rest[1:])]\n', ""),
    "review-unread-silent": ('        if words is None:\n            return "ask", READER_MSG', '        if False:\n            return "ask", READER_MSG'),
    "api-review-unread-silent": ('return ("ask", READER_MSG.format(rule="tracker-guard", what=f"`gh api {path}` {_REVIEW_ASK_SAYS}")) if review', 'return None if review'),
    "words-body-only": ('    if not any(_built(t) for t in seg):\n        return list(seg)\n', '    if True:\n        return list(seg)\n'),
    "path-finder-old": (' or any(v is None for _l, v in _short_opts(t, None, _GH_API_SHORT_VALUED)):', ':'),
    "graphql-old": ('if a.startswith("query=")]', 'if a.startswith("query=") and t[:2] in ("-f", "-F", "--")]'),
    "review-false-ignored": ('and t[10:] not in _FALSE_WORDS', 'and True'),
}
K = ("A2-new-451 or A2-new-452 or A1-new-46 or A2-new-46 or A2-new-47 or A3-new-48 or A3-new-49 or A2-new-494 or "
     "A4-new-495 or A5-kept-48 or A5-kept-49")
try:
    for name, (old, new) in BREAKS.items():
        assert GOOD.count(old) == 1, (name, GOOD.count(old))
        G.write_text(GOOD.replace(old, new))
        r = subprocess.run(["uv", "run", "--offline", "--no-project", "--with", "pytest", "--python", "3.13", "python",
                            "-m", "pytest", "tools/guard/tests/test_guard_0130.py", "-o", "addopts=", "--rootdir",
                            str(W), "-q", "-p", "no:cacheprovider", "-k", K], cwd=W, capture_output=True, text=True)
        ids = sorted(set(re.findall(r"\[(A\d-(?:new|kept)-\d+)", r.stdout)))
        print(f"{name}: {r.stdout.strip().splitlines()[-1]}")
        print("   rows red:", " ".join(ids) or "NONE")
finally:
    G.write_text(GOOD)
