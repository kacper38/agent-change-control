"""Planted breaks of round 12: each one change to a copy of guard.py in the worktree, the merge rows run, the failed
ids printed; the guard is restored from the kept copy after each. usage: breaks-r12.py <worktree> <copy>"""
import pathlib
import re
import subprocess
import sys

W, COPY = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
G = W / "tools/guard/guard.py"
GOOD = COPY.read_text()
CALL = "_merge_paths_failed(cwd, _merge_form(ev)[1], main.strip(), root=project)"


def without(mark: str) -> str:
    """The host's call with the failures that name `mark` read as no failure."""
    return f'(lambda f: f if f and "{mark}" not in f else None)({CALL})'


BREAKS = {
    "no-path-check": (f"        if main is None or {CALL}:\n            return decision\n", ""),
    "default-root": (CALL, CALL.replace(", root=project", "")),
    "unheld-head-passes": (CALL, without("cannot find")),
    "deleted-test-passes": (CALL, without("deletes the test file")),
    "guarded-path-passes": (CALL, without("which is")),
    "two-dot-diff": ('    base = git_out("merge-base", judge, sha)\n', '    base = judge + "\\n"\n'),
}
try:
    for name, (old, new) in BREAKS.items():
        assert GOOD.count(old) == 1, (name, GOOD.count(old))
        G.write_text(GOOD.replace(old, new))
        r = subprocess.run(["uv", "run", "--offline", "--no-project", "--with", "pytest", "--python", "3.13", "python",
                            "-m", "pytest", "tools/guard/tests/test_guard_0130.py", "-o", "addopts=", "--rootdir",
                            str(W), "-q", "-p", "no:cacheprovider", "-k", "merge"], cwd=W, capture_output=True,
                           text=True)
        ids = sorted(set(re.findall(r"\[(M\d-(?:new|kept)-\d+)", r.stdout)), key=lambda s: int(s.rsplit("-", 1)[1]))
        print(f"{name}: {r.stdout.strip().splitlines()[-1]}")
        print("   rows red:", " ".join(ids) or "NONE")
finally:
    G.write_text(GOOD)
