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

  python3 tools/guard/approval_check.py --repo OWNER/NAME --pr N [--root DIR] [--post]
"""

import dataclasses
import datetime as _dt
import importlib.util
import json
import sys
from pathlib import Path
from typing import Callable, Optional

HERE = Path(__file__).resolve().parent
CONTEXT = "agent-approval-check"
COMMITS_MAX = 250  # the forge lists at most 250 commits of a pull request
SKEW = _dt.timedelta(minutes=5)  # the runner's clock against the forge's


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


def judge(pr: dict, commits: list, ident: dict, approvals: Callable[[], list], can_write, now: str) -> tuple:
    """(state, description) of the commit status. `approvals` is read only for agent work."""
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


def main(argv: Optional[list] = None, gh=None, out=None) -> int:
    gh, out = gh or decision_line.gh_run, out or sys.stdout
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
    state, description = judge(pr, commits, decision_line.identity(ns.root), lambda: backend.approvals(at),
                               backend.can_write, now)
    sha = pr["head"]["sha"]
    if decision_line.head_moved(gh, ns.repo, ns.pr, sha, out):
        return 0
    print(f"{CONTEXT}: {state} on {sha}: {description}", file=out)
    if ns.post:
        decision_line.post_status(gh, ns.repo, sha, state, description, CONTEXT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
