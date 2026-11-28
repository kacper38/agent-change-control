#!/usr/bin/env python3
"""The planted breaks of the conformance tests, counted (item #116): for each row of BREAKS in
tools/guard/tests/conformance/test_conformance_breaks.py, how many of the cases run differ from the recorded answers.

  uv run --offline --no-project --with pytest python evidence/2026-11-27-conformance-runner/planted-breaks.py <checkout>

pytest is needed only because the test module and its conftest import it; nothing is run through pytest. The
script writes nothing into the checkout: every copy of the guard and every case root lies in a temporary folder.
The last row is no break: a copy that adds `build` to each log line must differ in no case.
"""
import contextlib
import importlib.util
import io
import pathlib
import re
import subprocess
import sys
import tempfile


def load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(checkout: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(checkout), *args], capture_output=True, text=True).stdout.strip()


def main(argv: list) -> int:
    checkout = pathlib.Path(argv[0]).resolve()
    folder = checkout / "tools" / "guard" / "tests" / "conformance"
    sys.path.insert(0, str(folder))
    conftest = load("conformance_conftest", folder / "conftest.py")
    breaks = load("conformance_breaks", folder / "test_conformance_breaks.py")
    runner = breaks.cr
    print("head", git(checkout, "rev-parse", "HEAD"))
    print("the conformance folder last changed in", git(checkout, "log", "-1", "--format=%H", "--", str(folder)))
    print("python", sys.version.split()[0])
    rows = [(what, old, new, only, 1) for what, old, new, only in breaks.BREAKS]
    rows.append(("no break: `build` added to each log line", breaks.GUARD_FIELD,
                 breaks.GUARD_FIELD + '        "build": "abc123",\n', ["knob:", "cli:post"], 0))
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
