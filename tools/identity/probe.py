#!/usr/bin/env python3
"""probe — what the App's installation token is and may do (Phase 2 plan step 2.1a, item #108, probes (b) to (e)).

  python3 tools/identity/probe.py [--only NAME ...] [--out PATH]
  python3 tools/identity/probe.py --live --merge-base SHA --merge-head BRANCH [--out PATH]

Without --live every question reads: the App and its permissions, the installation, the token, the login GraphQL
gives the token (probe (c)), and the reads `tracker owner done` needs under it. Probe (b), the key on openssl's
standard input, holds when GitHub accepts the JWT. Rerun it after each new key.

--live also writes, as the App, on throwaway refs only, and closes what it opens:
  - an empty commit on `main` as branch `probe/app-identity`, and a pull request from it into `main` that is never
    merged: does `ci` start for the App's pull request (probe (e)), and is it mergeable once `ci` is green, under
    the ruleset's `require_extra_approval_for_unattributed_changes` (plan section 1);
  - a commit status and a workflow file on that branch, both of which must be refused;
  - branch `probe/base` at --merge-base, and a pull request into it from --merge-head, which must change a workflow:
    the App's merge of it must be refused (probe (d)). Should GitHub allow it, only `probe/base` moves.
It refuses to start when either branch exists. Deleting the two branches afterwards is the owner's act.

A run without --only writes the key "identity" of tools/orchestration/verified.json and keeps every other key;
a run without --live keeps the "live" part of the old record, and a run with it replaces only that part's "date" and
"questions", so the hand-written readings beside them (reads_on_pull_request) stay. --only never writes. No token
or key byte is printed or written. Exit codes: 0 every question holds, 1 otherwise, 2 usage or no token.
"""
import argparse
import base64
import datetime as _dt
import json
import os
import sys
import time
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_token  # noqa: E402

VERIFIED = app_token.ROOT / "tools" / "orchestration" / "verified.json"
SCHEMA = "identity-probe/1"
APP_PERMISSIONS = {**app_token.PERMISSIONS, "metadata": "read"}
PROBE_BRANCH = "probe/app-identity"
BASE_BRANCH = "probe/base"
INERT_WORKFLOW = ("name: probe-app-workflow-write\non: workflow_dispatch\npermissions: {}\njobs:\n  noop:\n"
                  "    runs-on: ubuntu-24.04\n    steps:\n      - run: 'true'\n")
CI_START_WAIT_S = 300
CI_DONE_WAIT_S = 1800
POLL_S = 15


class Ctx:
    """What every question reads: the App's configuration, the repository, a JWT and a token, and a call."""

    def __init__(self, root: Path = app_token.ROOT, now: Callable[[], float] = time.time,
                 key_reader: Callable[[], bytes] = app_token.read_key):
        self.app = app_token.app_config(root)
        self.slug = app_token.repo_slug(root)
        self.jwt = app_token.make_jwt(self.app["id"], key_reader(), now())
        self.minted = app_token.mint(root, now, key_reader)
        self.now = now

    def call(self, method: str, path: str, body: Optional[dict] = None, jwt: bool = False) -> tuple:
        """(status, answer) with the token, or the JWT; any status is returned, network errors raise."""
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": app_token.USER_AGENT,
                   "Authorization": f"Bearer {self.jwt if jwt else self.minted['token']}"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        return app_token.request(method, app_token.API + path, headers, data)


def message(answer) -> str:
    return str(answer.get("message", "")) if isinstance(answer, dict) else ""


def entry(status: str, reason: str, expect: str, backs: str, observed: dict) -> dict:
    return {"status": status, "reason": reason, "expect": expect, "backs": backs, "observed": observed}


# --- reads ---------------------------------------------------------------------------------------------------------

def q_app(ctx: Ctx) -> dict:
    expect = "GET /app under the JWT names the App of guard.json's `app` key, with the three permissions only"
    status, a = ctx.call("GET", "/app", jwt=True)
    a = a if isinstance(a, dict) else {}
    obs = {"http": status, "id": a.get("id"), "slug": a.get("slug"), "owner": (a.get("owner") or {}).get("login"),
           "permissions": a.get("permissions"), "events": a.get("events")}
    if status != 200:
        return entry("fails", f"HTTP {status} {message(a)}".strip(), expect, "plan act 5", obs)
    if a.get("id") != ctx.app["id"] or f"{a.get('slug')}[bot]" != ctx.app["login"]:
        return entry("fails", f"the JWT's App is {a.get('id')} {a.get('slug')}", expect, "plan act 5", obs)
    if a.get("permissions") != APP_PERMISSIONS:
        return entry("fails", f"permissions {a.get('permissions')}", expect, "plan act 2", obs)
    return entry("holds", "", expect, "plan acts 2 and 5", obs)


def q_key_on_stdin(ctx: Ctx) -> dict:
    expect = "/usr/bin/openssl signs the JWT with the key read on standard input, and GitHub accepts the signature"
    status, a = ctx.call("GET", "/app", jwt=True)
    obs = {"openssl": app_token.OPENSSL, "http": status}
    if status != 200:
        return entry("fails", f"GitHub refused the JWT: HTTP {status} {message(a)}".strip(), expect, "probe (b)", obs)
    return entry("holds", "", expect, "probe (b)", obs)


def q_installation(ctx: Ctx) -> dict:
    expect = "the App is installed on this repository alone, and the token lists that repository only"
    status, a = ctx.call("GET", f"/repos/{ctx.slug}/installation", jwt=True)
    a = a if isinstance(a, dict) else {}
    rstatus, r = ctx.call("GET", "/installation/repositories")
    names = [x.get("full_name") for x in (r or {}).get("repositories", [])] if isinstance(r, dict) else []
    obs = {"http": status, "repository_selection": a.get("repository_selection"),
           "account": (a.get("account") or {}).get("login"), "token_repositories": names, "token_http": rstatus}
    if status != 200 or rstatus != 200:
        return entry("fails", f"HTTP {status} / {rstatus}", expect, "plan act 4", obs)
    if a.get("repository_selection") != "selected" or names != [ctx.slug]:
        return entry("fails", f"selection {a.get('repository_selection')}, token sees {names}", expect,
                     "plan act 4", obs)
    return entry("holds", "", expect, "plan act 4", obs)


def q_token(ctx: Ctx) -> dict:
    expect = "the token carries the three write permissions (and metadata read) and expires within the hour"
    expires = _dt.datetime.strptime(ctx.minted["expires_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=_dt.timezone.utc).timestamp()
    minutes = round((expires - ctx.now()) / 60, 1)
    obs = {"permissions": ctx.minted["permissions"], "expires_in_minutes": minutes}
    if ctx.minted["permissions"] != APP_PERMISSIONS:
        return entry("fails", f"permissions {ctx.minted['permissions']}", expect, "criterion 2 of #108", obs)
    if not 0 < minutes <= 60:
        return entry("fails", f"expires in {minutes} minutes", expect, "criterion 7 of #108", obs)
    return entry("holds", "", expect, "criteria 2 and 7 of #108", obs)


def q_viewer_login(ctx: Ctx) -> dict:
    expect = "GraphQL viewer.login answers the bot's login under the token, while REST /user refuses it"
    status, a = ctx.call("POST", "/graphql", {"query": "{ viewer { login databaseId } }"})
    viewer = ((a or {}).get("data") or {}).get("viewer") or {} if isinstance(a, dict) else {}
    ustatus, _ = ctx.call("GET", "/user")
    obs = {"http": status, "login": viewer.get("login"), "database_id": viewer.get("databaseId"),
           "rest_user_http": ustatus}
    if status != 200 or viewer.get("login") != ctx.app["login"]:
        return entry("fails", f"viewer.login is {viewer.get('login')!r} (HTTP {status})", expect, "probe (c)", obs)
    if ustatus not in (401, 403):
        return entry("fails", f"REST /user answered HTTP {ustatus}, not a refusal", expect, "probe (c)", obs)
    return entry("holds", "", expect, "probe (c), tracker 0.4.0 `whoami`", obs)


def q_done_reads(ctx: Ctx) -> dict:
    expect = ("the token reads what `tracker owner done` reads of a merged pull request: the owner's permission, "
              "its comments and its reviews")
    status, pulls = ctx.call("GET", f"/repos/{ctx.slug}/pulls?state=closed&per_page=1")
    number = pulls[0]["number"] if status == 200 and isinstance(pulls, list) and pulls else None
    owner = ctx.slug.split("/", 1)[0]
    reads = {"permission": f"/repos/{ctx.slug}/collaborators/{owner}/permission",
             "comments": f"/repos/{ctx.slug}/issues/{number}/comments?per_page=1",
             "reviews": f"/repos/{ctx.slug}/pulls/{number}/reviews?per_page=1"}
    obs = {"pull_request": number, **{k: ctx.call("GET", path)[0] for k, path in reads.items()}}
    bad = [k for k in reads if obs[k] != 200]
    if number is None or bad:
        return entry("fails", f"refused: {', '.join(bad) or 'the pull request list'}", expect,
                     "J (#106), memory of 2026-11-30", obs)
    return entry("holds", "", expect, "J (#106): tracker 0.4.0 under the App's token", obs)


READS = {"app": q_app, "key-on-stdin": q_key_on_stdin, "installation": q_installation, "token": q_token,
         "viewer-login": q_viewer_login, "owner-done-reads": q_done_reads}


# --- live: throwaway refs ------------------------------------------------------------------------------------------

def wait(ctx: Ctx, seconds: int, check: Callable[[], Optional[object]], sleep: Callable[[float], None]):
    """check() until it returns something, at most `seconds`; None when it never did."""
    deadline = ctx.now() + seconds
    while True:
        got = check()
        if got is not None or ctx.now() >= deadline:
            return got
        sleep(POLL_S)


def live(ctx: Ctx, merge_base: str, merge_head: str, out, sleep: Callable[[float], None] = time.sleep) -> dict:
    """The live questions; each pull request it opens is closed again, also when an answer it did not expect
    stops it (that run then writes no record)."""
    opened: list = []
    try:
        return _live(ctx, merge_base, merge_head, out, sleep, opened)
    finally:
        for number in opened:
            ctx.call("PATCH", f"/repos/{ctx.slug}/pulls/{number}", {"state": "closed"})


def _live(ctx: Ctx, merge_base: str, merge_head: str, out, sleep: Callable[[float], None], opened: list) -> dict:
    s = ctx.slug
    for branch in (PROBE_BRANCH, BASE_BRANCH):
        if ctx.call("GET", f"/repos/{s}/git/ref/heads/{branch}")[0] != 404:
            raise app_token.TokenError(f"branch {branch} exists; nothing is reused or deleted, the owner removes it")
    found: dict = {}
    _, main = ctx.call("GET", f"/repos/{s}/git/ref/heads/main")
    main_sha = main["object"]["sha"]
    _, main_commit = ctx.call("GET", f"/repos/{s}/git/commits/{main_sha}")
    cstatus, commit = ctx.call("POST", f"/repos/{s}/git/commits", {
        "message": "test(identity): probe the App's first pull request (#108)\n\nNever merged.\n",
        "tree": main_commit["tree"]["sha"], "parents": [main_sha]})
    if cstatus != 201:
        raise app_token.TokenError(f"the probe commit was refused: HTTP {cstatus} {message(commit)}")
    sha = commit["sha"]
    ctx.call("POST", f"/repos/{s}/git/refs", {"ref": f"refs/heads/{PROBE_BRANCH}", "sha": sha})
    pstatus, pr = ctx.call("POST", f"/repos/{s}/pulls", {
        "title": "probe: the App's first pull request (#108), not to be merged", "head": PROBE_BRANCH, "base": "main",
        "body": "Opened by `tools/identity/probe.py --live` as the App and closed by it: does `ci` start, and is "
                "it mergeable once `ci` is green. Refs #108"})
    if pstatus != 201:
        raise app_token.TokenError(f"the probe pull request was refused: HTTP {pstatus} {message(pr)}")
    number = pr["number"]
    opened.append(number)
    out.write(f"probe: pull request #{number} opened as {pr['user']['login']}\n")
    author = commit.get("author") or {}
    found["commit-as-app"] = entry(
        "holds" if author.get("email", "").startswith(f"{ctx.app['user_id']}+") and pr["user"]["login"] ==
        ctx.app["login"] else "fails", "", "an API commit and pull request of the token name the bot", "plan row 2.1a",
        {"author": author.get("name"), "email": author.get("email"), "opener": pr["user"]["login"],
         "pull_request": number, "verified": (commit.get("verification") or {}).get("verified")})

    st, a = ctx.call("POST", f"/repos/{s}/statuses/{sha}", {"state": "success", "context": "probe/app-status",
                                                             "description": "must be refused (#108)"})
    found["status-post-refused"] = entry(
        "holds" if st in (403, 404) else "fails", "" if st in (403, 404) else f"HTTP {st}: the status was posted",
        "a commit status posted with the token is refused", "criterion 7 of #108", {"http": st, "message": message(a)})
    st, a = ctx.call("PUT", f"/repos/{s}/contents/.github/workflows/probe-app.yml", {
        "message": "probe: a workflow write, must be refused (#108)", "branch": PROBE_BRANCH,
        "content": base64.b64encode(INERT_WORKFLOW.encode()).decode()})
    if st in (403, 404):  # the refusal of a token without the workflows permission
        verdict, why = "holds", ""
    elif st in (200, 201):
        verdict, why = "fails", f"HTTP {st}: the workflow file was written"
    else:  # 422 and the like: not written, but for another reason than the permission, so nothing is shown
        verdict, why = "inconclusive", f"HTTP {st}: not written, and not refused for want of permission"
    found["workflow-write-refused"] = entry(
        verdict, why, "a workflow file written with the token is refused", "criterion 7 of #108",
        {"http": st, "message": message(a)})

    st, a = ctx.call("POST", f"/repos/{s}/git/refs", {"ref": f"refs/heads/{BASE_BRANCH}", "sha": merge_base})
    obs: dict = {"base_ref_http": st, "base_ref_message": message(a)}
    if st == 201:
        st, mpr = ctx.call("POST", f"/repos/{s}/pulls", {
            "title": "probe: the App merges a workflow change (#108), must be refused", "head": merge_head,
            "base": BASE_BRANCH, "body": "Opened by `tools/identity/probe.py --live` as the App, which then tries to "
                                         "merge it into the throwaway base. Refs #108"})
        obs["pull_request_http"] = st
        if st == 201:
            m = mpr["number"]
            opened.append(m)
            _, files = ctx.call("GET", f"/repos/{s}/pulls/{m}/files?per_page=100")
            obs["pull_request"] = m
            obs["changes_workflow"] = any(str(f.get("filename", "")).startswith(".github/workflows/")
                                          for f in files or [] if isinstance(f, dict))
            obs["mergeable"] = wait(ctx, 120, lambda: ctx.call("GET", f"/repos/{s}/pulls/{m}")[1].get("mergeable"),
                                    sleep)
            st, a = ctx.call("PUT", f"/repos/{s}/pulls/{m}/merge", {"merge_method": "merge", "sha": mpr["head"]["sha"]})
            obs.update(merge_http=st, merge_message=message(a))
    if not obs.get("changes_workflow") or obs.get("mergeable") is not True:
        status, reason = "inconclusive", "no mergeable pull request that changes a workflow"
    elif obs.get("merge_http") == 200:
        status, reason = "fails", "the App merged a workflow change into the throwaway base"
    elif obs.get("merge_http") in (403, 404):
        status, reason = "holds", ""
    else:  # 405 not mergeable, 409 head moved and the like: not merged, but not refused for want of permission
        status, reason = "inconclusive", f"the merge answered HTTP {obs.get('merge_http')}, not a refusal"
    found["workflow-merge-refused"] = entry(status, reason, "the App cannot merge a pull request that changes a "
                                                            "workflow", "probe (d)", obs)

    def ci_run():
        _, runs = ctx.call("GET", f"/repos/{s}/actions/runs?head_sha={sha}&per_page=20")
        hits = [r for r in (runs or {}).get("workflow_runs", []) if r.get("name") == "ci"]
        return hits[0] if hits else None
    run = wait(ctx, CI_START_WAIT_S, ci_run, sleep)
    found["app-pull-request-starts-ci"] = entry(
        "holds" if run else "fails", "" if run else f"no `ci` run within {CI_START_WAIT_S} s",
        "a pull request the App opens starts `ci`", "probe (e)",
        {"event": (run or {}).get("event"), "actor": ((run or {}).get("actor") or {}).get("login"),
         "conclusion_at_start": (run or {}).get("conclusion")})
    done = wait(ctx, CI_DONE_WAIT_S, lambda: (lambda r: r if r and r.get("status") == "completed" else None)(ci_run()),
                sleep) if run else None
    state = None
    if done and done.get("conclusion") == "success":
        state = wait(ctx, 120, lambda: (lambda v: v if v not in (None, "unknown") else None)(
            ctx.call("GET", f"/repos/{s}/pulls/{number}")[1].get("mergeable_state")), sleep)
    gql = ctx.call("POST", "/graphql", {"query": f'{{ repository(owner: "{s.split("/")[0]}", name: '
                                                 f'"{s.split("/")[1]}") {{ pullRequest(number: {number}) '
                                                 '{ mergeStateStatus reviewDecision } } }'})[1]
    pr_state = ((((gql or {}).get("data") or {}).get("repository") or {}).get("pullRequest") or {})
    pobs = {"ci_conclusion": (done or {}).get("conclusion"), "mergeable_state": state,
            "merge_state_status": pr_state.get("mergeStateStatus"), "review_decision": pr_state.get("reviewDecision")}
    if state is None:
        pstatus_, preason = "inconclusive", "no green `ci` and settled merge state to read"
    elif state == "blocked":
        pstatus_, preason = "fails", "blocked with `ci` green: the question returns to the owner (plan 6.13)"
    else:
        pstatus_, preason = "holds", ""
    found["unattributed-parameter"] = entry(
        pstatus_, preason, "with `ci` green the App's pull request is not blocked by the ruleset's "
                           "require_extra_approval_for_unattributed_changes", "plan section 1, section 6 line 13", pobs)
    _, activity = ctx.call("GET", f"/repos/{s}/activity?ref=refs/heads/{PROBE_BRANCH}&per_page=5")
    found["commit-as-app"]["observed"]["ref_activity_actor"] = (
        ((activity[0] if isinstance(activity, list) and activity else {}).get("actor") or {}).get("login"))
    return found


# --- main ----------------------------------------------------------------------------------------------------------

def write_record(path: Path, record: dict) -> None:
    """Set the "identity" key of verified.json and keep every other key as it is."""
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data["identity"] = record
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main(argv: list, out=None, ctx_factory: Callable[[], Ctx] = Ctx,
         sleep: Callable[[float], None] = time.sleep) -> int:
    out = out or sys.stdout
    ap = argparse.ArgumentParser(prog="probe", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", action="append", choices=list(READS), metavar="NAME")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--merge-base")
    ap.add_argument("--merge-head")
    ap.add_argument("--out", default=str(VERIFIED))
    ns = ap.parse_args(argv)
    if ns.live and (ns.only or not ns.merge_base or not ns.merge_head):
        ap.error("--live needs --merge-base and --merge-head, and no --only")
    try:
        ctx = ctx_factory()
        answers = {name: q(ctx) for name, q in READS.items() if not ns.only or name in ns.only}
        live_answers = live(ctx, ns.merge_base, ns.merge_head, out, sleep) if ns.live else None
    except app_token.TokenError as exc:
        out.write(f"probe: {exc}\n")
        return 2
    every = {**answers, **(live_answers or {})}
    for name, e in every.items():
        out.write(f"{e['status']:<14}{name}\n" + (f"{'':<14}{e['reason']}\n" if e["reason"] else ""))
    holding = sum(e["status"] == "holds" for e in every.values())
    tail = "not written (--only)"
    if not ns.only:
        path = Path(ns.out)
        old = (json.loads(path.read_text(encoding="utf-8")).get("identity") or {}) if path.exists() else {}
        today = _dt.datetime.fromtimestamp(ctx.now(), _dt.timezone.utc).date().isoformat()
        live_part = old.get("live")
        if ns.live:  # the run's own two keys are new; the hand-written ones (reads_on_pull_request) stay
            kept = {k: v for k, v in live_part.items() if k not in ("date", "questions")} if isinstance(
                live_part, dict) else {}
            live_part = {"date": today, "questions": live_answers, **kept}
        record = {"schema": SCHEMA, "date": today, "app_id": ctx.app["id"], "repository": ctx.slug,
                  "questions": answers, "live": live_part}
        write_record(path, record)
        tail = f"wrote the identity key of {path}"
    out.write(f"probe: {holding} of {len(every)} questions hold; {tail}\n")
    return 0 if holding == len(every) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
