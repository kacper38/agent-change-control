"""The workflows' own rules (item #107, criterion 7; Phase 2 plan step 2.2, part 4).

The pin of a required status to GitHub Actions (app 15368) accepts a status from any job of this repository, and
`ci` runs a pull request's own code. So the statuses of agent-approval-check.yml stand only while no other workflow
may post a status or a check: every `uses:` is pinned to a full commit SHA, no workflow names the trigger that runs
with the base's write token on a pull request's event, every workflow sets top-level `permissions:`, and only
agent-approval-check.yml grants `statuses` or `checks` write, at any level; none grants `write-all`. The workflows
are read as text, comments included, since the kit carries no YAML reader; a line the reader cannot place counts
against the workflow, never for it. Limit (plan section 12): a pull request that adds such a grant can change this
test in the same head."""
import json
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
GATE = "agent-approval-check.yml"
_USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)")
_PINNED = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}")
_GRANT = re.compile(r"""\b(statuses|checks)\s*:\s*['"]?write\b""")
_BARE_KEY = re.compile(r"^\s*(statuses|checks)\s*:\s*(#.*)?$")  # its value on another line
TARGET = "pull_request" + "_target"  # written apart, so this file does not name it either
# Review 1 of #107: a required context pinned to GitHub Actions is met by a check run of that name too, and every
# job reports one under its name, with no grant at all. So a job id or `name:` equal to a required context stands
# only in the workflow that owns the context.
OWNER = {"ci": "ci.yml", "agent-approval-check": GATE, "decision-line": GATE}


def _named(ln: str, context: str) -> bool:
    """A job id `context:` or a `name:` whose value is the context, as written or inside an expression."""
    s = ln.strip()
    if s in (f"{context}:", f"'{context}':", f'"{context}":'):
        return True
    m = re.match(r"(?:-\s+)?name\s*:\s*(.*?)\s*(#.*)?$", s)
    return bool(m) and (m.group(1).strip("'\"") == context or ("${{" in m.group(1) and context in m.group(1)))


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
            if _BARE_KEY.match(ln):
                found.append(f"{wf.name}:{n}: a `{_BARE_KEY.match(ln).group(1)}:` grant this reader cannot place")
            if "write-all" in ln:
                found.append(f"{wf.name}:{n}: grants write-all")
            for context, owner in OWNER.items():
                if wf.name != owner and _named(ln, context):
                    found.append(f"{wf.name}:{n}: a job named like the required context {context}")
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
    # review 1 of #107
    ("a.yml", "permissions:\n  statuses: \"write\"\n", "grants statuses write"),
    ("a.yml", "permissions:\n  checks: 'write'\n", "grants checks write"),
    ("a.yml", "permissions:\n  statuses:\n    write\n", "cannot place"),
    ("a.yml", "on: pull_request\npermissions: {}\njobs:\n  agent-approval-check:\n    runs-on: x\n",
     "required context agent-approval-check"),
    ("a.yml", "on: pull_request\npermissions: {}\njobs:\n  x:\n    name: decision-line\n",
     "required context decision-line"),
    ("a.yml", "on: pull_request\npermissions: {}\njobs:\n  x:\n    name: 'ci'\n", "required context ci"),
    ("a.yml", "on: pull_request\npermissions: {}\njobs:\n  x:\n    name: ${{ 'agent-approval-check' }}\n",
     "required context agent-approval-check"),
    ("ci.yml", "on: pull_request\npermissions: {}\njobs:\n  decision-line:\n    runs-on: x\n",
     "required context decision-line"),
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


def test_the_owners_may_name_their_contexts():
    assert problems(WORKFLOWS) == [] and "\n  ci:\n" in (WORKFLOWS / "ci.yml").read_text()


def test_the_required_contexts_are_the_ruleset_files():
    rules = json.loads((ROOT / ".github/rulesets/main.json").read_text())["rules"]
    checks = next(r for r in rules if r["type"] == "required_status_checks")["parameters"]["required_status_checks"]
    assert sorted(c["context"] for c in checks) == sorted(OWNER)


def test_the_gate_puts_no_event_text_into_a_shell_line():
    """An expression stands only as the value of the four keys that need one, so none sits in a `run:` line or in
    the lines of a `run: |` block (review 1 of #107)."""
    lines = [ln.strip() for ln in gate().splitlines() if "${{" in ln]
    assert lines and all(ln.split(":", 1)[0] in ("group", "ref", "GH_TOKEN", "PR_NUMBER") for ln in lines), lines


def test_the_gate_runs_the_two_scripts_and_posts():
    text = gate()
    assert "python3 tools/guard/approval_check.py --post" in text
    assert "python3 tools/guard/decision_line.py --post" in text
