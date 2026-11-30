#!/usr/bin/env python3
"""decision-line: a pull request that changes a control carries an added line in DECISIONS.md (item #107).

Phase 2 plan, steps 2.2 and 2.6, section 6 line 7. A control is a path the guard's own `guard-config` rule names
(`guard_config_class` of tools/guard/guard.py, so there is no second list) or one of the plan's six places below.
The pull request's changed paths come from the forge's listing, `previous_filename` too, so a rename out of a
control counts; a listing the forge cut short (it lists at most 3000 files) fails, since it cannot be read whole.

Runs in .github/workflows/agent-approval-check.yml from a checkout of `main`, never of the pull request's code, and
posts the commit status `decision-line` on the pull request's head. Without the key `identity` in
.claude/guard.json of that checkout it posts nothing and says "not configured". Only a pull request into the
repository's default branch is judged: a status belongs to a commit, not to a pull request, so a status judged
against another base would also stand for that commit in a pull request into `main`.

Standard library only; the forge is read through `gh` with the job's token.

  python3 tools/guard/decision_line.py --repo OWNER/NAME --pr N [--root DIR] [--post]
"""

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional

HERE = Path(__file__).resolve().parent
CONTEXT = "decision-line"
LISTING_MAX = 3000  # the forge lists at most 3000 files of a pull request
# plan section 6, line 7: each gates a merge, screens what leaves the boundary or handles a credential
PLACES = ("tools/orchestration/", "tools/review/", "tools/egress/", "tools/box/", "tools/identity/",
          ".github/rulesets/")
_PR_RE = re.compile(r"[1-9][0-9]{0,9}")
_REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")

Gh = Callable[[list], str]
_guard = None


def _guard_module():
    global _guard
    if _guard is None:
        spec = importlib.util.spec_from_file_location("guard", HERE / "guard.py")
        _guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_guard)
    return _guard


def control(path: str, root: str) -> Optional[str]:
    """What kind of control a repository path is, or None for an ordinary file."""
    what = _guard_module().guard_config_class(path, root=root)
    if what:
        return what
    return next((f"a control of plan section 6, line 7 ({p})" for p in PLACES
                 if path.startswith(p) or path == p.rstrip("/")), None)


def _added_line(entry: dict) -> bool:
    """An added line with text in the entry's patch (hunks only: every line after `@@` starts with ` `, `+` or `-`)."""
    return any(ln.startswith("+") and ln[1:].strip() for ln in (entry.get("patch") or "").splitlines())


def judge(files: list, changed_files: int, root: str) -> tuple:
    """(state, description) of the commit status for this listing."""
    if len(files) >= LISTING_MAX or len(files) != changed_files:
        return "failure", (f"the listing holds {len(files)} of {changed_files} changed files; "
                           "a listing the forge cut short is never read as whole")
    controls = sorted({p for e in files for p in (e.get("filename"), e.get("previous_filename"))
                       if p and control(p, root)})
    if not controls:
        return "success", "no control changed"
    if any(e.get("filename") == "DECISIONS.md" and _added_line(e) for e in files):
        return "success", f"{len(controls)} control path(s) changed; DECISIONS.md has an added line"
    more = f" and {len(controls) - 1} more" if len(controls) > 1 else ""
    return "failure", f"{controls[0]}{more} changed, and DECISIONS.md has no added line"


def gh_run(args: list) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])} failed: {r.stderr.strip()[:400]}")
    return r.stdout


def identity(root: str) -> Optional[dict]:
    """The key `identity` of .claude/guard.json in `root`, when it names at least one login or address."""
    try:
        cfg = json.loads((Path(root) / ".claude" / "guard.json").read_text())
    except (OSError, ValueError):
        return None
    ident = cfg.get("identity") if isinstance(cfg, dict) else None
    if not isinstance(ident, dict):
        return None
    logins = [s.lower() for s in ident.get("logins") or [] if isinstance(s, str) and s]
    emails = [s.lower() for s in ident.get("emails") or [] if isinstance(s, str) and s]
    return {"logins": logins, "emails": emails} if logins or emails else None


def open_pull_request(gh: Gh, repo: str, number: str, out) -> Optional[dict]:
    """The pull request, when it is open and its base is the default branch; None (and why, on `out`) else."""
    pr = json.loads(gh(["api", f"repos/{repo}/pulls/{number}"]))
    base, default = pr["base"]["ref"], pr["base"]["repo"]["default_branch"]
    if pr.get("state") != "open":
        print(f"pull request #{number} is {pr.get('state')}; no status", file=out)
        return None
    if base != default:
        print(f"pull request #{number} goes into {base}, not {default}; no status: a status belongs to the "
              "commit, and only a pull request into the default branch is judged", file=out)
        return None
    return pr


def head_moved(gh: Gh, repo: str, number: str, sha: str, out) -> bool:
    """True (and why, on `out`) when the pull request's head is no longer `sha`: the reads between were of a head that
    may not be the one the status would stand on, and the run that follows the new head's `ci` judges that one."""
    now = json.loads(gh(["api", f"repos/{repo}/pulls/{number}"]))["head"]["sha"]
    if now != sha:
        print(f"the head moved from {sha} to {now} during this run; no status", file=out)
    return now != sha


def post_status(gh: Gh, repo: str, sha: str, state: str, description: str, context: str) -> None:
    run = os.environ.get("GITHUB_RUN_ID", "")
    url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/{run}" if run else ""
    args = ["api", "-X", "POST", f"repos/{repo}/statuses/{sha}", "-f", f"state={state}", "-f", f"context={context}",
            "-f", f"description={description[:140]}"]
    gh(args + (["-f", f"target_url={url}"] if url else []))


def parse(argv: Optional[list], what: str) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=what)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--pr", default=os.environ.get("PR_NUMBER", ""))
    ap.add_argument("--root", default=".", help="a checkout of the default branch")
    ap.add_argument("--post", action="store_true", help="post the commit status (else print it only)")
    return ap.parse_args(argv)


def checked(ns: argparse.Namespace, name: str, out) -> Optional[int]:
    """An exit code when the arguments end the run before any forge call, else None."""
    if not ns.pr:
        print(f"{name}: no pull request in this event; no status", file=out)
        return 0
    if not _PR_RE.fullmatch(ns.pr) or not _REPO_RE.fullmatch(ns.repo or ""):
        print(f"{name}: refused: pull request {ns.pr!r} or repository {ns.repo!r} is not of the expected form",
              file=out)
        return 2
    if identity(ns.root) is None:
        print(f"{name}: not configured: .claude/guard.json on the default branch has no key `identity`; "
              "no status posted", file=out)
        return 0
    return None


def main(argv: Optional[list] = None, gh: Optional[Gh] = None, out=None) -> int:
    gh, out = gh or gh_run, out or sys.stdout
    ns = parse(argv, "post the decision-line status of a pull request")
    code = checked(ns, CONTEXT, out)
    if code is not None:
        return code
    pr = open_pull_request(gh, ns.repo, ns.pr, out)
    if pr is None:
        return 0
    lines = gh(["api", "--paginate", f"repos/{ns.repo}/pulls/{ns.pr}/files?per_page=100", "--jq", ".[] | @json"])
    files = [json.loads(ln) for ln in lines.splitlines() if ln.strip()]
    state, description = judge(files, int(pr["changed_files"]), os.path.abspath(ns.root))
    sha = pr["head"]["sha"]
    if head_moved(gh, ns.repo, ns.pr, sha, out):
        return 0
    print(f"{CONTEXT}: {state} on {sha}: {description}", file=out)
    if ns.post:
        post_status(gh, ns.repo, sha, state, description, CONTEXT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
