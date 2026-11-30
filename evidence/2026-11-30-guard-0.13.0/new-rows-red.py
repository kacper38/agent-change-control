"""Exit 0 only when every test `-k new` selects in test_guard_0130.py failed and none passed or errored.

usage: python3 new-rows-red.py <worktree>
Runs `uv run --offline --no-project --with pytest --python 3.13 python -m pytest <file> -k new -rf -o addopts=
--rootdir <worktree>` and reads pytest's closing summary line; prints the failed and passed counts.
"""
import re
import subprocess
import sys


def main(argv: list) -> int:
    if len(argv) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    w = argv[0]
    cmd = ["uv", "run", "--offline", "--no-project", "--with", "pytest", "--python", "3.13", "python", "-m", "pytest",
           f"{w}/tools/guard/tests/test_guard_0130.py", "-k", "new", "-rf", "-o", "addopts=", "--rootdir", w]
    run = subprocess.run(cmd, capture_output=True, text=True)
    lines = [ln for ln in run.stdout.splitlines() if ln.strip()]
    summary = lines[-1] if lines else ""
    counts = {word: int(n) for n, word in re.findall(r"(\d+) (failed|passed|errors?|xfailed|xpassed|skipped)", summary)}
    failed = counts.get("failed", 0)
    passed = counts.get("passed", 0)
    errors = counts.get("error", 0) + counts.get("errors", 0)
    other = counts.get("xfailed", 0) + counts.get("xpassed", 0) + counts.get("skipped", 0)
    print(f"pytest exit {run.returncode}; summary: {summary}")
    print(f"failed {failed}, passed {passed}, errors {errors}, skipped/xfail/xpass {other}")
    ok = run.returncode == 1 and failed > 0 and passed == 0 and errors == 0 and other == 0
    print("every new row fails on this guard" if ok else "NOT every new row failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
