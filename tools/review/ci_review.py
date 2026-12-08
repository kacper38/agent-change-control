#!/usr/bin/env python3
"""ci_review — the review of a labelled pull request in CI (item #147; plan rev 4, row 5.1). It gates nothing.

  python3 kit/tools/review/ci_review.py decide|prepare|receipt
  python3 tools/review/ci_review.py environment   (the owner, once, from a checkout of this repository: reads back
                                                   the environment's branch rule and where the token lies)
Run by .github/workflows/claude-review.yml from main's copy, with main in kit/ and no code of the pull request. Reads
PR_NUMBER, EVENT_HEAD (empty on a manual start), GITHUB_REPOSITORY, GITHUB_REPOSITORY_OWNER; only `gh` reads GH_TOKEN.
It starts no program but `gh`, with a list of words. decide: `review=yes` only after a `ci` run of a pull request that
succeeded (RUN_CONCLUSION, RUN_EVENT; not on a manual start), for an open pull request of this repository against the
default branch that carries the label now, whose last `labeled` event names the owner.
prepare: decides again, reads text and diff through the API, screens them, then writes the input. receipt: checks
the model's run (EXECUTION_FILE) and writes review-receipt/<head>.json for a clean one; exit 0 for every verdict.
Exit 1: the forge cannot be read, the screen holds, the run is not clean. Exit 2: a malformed number, verb or variable.
environment: reads GITHUB_REPOSITORY, else the repository `gh` resolves from the checkout; it refuses to run while
GH_REPO is set. Its first line `repository: <owner/name>` shows which was read, then one line per check; exit 0 all
hold, 1 one fails (its line says FAIL), 2: GH_REPO is set (any value, empty included); GITHUB_REPOSITORY is set but
not owner/name; the repository read fails (a 404 included) or names no owner/name; a later read fails other than
with a 404.
"""
import datetime as _dt
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(KIT, "tools", "egress")]
import egress_screen  # noqa: E402
from fresh_review import PROMPT_PATH, SCHEMA, effective_verdict, sha256  # noqa: E402

LABEL = "claude-review"
SECRET = "CLAUDE_CODE_OAUTH_TOKEN"  # its name only; this script never reads a value
MODEL = "claude-opus-5-5"
TOOLS_ALLOWED = ("StructuredOutput",)  # form A: the model has no tool; the CLI records its answer as this call
TARGET = "claude"
FRAME_PATH = os.path.join(HERE, "ci_frame.md")
TITLE_MAX, BODY_MAX, COMMENT_MAX = 300, 20_000, 4_000
INPUT_DIR, STATE_DIR, RECEIPT_DIR = "review-input", "review-state", "review-receipt"
SHA = re.compile(r"[0-9a-f]{40}")
DIFF_ACCEPT = "Accept: application/vnd.github.diff"


class Stop(Exception):
    def __init__(self, code: int, msg: str):
        super().__init__(msg)
        self.code, self.msg = code, msg


def dig(obj, *keys):
    """obj[k1][k2]..., or None where a level is missing or not an object."""
    for k in keys:
        obj = obj.get(k) if isinstance(obj, dict) else None
    return obj


def gh(*args: str) -> bytes:
    try:
        r = subprocess.run(["gh", "api", "--method", "GET", *args], capture_output=True)
    except OSError as exc:  # no gh on the runner: the forge cannot be read
        raise Stop(1, f"gh cannot start: {exc.__class__.__name__}") from exc
    if r.returncode != 0:
        raise Stop(1, f"gh api {args[-1]} exited {r.returncode}: {r.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return r.stdout


def gh_json(path: str, paginate: bool = False):
    """One object, or with paginate the items of every page (gh prints pages one after another)."""
    raw = gh(*(["--paginate"] if paginate else []), path)
    values, dec, i = [], json.JSONDecoder(), 0
    try:
        text = raw.decode("utf-8").strip()
        while i < len(text):
            value, i = dec.raw_decode(text, i)
            values.append(value)
            i = len(text) - len(text[i:].lstrip())
    except ValueError as exc:  # not UTF-8 or not JSON (an HTML error page): no answer at all
        raise Stop(1, f"the forge's answer to {path} is not JSON: {exc.__class__.__name__}") from exc
    if not paginate:
        if len(values) != 1 or not isinstance(values[0], dict):
            raise Stop(1, f"the forge's answer to {path} is not one object")
        return values[0]
    if not all(isinstance(v, list) for v in values):
        raise Stop(1, f"the forge's answer to {path} is not a list of pages")
    return [item for page in values for item in page]


def job_vars(env) -> tuple:
    repo, owner = env.get("GITHUB_REPOSITORY", ""), env.get("GITHUB_REPOSITORY_OWNER", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or not owner:
        raise Stop(2, "GITHUB_REPOSITORY or GITHUB_REPOSITORY_OWNER is missing or malformed")
    return repo, owner


def decide(env) -> dict:
    """The forge's answer to: does this pull request get a review now. Never reads a title, body or comment."""
    repo, owner = job_vars(env)
    number, event_head = env.get("PR_NUMBER", ""), env.get("EVENT_HEAD", "")
    by_hand = env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"  # the one signal of a start by hand
    if not by_hand:  # after ci: only a pull request's run that succeeded, and its head
        conclusion, event = env.get("RUN_CONCLUSION", "")[:40], env.get("RUN_EVENT", "")[:40]
        if conclusion != "success":
            return {"yes": False, "why": f"ci's run concluded {conclusion or 'with nothing shown'}, not success"}
        if event != "pull_request":
            return {"yes": False, "why": f"ci's run was started by {event or 'no event shown'}, not pull_request"}
        if not event_head:
            return {"yes": False, "why": "the event of ci's run shows no head to compare"}
    if number == "":
        return {"yes": False, "why": "no pull request number (a run of ci without one)"}
    if not re.fullmatch(r"[1-9][0-9]{0,9}", number):
        raise Stop(2, "PR_NUMBER is not a number of digits only")
    pr = gh_json(f"repos/{repo}/pulls/{number}")
    head, head_repo = dig(pr, "head", "sha"), dig(pr, "head", "repo", "full_name")
    base_ref, default = dig(pr, "base", "ref"), dig(pr, "base", "repo", "default_branch")
    d = {"yes": False, "number": int(number), "repo": repo, "owner": owner, "head": head, "default": default}
    if pr.get("state") != "open":
        d["why"] = f"pull request #{number} is {pr.get('state')}, not open"
    elif head_repo != repo:
        d["why"] = f"its head is in another repository ({head_repo or 'none shown'})"
    elif not isinstance(default, str) or base_ref != default:
        d["why"] = f"its base is {base_ref}, not the default branch {default}"
    elif not isinstance(head, str) or not SHA.fullmatch(head):
        d["why"] = "the forge shows no full head SHA"
    elif not by_hand and event_head != head:
        d["why"] = f"the event's head {event_head[:40]} is not the forge's head {head}"
    elif LABEL not in [dig(lb, "name") for lb in pr.get("labels") or []]:
        d["why"] = f"no label {LABEL} on it now"
    else:
        events = gh_json(f"repos/{repo}/issues/{number}/events", paginate=True)
        sets = [e for e in events if dig(e, "event") == "labeled" and dig(e, "label", "name") == LABEL]
        setters = [dig(e, "actor", "login") for e in sets]
        if not setters:
            d["why"] = f"no `labeled` event for {LABEL}"
        elif setters[-1] != owner:
            d["why"] = f"the label {LABEL} was last set by {setters[-1]}, not by the owner {owner}"
        else:  # the time is recorded, not judged: a head pushed after it is reviewed too (decision 3 of run 2)
            d.update(yes=True, setter=owner, set_at=dig(sets[-1], "created_at"), pr=pr,
                     why=f"the owner {owner} set {LABEL} on open pull request #{number}, head {head}")
    return d


def cmd_decide(env) -> int:
    out = env.get("GITHUB_OUTPUT", "")
    if not out:
        raise Stop(2, "no GITHUB_OUTPUT")
    d = decide(env)
    with open(out, "a", encoding="utf-8") as fh:
        fh.write("review=yes\n" if d["yes"] else "review=no\n")
    print(f"ci-review: {'review' if d['yes'] else 'no review'}: {d['why']}")
    return 0


def full_sha(value, what: str) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise Stop(1, f"no full SHA for the {what}")
    return value


def read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def write_new(path: str, text: str) -> None:
    """Exclusive creation: a file that is already there is an error, never overwritten."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x", encoding="utf-8") as fh:
        fh.write(text)


def fence(text: str, info: str) -> str:
    """text in a backtick fence longer than any run of backticks inside it, so the text cannot end it."""
    runs = re.findall(r"`+", text)
    mark = "`" * max(3, 1 + max((len(r) for r in runs), default=0))
    return f"{mark}{info}\n{text[:-1] if text.endswith(chr(10)) else text}\n{mark}"


def cut(text: str, limit: int, what: str, cuts: list) -> tuple:
    """The text kept, and the note under its fence when it was cut."""
    if len(text) <= limit:
        return text, ""
    cuts.append(f"{what}: the first {limit} of {len(text)} characters")
    return text[:limit], f"(cut: the first {limit} of {len(text)} characters are shown)\n"


def cmd_prepare(env) -> int:
    d = decide(env)
    if not d["yes"]:
        raise Stop(1, f"no review: {d['why']}")
    repo, owner, number, head, default, pr = d["repo"], d["owner"], d["number"], d["head"], d["default"], d["pr"]
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", default) or ".." in default:
        raise Stop(1, "the default branch's name is not one this script reads")
    comments = gh_json(f"repos/{repo}/issues/{number}/comments", paginate=True)
    mine = [str(dig(c, "body") or "") for c in comments if dig(c, "user", "login") == owner]
    left_out = len(comments) - len(mine)
    base_sha = full_sha(dig(gh_json(f"repos/{repo}/git/ref/heads/{default}"), "object", "sha"), f"tip of {default}")
    compare = f"repos/{repo}/compare/{base_sha}...{head}"
    merge_base = full_sha(dig(gh_json(compare), "merge_base_commit", "sha"), "merge base")
    try:
        diff = gh("-H", DIFF_ACCEPT, compare).decode("utf-8")
    except UnicodeDecodeError as exc:  # a byte the screen and the hash cannot read as text: nothing is sent
        raise Stop(1, f"the diff is not UTF-8: {exc.reason}") from exc
    if not diff.strip():
        raise Stop(1, f"the diff {base_sha[:12]}...{head[:12]} is empty")

    cuts: list = []
    title, title_note = cut(str(pr.get("title") or ""), TITLE_MAX, "title", cuts)
    body, body_note = cut(str(pr.get("body") or ""), BODY_MAX, "body", cuts)
    kept = [cut(c, COMMENT_MAX, f"comment {i}", cuts) for i, c in enumerate(mine, 1)]
    text = "\n".join([title, body, *(c for c, _ in kept)])
    cfg = egress_screen.load_config(KIT)
    cfg["boundary"] = "client"  # the allow list alone lets the text through to the target
    held = [f"text {r}" for r in egress_screen.screen_text(text, TARGET, cfg)]
    held += [f"diff {r}" for r in egress_screen.screen_text(diff, TARGET, cfg)]
    if held:
        raise Stop(1, "held by the egress screen: " + ", ".join(held))

    parts = [read(PROMPT_PATH).rstrip(), "", read(FRAME_PATH).strip(), "",
             f"Pull request #{number} of {repo}: head {head}, base {default} at {base_sha}, merge base {merge_base}.",
             "", "## Title", "", fence(title, "text"), title_note, "## Body", "", fence(body, "text"), body_note,
             f"## Comments by the repository owner ({len(mine)}; {left_out} by others left out)", ""]
    for i, (c, note) in enumerate(kept, 1):
        parts += [f"### Comment {i}", "", fence(c, "text"), note]
    parts += [f"## Diff ({base_sha}...{head})", "", fence(diff, "diff"), ""]
    prompt = "\n".join(parts)
    state = {"pull_request": number, "repository": repo, "head": head, "base": default, "base_sha": base_sha,
             "merge_base": merge_base, "label_set_by": d["setter"], "label_set_at": d["set_at"],
             "prompt_sha256": sha256(prompt), "text_sha256": sha256(text), "diff_sha256": sha256(diff), "cut": cuts,
             "comments_in": len(mine), "comments_left_out": left_out, "prompt_file": "tools/review/prompt.md",
             "frame_file": "tools/review/ci_frame.md",
             "diff_read": f"GET {compare} with {DIFF_ACCEPT}, two full SHAs, no branch name"}
    write_new(os.path.join(INPUT_DIR, "prompt.md"), prompt)
    write_new(os.path.join(STATE_DIR, "state.json"), json.dumps(state, indent=2, sort_keys=True) + "\n")
    print(f"ci-review: input written for #{number} at {head}: prompt {len(prompt)} characters, diff {len(diff)}, "
          f"{len(mine)} comments of the owner's in, {left_out} by others left out, cut: {', '.join(cuts) or 'none'}")
    return 0


def schema_errors(value, schema: dict, where: str = "$") -> list:
    """The places where value breaks the subset of JSON Schema that SCHEMA uses; names places, never values."""
    kind = schema.get("type")
    ok = {"object": isinstance(value, dict), "array": isinstance(value, list), "string": isinstance(value, str),
          "integer": isinstance(value, int) and not isinstance(value, bool)}.get(kind, True)
    if not ok:
        return [f"{where} is not of type {kind}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{where} is not one of {schema['enum']}"]
    errors = []
    if kind == "object":
        errors += [f"{where} has no {k!r}" for k in schema.get("required", []) if k not in value]
        for k, sub in schema.get("properties", {}).items():
            if k in value:
                errors += schema_errors(value[k], sub, f"{where}.{k}")
    if kind == "array" and "items" in schema:
        for i, item in enumerate(value):
            errors += schema_errors(item, schema["items"], f"{where}[{i}]")
    return errors


def check_run(entries) -> tuple:
    """(result, init) of a clean run, from the execution file's messages; else Stop(1) with why."""
    if not isinstance(entries, list):
        keys = sorted(entries) if isinstance(entries, dict) else []
        raise Stop(1, f"the execution file has an unknown shape: a {type(entries).__name__}, keys {keys}")
    for i, e in enumerate(entries):
        if not isinstance(e, dict):
            raise Stop(1, f"the execution file has an unknown shape: entry {i} is a {type(e).__name__}")
    results = [e for e in entries if e.get("type") == "result"]
    if not results:
        raise Stop(1, "the execution file holds no result message")
    result = results[-1]
    init = next((e for e in entries if e.get("type") == "system" and e.get("subtype") == "init"), {})
    if result.get("is_error") is not False:
        raise Stop(1, "the result's is_error is set (or missing)")
    if result.get("subtype") != "success":
        raise Stop(1, f"the result's subtype is {str(result.get('subtype'))[:40]!r}, not 'success'")
    denials = result.get("permission_denials")
    if not isinstance(denials, list) or denials:
        size = f" of {len(denials)}" if isinstance(denials, (list, str, dict)) else ""
        raise Stop(1, f"permission_denials is not an empty list (a {type(denials).__name__}{size})")
    for e in entries:
        content = dig(e, "message", "content") if e.get("type") == "assistant" else None
        for call in content if isinstance(content, list) else []:  # a message that is a string holds no call
            if not isinstance(call, dict) or call.get("type") != "tool_use":
                continue
            name = str(call.get("name"))[:60]
            if dig(call, "input", "run_in_background"):
                raise Stop(1, f"a {name} call asked for the background")
            if name not in TOOLS_ALLOWED:
                raise Stop(1, f"a tool call the form does not allow: {name}")
    answer = result.get("structured_output")
    if not isinstance(answer, dict):
        raise Stop(1, "the result holds no structured output")
    errors = schema_errors(answer, SCHEMA)
    if errors:
        raise Stop(1, f"the structured output fails SCHEMA: {'; '.join(errors[:3])}")
    usage = result.get("modelUsage")
    models = sorted(usage) if isinstance(usage, dict) else []
    if not models:
        raise Stop(1, "the result names no model id (modelUsage)")
    if MODEL not in models:
        raise Stop(1, f"the pinned model {MODEL} is not among the models used ({', '.join(models)[:200]})")
    return result, init


def cmd_receipt(env) -> int:
    try:
        state = json.loads(read(os.path.join(STATE_DIR, "state.json")))
    except (OSError, ValueError) as exc:  # prepare did not run or did not finish in this job
        raise Stop(1, f"no state of prepare in {STATE_DIR}: {exc.__class__.__name__}") from exc
    path = env.get("EXECUTION_FILE", "")
    try:
        raw = read(path)
    except OSError as exc:  # the model step wrote no file, or named none
        raise Stop(1, f"no execution file at {path!r}: {exc.__class__.__name__}") from exc
    try:
        entries = json.loads(raw)
    except ValueError as exc:  # a cut or garbled file: no answer
        raise Stop(1, f"the execution file is not JSON: {exc.__class__.__name__}") from exc
    result, init = check_run(entries)
    answer, head = result["structured_output"], full_sha(state.get("head"), "head in the state of prepare")
    receipt = {k: v for k, v in state.items() if k not in ("head", "comments_in")}  # the input's names and hashes
    receipt.update({
        "sha": head, "source": "ci", "ts": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_requested": MODEL, "models": sorted(result["modelUsage"]), "cost_usd": result.get("total_cost_usd"),
        "duration_ms": result.get("duration_ms"), "num_turns": result.get("num_turns"),
        "verdict": effective_verdict(answer["verdict"], answer["findings"]), "verdict_as_answered": answer["verdict"],
        "summary": answer["summary"], "findings": answer["findings"],
        "run_id": env.get("GITHUB_RUN_ID"), "run_attempt": env.get("GITHUB_RUN_ATTEMPT"),
        "workflow_sha": env.get("GITHUB_WORKFLOW_SHA"),
        "claude_code_version": init.get("claude_code_version"), "model_reported": init.get("model"),
    })
    rpath = os.path.join(RECEIPT_DIR, f"{head}.json")
    write_new(rpath, json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    cost = receipt["cost_usd"]
    print(f"ci-review: {receipt['verdict']} ({len(answer['findings'])} findings) model {', '.join(receipt['models'])}, "
          f"{f'${cost:.2f}' if isinstance(cost, (int, float)) else 'cost n/a'}; reviewed "
          f"{str(receipt['base_sha'])[:12]}...{head[:12]} of pull request #{receipt['pull_request']}; receipt {rpath}")
    for f in answer["findings"]:
        print(f"  {f['severity']:<7} {f['file']}:{f['line']}  {f['summary']}")
    return 0


def found_or_none(path: str):
    """The forge's object at path, or None on a 404; any other failed read stops."""
    try:
        return gh_json(path)
    except Stop as stop:
        if "(HTTP 404)" not in stop.msg:
            raise
        return None


def cmd_environment(env) -> int:
    """GET only, run by the owner with his login from a checkout of this repository: does the environment LABEL
    accept the one branch main alone, and does the token lie in it and nowhere another workflow could read it?"""
    named = r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
    if "GH_REPO" in env:  # gh would read that repository, and exit 0 would not bind to this one
        raise Stop(2, "environment: GH_REPO is set; it points gh at another repository and must be unset")
    asked = env.get("GITHUB_REPOSITORY", "{owner}/{repo}")  # unset: gh fills it from the checkout
    if "GITHUB_REPOSITORY" in env and not re.fullmatch(named, asked):
        raise Stop(2, "GITHUB_REPOSITORY is malformed (it must be owner/name)")
    try:  # resolved once, before any other read; every later read uses this name, never the placeholder
        repo = dig(gh_json(f"repos/{asked}"), "full_name")
    except Stop as stop:
        raise Stop(2, f"environment: the repository read failed: {stop.msg}") from stop
    if not isinstance(repo, str) or not re.fullmatch(named, repo):
        raise Stop(2, f"environment: the repository read of repos/{asked} names no owner/name")
    print(f"repository: {repo}")
    path = f"repos/{repo}/environments/{LABEL}"
    try:
        found = found_or_none(path)
        policy = dig(found, "deployment_branch_policy")
        custom = isinstance(policy, dict) and policy.get("custom_branch_policies") is True \
            and policy.get("protected_branches") is False
        alone = False
        if custom:
            got = gh_json(f"{path}/deployment-branch-policies?per_page=100")
            items = got.get("branch_policies")
            alone = got.get("total_count") == 1 and isinstance(items, list) \
                and [(dig(p, "type"), dig(p, "name")) for p in items] == [("branch", "main")]
        repo_secret = found_or_none(f"repos/{repo}/actions/secrets/{SECRET}")  # the forge never returns a value
        bot_secret = found_or_none(f"repos/{repo}/dependabot/secrets/{SECRET}")
        env_secret = found_or_none(f"{path}/secrets/{SECRET}")
    except Stop as stop:  # any read but a 404 of the environment or a secret: no answer at all
        raise Stop(2, f"environment: the read failed: {stop.msg}") from stop
    checks = [(found is not None, f"the environment {LABEL} exists"),
              (custom, "its deployment branches are a custom policy (not protected branches, not every branch)"),
              (alone, "that policy allows the one branch main and nothing else"),
              (repo_secret is None, f"no repository secret {SECRET}, which every workflow on any branch could read"),
              (bot_secret is None, f"no Dependabot secret {SECRET}, which a run started by Dependabot reads"),
              (dig(env_secret, "name") == SECRET, f"the environment {LABEL} holds the secret {SECRET}")]
    for ok, what in checks:
        print(f"{'ok' if ok else 'FAIL'}: {what}")
    return 0 if all(ok for ok, _ in checks) else 1


VERBS = {"decide": cmd_decide, "prepare": cmd_prepare, "receipt": cmd_receipt, "environment": cmd_environment}


def main(argv: list, env=None) -> int:
    if len(argv) != 1 or argv[0] not in VERBS:
        print(f"usage: ci_review.py {'|'.join(VERBS)}")
        return 2
    try:
        return VERBS[argv[0]](os.environ if env is None else env)
    except Stop as stop:
        print(f"ci-review: {stop.msg}")
        return stop.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
