#!/usr/bin/env python3
"""The planted breaks of the conformance tests, counted (item #116): for each row of BREAKS in
tools/guard/tests/conformance/test_conformance_breaks.py, how many of the cases run differ from the recorded answers.

  uv run --offline --no-project --with pytest python evidence/2026-11-27-conformance-runner/planted-breaks.py <checkout>

pytest is needed only because the test module and its conftest import it; nothing is run through pytest. The
script writes nothing into the checkout: every copy of the guard and every case root lies in a temporary folder,
and bytecode writing is switched off before the test modules are loaded.
The last row is no break: a copy that adds `build` to each log line must differ in no case. It is the row of the
test named in NO_BREAK_TEST, and the script stops when that test no longer holds the same text and the same cases.
The first lines of the output say what was counted: the commit, the last commit that changed tools/guard (the guard
and its tests), whether that folder holds a change that is not committed, and the hash of this script.
"""
import contextlib
import hashlib
import importlib.util
import inspect
import io
import json
import pathlib
import re
import subprocess
import sys
import tempfile

NO_BREAK_TEST = "test_a_build_member_in_a_log_line_is_no_difference"
NO_BREAK_TEXT = '        "build": "abc123",\n'
NO_BREAK_ONLY = ["knob:", "cli:post"]


def load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(checkout: pathlib.Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def main(argv: list) -> int:
    sys.dont_write_bytecode = True
    checkout = pathlib.Path(argv[0]).resolve()
    folder = checkout / "tools" / "guard" / "tests" / "conformance"
    sys.path.insert(0, str(folder))
    conftest = load("conformance_conftest", folder / "conftest.py")
    breaks = load("conformance_breaks", folder / "test_conformance_breaks.py")
    runner = breaks.cr
    source = inspect.getsource(getattr(breaks, NO_BREAK_TEST))
    if repr(NO_BREAK_TEXT) not in source or f"only = {json.dumps(NO_BREAK_ONLY)}" not in source:
        sys.exit(f"{NO_BREAK_TEST} no longer holds the text and the cases of the last row")
    print("head", git(checkout, "rev-parse", "HEAD"))
    print("tools/guard last changed in", git(checkout, "log", "-1", "--format=%H", "--", "tools/guard"))
    print("changes under tools/guard that are not committed:",
          git(checkout, "status", "--porcelain", "--", "tools/guard") or "none")
    print("this script, sha256", hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest())
    print("python", sys.version.split()[0])
    rows = [(what, old, new, only, 1) for what, old, new, only in breaks.BREAKS]
    rows.append(("no break: `build` added to each log line", breaks.GUARD_FIELD,
                 breaks.GUARD_FIELD + NO_BREAK_TEXT, NO_BREAK_ONLY, 0))
    bad = 0
    with tempfile.TemporaryDirectory(prefix="planted-") as tmp:
        for n, (what, old, new, only, expected) in enumerate(rows):
            guard = conftest._copy(pathlib.Path(tmp) / f"copy-{n}", old, new)
            args = ["run", "--guard", guard, "--root", str(pathlib.Path(tmp) / f"root-{n}")]
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = runner.main(args + [a for prefix in only for a in ("--only", prefix)])
            total, differ = re.search(r"(\d+) cases, (\d+) differ", out.getvalue()).groups()
            bad += code != expected
            print(f"{what}: {differ} of {total} differ, exit {code} (expected {expected}) | "
                  f"cases run: {' '.join(only)}")
    print(f"{len(rows)} rows, {bad} with another exit code than expected")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
