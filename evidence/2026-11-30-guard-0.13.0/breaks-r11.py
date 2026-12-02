"""Planted breaks of round 11: each one change to a copy of guard.py in the worktree, the rows of rounds 9 to 11 run,
the failed ids printed; the guard is restored from the kept copy after each. usage: breaks-r11.py <worktree> <copy>"""
import pathlib
import re
import subprocess
import sys

W, COPY = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
G = W / "tools/guard/guard.py"
GOOD = COPY.read_text()
BREAKS = {
    "placeholders-everywhere": ('    if path:\n        plain = _GH_PLACEHOLDER_RE.sub(r"\\1", path)\n        seg = [plain if t == path else t for t in seg]\n        line = line.replace(path, plain)\n',
                                '    seg = [_GH_PLACEHOLDER_RE.sub(r"\\1", t) for t in seg]\n    line = _GH_PLACEHOLDER_RE.sub(r"\\1", line)\n'),
    "no-path-passed": ("    words = _plain_words(seg, line, path)\n", "    words = _plain_words(seg, line)\n"),
    "no-line-replace": ("        line = line.replace(path, plain)\n", ""),
    "no-word-replace": ("        seg = [plain if t == path else t for t in seg]\n", ""),
}
K = "A2-new-49 or A2-new-50 or A2-new-51 or A3-new-50 or A3-new-51 or A1-new-51 or A5-kept-50 or A5-kept-51"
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
