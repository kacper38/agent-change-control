#!/usr/bin/env python3
"""agent-approval-check: a pull request with agent work passes only with the owner's approval of its head (#107).

Phase 2 plan, step 2.2, and section 6 line 9: the script of our own that replaces the pinned action, since probe (f)
showed that the action counts an edited `/approve` comment (DECISIONS.md, 2026-11-30, item #107).

Agent work: the pull request's opener, or any commit's author or committer, by login or by address, is in the key
`identity` of .claude/guard.json in the checkout of the default branch (criterion 4 of #107). A commit list the
forge cut short counts as agent work. Without agent work the status is `success`.

The approval is the tracker's own rule, `counted_approval` of tools/tracker/tracker.py (tracker 0.4.0, item #106),
read through the tracker's own query, so the gate and `owner done` judge an approval alike: a comment whose whole text
is `/approve <40-hex SHA>` naming the current head, never edited, or an approving review of that head; by a login
that is no bot, not in `identity` and has write access; not withdrawn by its author's later request for changes or
dismissed review. "Before the merge" reads as "before this run".

Runs in .github/workflows/agent-approval-check.yml from a checkout of `main`, never of the pull request's code, and
posts the commit status `agent-approval-check` (`success` or `pending`) on the pull request's head. Without
`identity`, or for a pull request into another branch, it posts nothing (decision_line.py says why).

The owner's dated pause (item #168): while .github/approval-pause.json in that checkout names an end date (`until`,
YYYY-MM-DD) on or after the run's UTC date, agent work without his approval passes when its file listing is whole,
changes no path of the merge gate (GATE, old names of renames too) and removes or renames no test file. Anything
else, an unreadable file or a date past, is judged as without the file. An approval of the head is reported first.

  python3 tools/guard/approval_check.py --repo OWNER/NAME --pr N [--root DIR] [--post]
"""

import dataclasses
import datetime as _dt
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Callable, Optional

HERE = Path(__file__).resolve().parent
CONTEXT = "agent-approval-check"
COMMITS_MAX = 250  # the forge lists at most 250 commits of a pull request
SKEW = _dt.timedelta(minutes=5)  # the runner's clock against the forge's
PAUSE_FILE = ".github/approval-pause.json"
# The merge gate (item #168): what decides whether a pull request merges, the review receipt that `merge-ready`
# wants, the hooks, instructions and agent definitions of both harnesses, the test and lint settings, and the tests of
# the gate's code. A pull request that changes one of these (a folder by its prefix), a file named in GATE_NAMES or
# anything in a folder named in GATE_DIRS, wherever it stands, waits for the owner's approval during a pause too.
# The list fits this repository: the pause file exists only here (it is not in kit.manifest).
GATE = ("tools/guard/approval_check.py", "tools/guard/decision_line.py", "tools/guard/tests/test_approval_check.py",
        "tools/guard/tests/test_decision_line.py", "tools/tracker/tracker.py", "tools/tracker/tests/",
        "tools/orchestration/assert_run.py", "tools/orchestration/tests/test_assert_run.py",
        "tools/orchestration/tests/test_assert_run_ruleset.py", "tools/review/fresh_review.py",
        "tools/review/prompt.md", "tools/review/tests/test_fresh_review.py", "bin/fresh-review", "tools/testguard/",
        ".github/workflows/", ".github/rulesets/", ".github/hooks/", ".github/instructions/", ".github/agents/",
        ".github/copilot-instructions.md", ".github/skills/orchestrate/", PAUSE_FILE, ".claude/guard.json",
        ".claude/settings.json", ".claude/settings.local.json", ".claude/agents/", ".claude/skills/orchestrate/")
GATE_NAMES = ("AGENTS.md", "CLAUDE.md", "conftest.py", "pyproject.toml", "pytest.ini", ".pytest.ini", "tox.ini",
              "setup.cfg", "ruff.toml", ".ruff.toml", "Cargo.toml", "Cargo.lock", "rust-toolchain",
              "rust-toolchain.toml", "clippy.toml", ".clippy.toml", "rustfmt.toml", ".rustfmt.toml", "deny.toml",
              "nextest.toml", "pytest.toml", ".pytest.toml", ".python-version", ".python-versions", "uv.toml",
              "uv.lock", "pylock.toml", "poetry.lock", "Pipfile", "Pipfile.lock")
_GATE_NAME_RE = re.compile(r"(requirements|constraints)[^/]*\.(txt|in)")  # requirements-dev.txt, requirements.in
GATE_DIRS = (".cargo",)
# a test or a fixture by a word of its path, any letter case: tests/, test_x, x_test., x_tests., x.test., x.spec.,
# spec/, fixtures/, testdata/, __tests__/, tests.rs; and by the capitals of a file name: FooTest.java, APITests.swift,
# FooSpec.kt, FooIT.java, UserDAOIT.java, TestFoo.java; AUDIT.md matches too, a false match on the safe side
_TEST_WORD_RE = re.compile(r"(^|[/_.\-])(tests?|specs?|fixtures?|testdata)([/_.\-]|$)")
_TEST_CAMEL_RE = re.compile(r"(^|/)(Test[A-Z0-9_][^/]*|[^/]*[A-Za-z0-9](Tests?|Spec|IT)\.[^/]*)$")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


decision_line = _load("decision_line", HERE / "decision_line.py")
tracker = _load("tracker", HERE.parent / "tracker" / "tracker.py")
counted_approval = tracker.counted_approval


def agent_work(pr: dict, commits: list, ident: dict) -> Optional[str]:
    """Why the pull request is agent work, or None."""
    logins, emails = set(ident["logins"]), set(ident["emails"])
    opener = ((pr.get("user") or {}).get("login") or "")
    if opener.lower() in logins:
        return f"opened by {opener}"
    if len(commits) >= COMMITS_MAX or len(commits) != pr.get("commits"):
        return f"the commit list is cut short ({len(commits)} of {pr.get('commits')})"
    for c in commits:
        for role in ("author", "committer"):
            email = ((c.get("commit") or {}).get(role) or {}).get("email") or ""
            login = (c.get(role) or {}).get("login") or ""
            if email.lower() in emails or login.lower() in logins:
                return f"commit {str(c.get('sha'))[:12]} has {role} {login or email}"
    return None


def gate_path(path: str) -> bool:
    """True for a path of the merge gate: an entry of GATE, a path under a GATE folder, or a GATE_NAMES file."""
    path = path.casefold()  # review 4: a checkout on a case-insensitive file system writes .Claude/ into .claude/
    parts = path.split("/")
    return (any(path == g.casefold() or (g.endswith("/") and path.startswith(g.casefold())) for g in GATE)
            or parts[-1] in {n.casefold() for n in GATE_NAMES} or bool(_GATE_NAME_RE.fullmatch(parts[-1]))
            or any(p in GATE_DIRS for p in parts[:-1]))


def is_test_file(path: str) -> bool:
    """A test or a fixture, by _TEST_WORD_RE on the lower-case path or _TEST_CAMEL_RE on the file name. A false
    match costs an /approve, the safe direction."""
    return bool(_TEST_WORD_RE.search(path.lower()) or _TEST_CAMEL_RE.search(path))


def pause_until(root: str) -> Optional[str]:
    """The pause's end date in `root`'s PAUSE_FILE, or None: no file, no JSON object, no valid `until` date."""
    try:
        cfg = json.loads((Path(root) / PAUSE_FILE).read_text())
    except (OSError, ValueError):
        return None
    until = cfg.get("until") if isinstance(cfg, dict) else None
    if not isinstance(until, str) or not _DATE_RE.fullmatch(until):
        return None
    try:
        _dt.date.fromisoformat(until)
    except ValueError:  # 2027-02-30
        return None
    return until


def paused(until: Optional[str], today: str) -> bool:
    """The pause stands on `today` (UTC, YYYY-MM-DD) up to and including its end date."""
    return until is not None and today <= until


def pause_refusal(files: list, changed_files) -> Optional[str]:
    """None when the pause covers this file listing, else why not, in words."""
    if not isinstance(changed_files, int) or len(files) >= decision_line.LISTING_MAX or len(files) != changed_files:
        return f"the listing holds {len(files)} of {changed_files} changed files"
    for e in files:
        names = [e.get("filename"), e.get("previous_filename")] if isinstance(e, dict) else [None]
        if not isinstance(names[0], str) or not names[0]:
            return "a listed file has no name"
        for p in (n for n in names if isinstance(n, str) and n):
            if gate_path(p):
                return f"merge gate: {p}"
            if e.get("status") in ("removed", "renamed") and is_test_file(p):
                return f"test file {e.get('status')}: {p}"
    return None


def judge(pr: dict, commits: list, ident: dict, approvals: Callable[[], list], can_write, now: str,
          pause: Optional[Callable[[], tuple]] = None) -> tuple:
    """(state, description) of the commit status. `approvals` is read only for agent work; `pause`, called only
    when no approval counts, gives (end date, pause_refusal) while a pause stands, or None."""
    why = agent_work(pr, commits, ident)
    if why is None:
        return "success", "no agent work: opener, authors and committers are outside identity"
    head = pr["head"]["sha"]
    tpr = tracker.PR(number=int(pr["number"]), url=pr.get("html_url") or "", title="", body="",
                     head=pr["head"].get("ref") or "", base=pr["base"]["ref"], state="open", merged=False,
                     merged_by="", merge_sha="", files=[], head_sha=head, merged_at=now)
    logins = set(ident["logins"])
    found = [dataclasses.replace(a, bot=True) if a.login.lower() in logins else a for a in approvals()]
    approval, _ = counted_approval(tpr, found, can_write)
    if approval is None:
        held = pause() if pause is not None else None
        if held is not None:
            until, refusal = held
            if refusal is None:
                return "success", (f"no /approve needed until {until} (owner's pause, {PAUSE_FILE}): "
                                   "merge gate untouched")
            return "pending", f"pause to {until} not for {refusal}; waiting for /approve of {head[:12]}"
        return "pending", f"waiting for /approve {head} by a writer; agent work: {why}"
    return "success", f"approved by {approval.login} ({approval.form}) for {head[:12]}"


def forge_backend(gh, repo: str):
    """The tracker's GitHub reader with `gh` as its one forge call. Its reads pass everything as arguments; a read
    with a body on standard input would lose it here, so one refuses instead (review 1 of #107)."""
    backend = tracker.GitHubBackend(repo)

    def run(args: list, input_text: Optional[str] = None) -> str:
        if input_text is not None:
            raise RuntimeError(f"gh {' '.join(args[:2])}: a read with standard input is not supported here")
        return gh(args)

    backend._run = run
    return backend


def main(argv: Optional[list] = None, gh=None, out=None, today: Optional[str] = None) -> int:
    gh, out = gh or decision_line.gh_run, out or sys.stdout
    today = today or _dt.datetime.now(_dt.timezone.utc).date().isoformat()
    ns = decision_line.parse(argv, "post the agent-approval-check status of a pull request")
    code = decision_line.checked(ns, CONTEXT, out)
    if code is not None:
        return code
    pr = decision_line.open_pull_request(gh, ns.repo, ns.pr, out)
    if pr is None:
        return 0
    lines = gh(["api", "--paginate", f"repos/{ns.repo}/pulls/{ns.pr}/commits?per_page=100", "--jq", ".[] | @json"])
    commits = [json.loads(ln) for ln in lines.splitlines() if ln.strip()]
    backend = forge_backend(gh, ns.repo)
    now = (_dt.datetime.now(_dt.timezone.utc) + SKEW).strftime("%Y-%m-%dT%H:%M:%SZ")
    at = tracker.PR(number=int(pr["number"]), url=pr.get("html_url") or "", title="", body="", head="", base="",
                    state="open", merged=False, merged_by="", merge_sha="", files=[])  # the address the reads need
    until = pause_until(ns.root)

    def pause() -> Optional[tuple]:
        if not paused(until, today):
            return None
        listing = gh(["api", "--paginate", f"repos/{ns.repo}/pulls/{ns.pr}/files?per_page=100", "--jq", ".[] | @json"])
        return until, pause_refusal([json.loads(ln) for ln in listing.splitlines() if ln.strip()],
                                    pr.get("changed_files"))

    state, description = judge(pr, commits, decision_line.identity(ns.root), lambda: backend.approvals(at),
                               backend.can_write, now, pause)
    sha = pr["head"]["sha"]
    if decision_line.head_moved(gh, ns.repo, ns.pr, sha, out):
        return 0
    print(f"{CONTEXT}: {state} on {sha}: {description}", file=out)
    if ns.post:
        decision_line.post_status(gh, ns.repo, sha, state, description, CONTEXT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
