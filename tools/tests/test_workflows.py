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
_KEY = r"""(?:^|[\s{,])['"]?"""  # a mapping key starts a line or follows a space, `{` or `,`; it may be quoted
# A `statuses` or `checks` key anywhere, its value read as written: only `read` or `none` passes outside the gate;
# `write`, a value on the next line, an anchor or anything else counts against the workflow (reviews 1 and 2).
_PERM = re.compile(_KEY + r"""(statuses|checks)['"]?\s*:\s*['"]?([A-Za-z-]*)""")
TARGET = "pull_request" + "_target"  # written apart, so this file does not name it either
# Review 1 of #107: a required context pinned to GitHub Actions is met by a check run of that name too, and every
# job reports one under its id or `name:`, with no grant at all. So outside the workflow that owns a context, no key
# is spelled like it, and no `name:` can come out as it (review 2: as a literal, or an expression whose literal
# start does not already rule it out; a name the reader cannot read as one line counts against the workflow).
OWNER = {"ci": "ci.yml", "agent-approval-check": GATE, "decision-line": GATE}
_NAME = re.compile(_KEY + r"""name['"]?\s*:(.*)$""")


def _name_problem(ln: str, foreign: list) -> str:
    """Why a `name:` on this line could come out as one of the `foreign` contexts, or ""."""
    m = _NAME.search(ln)
    if not m:
        return ""
    value = re.split(r"\s#", m.group(1), maxsplit=1)[0].strip()
    if re.search(r"\{[^}]*\bname['\"]?\s*:", ln) or not value or value[0] in ">|&*!":
        return "a `name:` this reader cannot read as one literal line"
    value = value.strip("'\"")
    if "${{" in value:
        start = value.split("${{", 1)[0]
        hits = [c for c in foreign if c.startswith(start)]
        return f"a `name:` expression that may come out as a required context ({', '.join(hits)})" if hits else ""
    return f"a job named like the required context {value}" if value in foreign else ""


# Reviews 3 and 4 of #107: YAML spells a key or a value without its letters on the line through a double-quoted
# escape (`"\x63i"`, a line ended by `\`), an explicit key (`? ci`, in a block or a flow) or an alias (`*c`). Each
# counts against the workflow. Every rule reads every line, shell text included: this reader is a text tripwire,
# not a YAML parser, and cannot tell a `run: |` block's text from YAML by its text alone (review 4).
_EXPLICIT_KEY = re.compile(r"(?:^|[\s{,\[])\?(\s|$)")
_ESCAPED = re.compile(r"""(?:^|[\s{,:\[-])"[^"]*\\""")
_ANCHOR = re.compile(r"(?:^|[\s{,\[])[&*][A-Za-z0-9_-]")


def problems(folder: pathlib.Path) -> list:
    found = []
    files = sorted(folder.glob("*.yml")) + sorted(folder.glob("*.yaml"))
    for wf in files:
        text = wf.read_text()
        lines = text.splitlines()
        for n, ln in enumerate(lines, 1):
            if _EXPLICIT_KEY.search(ln):
                found.append(f"{wf.name}:{n}: an explicit `?` key this reader cannot place")
            if _ESCAPED.search(ln):
                found.append(f"{wf.name}:{n}: a double-quoted text with an escape this reader cannot read")
            if _ANCHOR.search(ln):
                found.append(f"{wf.name}:{n}: an anchor or alias this reader cannot follow")
            m = _USES.match(ln)
            if m and not _PINNED.fullmatch(m.group(1)):
                found.append(f"{wf.name}:{n}: `uses: {m.group(1)}` is not pinned to a full commit SHA")
            elif re.search(r"\buses\s*:", ln) and not m:  # `statuses:` is no `uses:`
                found.append(f"{wf.name}:{n}: a `uses:` this reader cannot place")
            for key, value in _PERM.findall(ln) if wf.name != GATE else []:
                if value == "write":
                    found.append(f"{wf.name}:{n}: grants {key} write")
                elif value not in ("read", "none"):
                    found.append(f"{wf.name}:{n}: a `{key}:` grant this reader cannot place")
            if "write-all" in ln:
                found.append(f"{wf.name}:{n}: grants write-all")
            foreign = [c for c, owner in OWNER.items() if wf.name != owner]
            for context in foreign:
                if re.search(_KEY + re.escape(context) + r"""['"]?\s*:""", ln):
                    found.append(f"{wf.name}:{n}: a job named like the required context {context}")
            why = _name_problem(ln, foreign)
            if why:
                found.append(f"{wf.name}:{n}: {why}")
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
     "may come out as a required context (ci, agent-approval-check, decision-line)"),
    ("ci.yml", "on: pull_request\npermissions: {}\njobs:\n  decision-line:\n    runs-on: x\n",
     "required context decision-line"),
    # review 2 of #107: keys
    ("a.yml", "permissions:\n  \"statuses\": write\n", "grants statuses write"),
    ("a.yml", "permissions:\n  'checks': write\n", "grants checks write"),
    ("a.yml", "permissions: {\"statuses\": \"write\"}\n", "grants statuses write"),
    ("a.yml", "permissions:\n  statuses: *grant\n", "cannot place"),
    # review 2 of #107: names
    ("a.yml", "permissions: {}\njobs:\n  ci: # the check\n    runs-on: x\n", "required context ci"),
    ("a.yml", "permissions: {}\njobs: {ci: {runs-on: x}}\n", "required context ci"),
    ("a.yml", "permissions: {}\njobs:\n  \"decision-line\":\n    runs-on: x\n", "required context decision-line"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    name: >-\n      ci\n", "cannot read"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    name:\n      ci\n", "cannot read"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    name: c${{ '' }}i\n", "may come out as a required context (ci)"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    name: ${{ matrix.n }}\n", "may come out"),
    ("a.yml", "permissions: {}\njobs:\n  x: {name: ci, runs-on: x}\n", "cannot read"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    name: ci # c\n", "required context ci"),
    # review 3 of #107: escapes and explicit keys
    ("a.yml", "permissions: {}\njobs:\n  \"\\x63i\":\n    runs-on: x\n", "escape"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    name: \"\\u0063i\"\n", "escape"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    name: \"c\\\n      i\"\n", "escape"),
    ("a.yml", "permissions:\n  \"st\\x61tuses\": write\n", "escape"),
    ("a.yml", "permissions: {\"st\\x61tuses\": write}\n", "escape"),
    ("a.yml", "permissions: {}\njobs:\n  ? ci\n  : {runs-on: x}\n", "explicit"),
    ("a.yml", "permissions:\n  ? statuses\n  : write\n", "explicit"),
    # review 4 of #107: a quoted text across lines fakes a `run: |` block; every line is read anyway
    ("a.yml", "permissions: {}\njobs: { x: { runs-on: u, env: { A: 'a\n  run: |\n   b' }, steps: [ {run: echo} ] },"
     " ci: { runs-on: u, steps: [ {run: echo} ] } }\n", "required context ci"),
    ("a.yml", "permissions: {}\njobs:\n  x:\n    steps:\n      - run: |\n          echo \"ci: statuses: write\"\n",
     "grants statuses write"),
    ("a.yml", "permissions: {}\njobs: { ? ci\n  : { runs-on: x } }\n", "explicit"),
    ("a.yml", "permissions: {}\njobs: [{ ? ci : x }]\n", "explicit"),
    ("a.yml", "permissions: {}\nenv: { N: &c ci }\njobs:\n  *c :\n    runs-on: x\n", "anchor or alias"),
])
def test_each_rule_catches_its_break(tmp_path, name, body, expect):
    (tmp_path / name).write_text(body)
    got = problems(tmp_path)
    assert any(expect in p for p in got), got


@pytest.mark.parametrize("body", [
    "permissions:\n  statuses: read\n  checks: none\n",
    "permissions: {}\njobs:\n  x:\n    name: test (python ${{ matrix.python }})\n",
    "permissions: {}\njobs:\n  x:\n    steps:\n      - name: guards (test tampering, image tags)\n",
    "permissions: {}\non:\n  workflow_run:\n    workflows: [ci]\n",
    "permissions: {}\njobs:\n  x:\n    steps:\n      - run: ls *.py 2>&1 && echo ok?\n",
])
def test_what_the_reader_lets_through(tmp_path, body):
    (tmp_path / "a.yml").write_text(body)
    assert problems(tmp_path) == []


def test_only_the_gate_may_grant_statuses(tmp_path):
    (tmp_path / GATE).write_text("permissions: {}\njobs:\n  x:\n    permissions:\n      statuses: write\n")
    assert problems(tmp_path) == []


def test_guards_scans_the_added_lines_for_secrets():
    """Item #146: the job `guards` ends in the secret scan of the event's range, its full history fetched, with no
    `if:` and no `continue-on-error`: it runs whenever the steps before it pass, and a failed earlier step skips it
    (`ci` is then red). The step stands since f9ff6a9 (evidence/2026-12-05-secret-scan/ci-step.patch applied
    unchanged)."""
    job = (WORKFLOWS / "ci.yml").read_text().split("\n  guards:\n", 1)[1]
    job = re.split(r"\n  \S", job, maxsplit=1)[0]
    keys, _, body = job.partition("\n    steps:\n")
    steps = [s.splitlines() for s in re.split(r"^      - ", body, flags=re.M)[1:]]
    scan = [s for s in steps if any("tools/scan/secret_scan.py" in ln for ln in s)]
    assert len(scan) == 1, "one step runs the secret scan"
    step = scan[0]
    assert [ln.strip() for ln in step if re.match(r"\s*run\s*:", ln)] == ["run: python3 tools/scan/secret_scan.py ci"]
    env = step[step.index("        env:") + 1:] if "        env:" in step else []
    env = [ln.strip() for ln in env[:next((i for i, ln in enumerate(env) if not ln.startswith(" " * 10)), len(env))]]
    assert env == ["EVENT: ${{ github.event_name }}", "PR_BASE: ${{ github.event.pull_request.base.sha }}",
                   "PR_HEAD: ${{ github.event.pull_request.head.sha }}", "PUSH_BEFORE: ${{ github.event.before }}",
                   "PUSH_AFTER: ${{ github.sha }}"]
    skips = re.compile(r"""\s*["']?(if|continue-on-error)["']?\s*:""")
    assert not [ln for ln in keys.splitlines() + step if skips.match(ln)], "the scan never skips or passes a failure"
    checkout = next(s for s in steps if s[0].startswith("uses: actions/checkout@"))
    assert "          fetch-depth: 0" in checkout, "the range needs the history"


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


# stay-current.yml (item #143): at .github/workflows/, moved there from tools/orchestration/staged/ by the host
STAY = WORKFLOWS / "stay-current.yml"
STAGED = ROOT / "tools" / "orchestration" / "staged" / "stay-current.yml"


def stay_current() -> str:
    return (STAY if STAY.exists() else STAGED).read_text()


def test_stay_current_starts_daily_and_by_hand():
    text = stay_current()
    on = text.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert re.findall(r"^  ([a-z_]+):", on, re.M) == ["schedule", "workflow_dispatch"]
    crons = re.findall(r'^    - cron: "([^"]*)"$', on, re.M)
    assert len(crons) == 1 and on.count("cron") == 1
    minute, hour, *rest = crons[0].split()
    assert minute.isdigit() and minute != "0" and hour.isdigit() and rest == ["*", "*", "*"]


def test_stay_current_grants_contents_read_and_issues_write_at_the_top_only():
    text = stay_current()
    top = text.split("\npermissions:\n", 1)[1].split("\n\n", 1)[0].splitlines()
    assert top == ["  contents: read", "  issues: write"] and text.count("permissions:") == 1


def test_stay_current_pins_checkout_as_ci_does():
    pin = re.search(r"uses: (actions/checkout@[0-9a-f]{40})", (WORKFLOWS / "ci.yml").read_text()).group(1)
    text = stay_current()
    assert [m.group(1) for m in map(_USES.match, text.splitlines()) if m] == [pin]
    assert re.search(r"^          persist-credentials: false$", text, re.M)


def test_stay_current_reads_no_secret_and_puts_no_expression_in_a_shell_line():
    text = stay_current()
    assert "secrets." not in text and text.count("${{") == 1
    assert [ln.strip() for ln in text.splitlines() if "${{" in ln] == ["GH_TOKEN: ${{ github.token }}"]


def test_stay_current_runs_the_script_once():
    runs = [ln.strip().lstrip("- ") for ln in stay_current().splitlines() if re.match(r"\s*(-\s+)?run:", ln)]
    assert runs == ["run: python3 tools/orchestration/stay_current.py run --post"]


def test_stay_current_job_shape():
    text = stay_current()
    assert re.findall(r"^  ([a-z-]+):$", text.split("\njobs:\n", 1)[1], re.M) == ["stay-current"]
    for line in ("name: stay-current", "    name: stay-current", "    runs-on: ubuntu-24.04",
                 "    timeout-minutes: 5", "  group: stay-current", "  cancel-in-progress: false"):
        assert re.search("^" + re.escape(line) + "$", text, re.M), line
    assert not re.search(r"name:.*: ", text)


def test_stay_current_keeps_the_workflow_rules(tmp_path):
    (tmp_path / "stay-current.yml").write_text(stay_current())
    assert problems(tmp_path) == []


def test_stay_current_stands_at_its_place_and_runs_daily():
    """Armed: red until the host moves the staged file to .github/workflows/ in one commit."""
    assert STAY.is_file() and not STAGED.exists()
    text = STAY.read_text()
    assert "\n  schedule:\n" in text and "python3 tools/orchestration/stay_current.py run --post" in text
