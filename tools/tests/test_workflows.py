"""The workflows' own rules (item #107, criterion 7; Phase 2 plan step 2.2, part 4).

The pin of a required status to GitHub Actions (app 15368) accepts a status from any job of this repository, and
`ci` runs a pull request's own code. So the statuses of agent-approval-check.yml stand only while no other workflow
may post a status or a check: every `uses:` is pinned to a full commit SHA, no workflow names the trigger that runs
with the base's write token on a pull request's event, every workflow sets top-level `permissions:`, and only
agent-approval-check.yml grants `statuses` or `checks` write, at any level; none grants `write-all`. The workflows
are read as text, comments included, since the kit carries no YAML reader; a line the reader cannot place counts
against the workflow, never for it. Limit (plan section 12): a pull request that adds such a grant can change this
test in the same head."""
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
GATE = "agent-approval-check.yml"
_USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)")
_PINNED = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}")
_GRANT = re.compile(r"\b(statuses|checks)\s*:\s*write\b")
TARGET = "pull_request" + "_target"  # written apart, so this file does not name it either


def problems(folder: pathlib.Path) -> list:
    found = []
    files = sorted(folder.glob("*.yml")) + sorted(folder.glob("*.yaml"))
    for wf in files:
        text = wf.read_text()
        lines = text.splitlines()
        for n, ln in enumerate(lines, 1):
            m = _USES.match(ln)
            if m and not _PINNED.fullmatch(m.group(1)):
                found.append(f"{wf.name}:{n}: `uses: {m.group(1)}` is not pinned to a full commit SHA")
            elif re.search(r"\buses\s*:", ln) and not m:  # `statuses:` is no `uses:`
                found.append(f"{wf.name}:{n}: a `uses:` this reader cannot place")
            if _GRANT.search(ln) and wf.name != GATE:
                found.append(f"{wf.name}:{n}: grants {_GRANT.search(ln).group(1)} write")
            if "write-all" in ln:
                found.append(f"{wf.name}:{n}: grants write-all")
        if TARGET in text:
            found.append(f"{wf.name}: names {TARGET}")
        if not any(re.match(r"permissions:", ln) for ln in lines):
            found.append(f"{wf.name}: no top-level `permissions:`")
    return found


def test_the_workflows_keep_the_rules():
    assert sorted(p.name for p in WORKFLOWS.glob("*.yml")) and problems(WORKFLOWS) == []


@pytest.mark.parametrize("name, body, expect", [
    ("a.yml", "permissions:\n  contents: read\njobs:\n  x:\n    steps:\n      - uses: actions/checkout@v6\n",
     "not pinned"),
    ("a.yml", "permissions:\n  contents: read\njobs:\n  x:\n    steps:\n      - uses: actions/checkout@main\n",
     "not pinned"),
    ("a.yml", "permissions:\n  contents: read\njobs:\n  x:\n    steps:\n      - uses: actions/checkout@d23441a\n",
     "not pinned"),
    ("a.yml", "on:\n  " + TARGET + ":\npermissions: {}\n", "names"),
    ("a.yml", "on: push\njobs:\n  x:\n    permissions:\n      contents: read\n", "no top-level"),
    ("a.yml", "permissions:\n  statuses: write\n", "grants statuses write"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    permissions:\n      checks: write\n", "grants checks write"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    permissions: {statuses: write}\n", "grants statuses write"),
    ("a.yml", "permissions: write-all\n", "write-all"),
    ("a.yaml", "permissions:\n  statuses: write\n", "grants statuses write"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    steps:\n      - {uses: actions/checkout@v6}\n", "cannot place"),
])
def test_each_rule_catches_its_break(tmp_path, name, body, expect):
    (tmp_path / name).write_text(body)
    got = problems(tmp_path)
    assert any(expect in p for p in got), got


def test_only_the_gate_may_grant_statuses(tmp_path):
    (tmp_path / GATE).write_text("permissions: {}\njobs:\n  x:\n    permissions:\n      statuses: write\n")
    assert problems(tmp_path) == []


# agent-approval-check.yml itself
def gate() -> str:
    return (WORKFLOWS / GATE).read_text()


def test_the_gate_starts_only_from_the_default_branch_events():
    text = gate()
    on = text.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    triggers = re.findall(r"^  ([a-z_]+):", on, re.M)
    assert triggers == ["workflow_run", "issue_comment"]
    assert "workflows: [ci]" in on and "types: [completed]" in on


def test_the_gate_grants_nothing_at_the_top_and_checks_out_the_default_branch_only():
    text = gate()
    assert re.search(r"^permissions: \{\}$", text, re.M)
    assert text.count("uses: actions/checkout@") == text.count("ref: ${{ github.event.repository.default_branch }}")
    assert text.count("uses: actions/checkout@") == text.count("persist-credentials: false") == 2


def test_the_gate_puts_no_event_text_into_a_shell_line():
    runs = [ln for ln in gate().splitlines() if ln.strip().startswith("run:")]
    assert runs and not [ln for ln in runs if "${{" in ln]


def test_the_gate_runs_the_two_scripts_and_posts():
    text = gate()
    assert "python3 tools/guard/approval_check.py --post" in text
    assert "python3 tools/guard/decision_line.py --post" in text
