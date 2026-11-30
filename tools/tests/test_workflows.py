"""The test jobs of `.github/workflows/ci.yml` leave folders to other jobs (tracker item #118). Every folder the job
`test` gives pytest as `--ignore` is the whole pytest run of exactly one other job, on the same Pythons; no job that
runs pytest has an `if:` or `continue-on-error`; and the job `ci` runs always and exits 1 unless that job succeeded.
So the jobs together run what one full `pytest` runs, in the forms this test reads. It reads the workflow's text,
not what pytest does: an environment variable that reaches pytest or a changed conftest is left to review, and so is
`ci`'s own step: an `if:` or `continue-on-error` on it, `if: always()` moved onto it, or an `exit 0` before its check
(second review of item #118)."""
import pathlib
import re
import shlex

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CI = ROOT / ".github/workflows/ci.yml"
PYTEST = "python -m pytest"


def jobs(text: str) -> dict:
    """{job: {pytest, unread, python, needs, lines}} of a workflow's text, read by indentation as
    `test_rules_table.ci_jobs` reads it: CI installs no YAML reader. `pytest` holds the arguments of each one-line
    `run: python -m pytest ...` step; `unread` every other line that names pytest, apart from comments and installs."""
    out, job, in_jobs = {}, None, False
    for line in text.splitlines():
        if re.match(r"\S", line):
            in_jobs, job = line.startswith("jobs:"), None
            continue
        m = re.match(r"  ([A-Za-z0-9_-]+):\s*$", line)
        if in_jobs and m:
            job = out.setdefault(m.group(1), {"pytest": [], "unread": [], "python": None, "needs": [], "lines": []})
            continue
        if job is None:
            continue
        s = line.strip()
        job["lines"].append(s)
        run = re.fullmatch(r"(?:- )?run: (.*)", s)
        if run and run.group(1).startswith(PYTEST + " "):
            job["pytest"].append(shlex.split(run.group(1))[len(PYTEST.split()):])
        elif "pytest" in s and not s.startswith("#") and "pip install" not in s:
            job["unread"].append(s)
        elif s.startswith("python:"):
            job["python"] = s.partition(":")[2].strip()
        elif s.startswith("needs:"):
            job["needs"] = [n.strip() for n in s.partition(":")[2].strip(" []").split(",") if n.strip()]
    return out


def split_problems(text: str) -> list:
    """What is wrong with how the jobs of a workflow share one pytest run; [] when nothing is."""
    js = jobs(text)
    problems = [f"`{name}` names pytest in a line this test cannot read: {s}"
                for name, j in js.items() for s in j["unread"]]
    test = js.get("test")
    if not test or len(test["pytest"]) != 1:
        return problems + ["the job `test` must run pytest exactly once"]
    ignored = []
    for arg in test["pytest"][0]:
        if arg.startswith("--ignore="):
            ignored.append(arg[len("--ignore="):])
        else:
            problems.append(f"`test` gives pytest {arg!r}; this test reads only --ignore=<folder>")
    runs = {}  # folder -> the other jobs that run it
    for name, j in js.items():
        for args in j["pytest"] if name != "test" else []:
            for arg in args:
                if arg.startswith("-"):
                    problems.append(f"`{name}` gives pytest {arg!r}; this test reads only folders")
                else:
                    runs.setdefault(arg, []).append(name)
    for folder in ignored:
        if not (ROOT / folder).is_dir():
            problems.append(f"`test` ignores {folder}, which is no folder")
        if len(runs.get(folder, [])) != 1:
            problems.append(f"`test` ignores {folder}, and {len(runs.get(folder, []))} other jobs run it, not 1")
    for name in sorted({"test", *(n for names in runs.values() for n in names)}):
        problems += [f"`{name}` runs pytest and has `{s}`" for s in js[name]["lines"]
                     if re.match(r"(?:- )?(?:if|continue-on-error):", s)]
    ci = js.get("ci", {"needs": [], "lines": []})
    if "if: always()" not in ci["lines"]:
        problems.append("`ci` does not run always: a failed job it needs would skip it, and a skipped check passes")
    top, depth = [], 0  # the lines of ci's script outside any shell `if`
    for s in ci["lines"]:
        depth += s.startswith("if ") - (s == "fi")
        if depth == 0 and s != "fi":
            top.append(s)
    for folder, names in runs.items():
        if folder not in ignored:
            problems.append(f"{', '.join(names)} runs {folder}, which `test` runs too")
        for name in names:
            if js[name]["python"] != test["python"]:
                problems.append(f"`{name}` runs on {js[name]['python']}, `test` on {test['python']}")
            if name not in ci["needs"]:
                problems.append(f"`ci` does not need `{name}`")
            result = ": ${{ needs." + name + ".result }}"  # the env line that hands the job's result to the script
            var = next((s[:-len(result)] for s in ci["lines"] if s.endswith(result)), None)
            if not var or not any(s.startswith(f'[ "${var}" = "success" ] || ') and s.endswith("exit 1; }")
                                  for s in top):
                problems.append(f"`ci` does not fail when `{name}` did not succeed")
    return problems


def test_the_jobs_share_one_full_run():
    assert split_problems(CI.read_text(encoding="utf-8")) == []


# each break replaces a text that stands exactly once in ci.yml, and must give a problem that holds `says`
BREAKS = [
    ("no conformance run", "      - run: python -m pytest tools/guard/tests/conformance\n", "", "0 other jobs"),
    ("a second folder ignored", "--ignore=tools/guard/tests/conformance",
     "--ignore=tools/guard/tests/conformance --ignore=tools/tracker", "ignores tools/tracker"),
    ("a misspelled folder ignored", "--ignore=tools/guard/tests/conformance", "--ignore=tools/guard/test/conformance",
     "which is no folder"),
    ("a selection in test", "python -m pytest --ignore=", "python -m pytest -k slow --ignore=", "'-k'"),
    ("a folder run twice", "pytest tools/guard/tests/conformance\n", "pytest tools/guard/tests/conformance tools/rs\n",
     "runs tools/rs, which `test` runs too"),
    ("an option in the other job", "pytest tools/guard/tests/conformance\n",
     "pytest -x tools/guard/tests/conformance\n", "'-x'"),
    ("a pytest call in a block", "      - run: python -m pytest tools/guard/tests/conformance\n",
     "      - run: |\n          python -m pytest tools/guard/tests/conformance\n", "cannot read"),
    ("one Python fewer", 'timeout-minutes: 20\n    strategy:\n      fail-fast: false\n      matrix:\n'
     '        python: ["3.9", "3.13"]', 'timeout-minutes: 20\n    strategy:\n      fail-fast: false\n      matrix:\n'
     '        python: ["3.13"]', '`conformance` runs on ["3.13"]'),
    ("not needed by ci", "needs: [test, conformance, commit-msg, guards]", "needs: [test, commit-msg, guards]",
     "does not need `conformance`"),
    ("its result not read", "CONFORMANCE: ${{ needs.conformance.result }}", "CONFORMANCE: success",
     "does not fail when `conformance`"),
    ("its failure let through", '[ "$CONFORMANCE" = "success" ] || { echo "conformance did not succeed"; exit 1; }',
     "true", "does not fail when `conformance`"),
    ("its step skipped", "      - run: python -m pytest tools/guard/tests/conformance\n",
     "      - if: false\n        run: python -m pytest tools/guard/tests/conformance\n", "has `- if: false`"),
    ("its failure allowed", "    timeout-minutes: 20\n", "    timeout-minutes: 20\n    continue-on-error: true\n",
     "has `continue-on-error: true`"),
    ("ci not run always", "    if: always()\n", "", "does not run always"),
    ("its check exits 0", '{ echo "conformance did not succeed"; exit 1; }', '{ echo "conformance did not succeed"; }',
     "does not fail when `conformance`"),
    ("its check only on pull requests",
     '          [ "$CONFORMANCE" = "success" ] || { echo "conformance did not succeed"; exit 1; }\n'
     '          [ "$GUARDS" = "success" ] || { echo "guards did not succeed"; exit 1; }\n'
     '          if [ "$EVENT" = "pull_request" ]; then\n',
     '          [ "$GUARDS" = "success" ] || { echo "guards did not succeed"; exit 1; }\n'
     '          if [ "$EVENT" = "pull_request" ]; then\n'
     '            [ "$CONFORMANCE" = "success" ] || { echo "conformance did not succeed"; exit 1; }\n',
     "does not fail when `conformance`"),
]


@pytest.mark.parametrize("what, old, new, says", BREAKS, ids=[b[0] for b in BREAKS])
def test_a_broken_split_is_named(what, old, new, says):
    text = CI.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"must stand exactly once in ci.yml: {old!r}"
    problems = split_problems(text.replace(old, new))
    assert any(says in p for p in problems), problems
