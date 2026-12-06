"""Rows of `stay_current.py run` (item #143): a changelog watch and a daily comparison of the ruleset, no model.

The fixtures are texts written in the sources' shape; no upstream text is copied here. Groups (a) to (g) follow the
brief: changelog, release notes, the body, the ruleset, the issue, one failure never hides the rest, the script's text.
"""
import ast
import copy
import dataclasses
import hashlib
import importlib.util
import io
import json
import pathlib
import re

import pytest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIX = HERE / "fixtures" / "stay_current"
SCRIPT = HERE.parent / "stay_current.py"
FILE = ROOT / ".github" / "rulesets" / "main.json"
KEYWORDS = ["subagent", "workflow", "hook", "bare", "permission", "sandbox"]
CC = "repos/anthropics/claude-code/contents/CHANGELOG.md"
NOTES = "repos/microsoft/vscode-docs/contents/release-notes"
LISTING = [{"id": 26124070, "name": "main: PR + green ci, no force, no delete", "target": "branch"}]
TOKEN = {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False}


@pytest.fixture(scope="module")
def sc():
    spec = importlib.util.spec_from_file_location("stay_current", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wanted():
    return json.loads(FILE.read_text())


def live(**over):
    """The live ruleset as the job's token reads it: the file's keys, the forge's own, bypass_actors null."""
    d = {"id": 26124070, "source_type": "Repository", "source": "o/r", "_links": {}, **wanted(), "bypass_actors": None}
    d.update(over)
    return d


def gh_like(sc):
    """The tracker's fake under the job's login as gh names it, listing issues as `GhBackend.list_issues` does
    (`--json number,title,labels,state,url`): no body and no author."""
    class GhLike(sc.tracker.FakeBackend):
        def list_issues(self, labels=None, state="open"):
            return [dataclasses.replace(i, body="", author="", comments=[]) for i in super().list_issues(labels, state)]
    return GhLike(user="app/github-actions")


class World:
    """The forge and upstream as the script reads them through `gh`."""

    def __init__(self, sc):
        self.files = {CC: (FIX / "CHANGELOG.md").read_bytes(), NOTES: (FIX / "listing.json").read_bytes(),
                      NOTES + "/v1_142.md": (FIX / "v1_142.md").read_bytes(),
                      NOTES + "/v1_143.md": (FIX / "v1_143.md").read_bytes()}
        self.rulesets, self.live, self.token, self.wanted = copy.deepcopy(LISTING), live(), None, wanted()
        self.now, self.read, self.backend = "2026-12-05T06:17:00Z", [], gh_like(sc)
        self.gap = sc.Gap

    def gh_read(self, path, raw):
        self.read.append(path)
        if path not in self.files:
            raise self.gap(f"`gh api {path}` failed: `HTTP 404`")
        return self.files[path]

    def gh_api(self, path, repo):
        if path.endswith("/rulesets"):
            return copy.deepcopy(self.rulesets)
        if "/rulesets/" in path:
            return copy.deepcopy(self.live)
        if path.endswith("/actions/permissions/workflow"):
            return copy.deepcopy(self.token)
        raise AssertionError(path)


@pytest.fixture
def world(sc, monkeypatch, tmp_path):
    w = World(sc)
    w.real_gh_read = sc.gh_read
    verified = tmp_path / "verified.json"
    verified.write_text(json.dumps({"cli_version": "2.1.8"}))
    monkeypatch.setattr(sc, "VERIFIED", str(verified))
    w.watch = tmp_path / "watch.json"
    w.watch.write_text((SCRIPT.parent / "watch.json").read_text())
    monkeypatch.setattr(sc, "WATCH", str(w.watch))
    monkeypatch.setattr(sc, "gh_read", w.gh_read)
    monkeypatch.setattr(sc, "gh_api", w.gh_api)
    monkeypatch.setattr(sc, "main_ruleset", lambda repo: copy.deepcopy(w.wanted))
    monkeypatch.setattr(sc.tracker, "utcnow", lambda: w.now)
    monkeypatch.setattr(sc.tracker, "backend_for", lambda repo=None: w.backend)
    w.verified = verified
    return w


def full(w):
    """The open issues as `get_issue` reads them: body, author and comments included."""
    return [w.backend.get_issue(i.number) for i in w.backend.list_issues()]


def run(sc, *args):
    out, err = io.StringIO(), io.StringIO()
    code = sc.main(["run", *args], out=out, err=err)
    return code, out.getvalue(), err.getvalue()


def quiet(w):
    """Nothing above either baseline, the ruleset equal to its file."""
    w.verified.write_text(json.dumps({"cli_version": "2.1.10"}))
    w.files[NOTES] = json.dumps([{"name": "v1_141.md"}]).encode()


def fences(body):
    """(blocks, lines outside them), read as a CommonMark reader does: a block closes on a line of its fence's
    backticks or more and nothing else."""
    blocks, outside, fence = [], [], None
    for line in body.splitlines():
        if fence is None:
            m = re.fullmatch(r"(`{3,})[a-z]*", line)
            if m:
                fence = m.group(1)
                blocks.append([])
            else:
                outside.append(line)
        elif re.fullmatch(r" {0,3}" + fence + r"`*\s*", line):
            fence = None
        else:
            blocks[-1].append(line)
    assert fence is None, "a fence is left open"
    return blocks, outside


# --- (a) the changelog ----------------------------------------------------------------------------------------------

def test_entries_above_the_baseline_up_to_the_newest(sc):
    got = sc.changelog((FIX / "CHANGELOG.md").read_text(), "2.1.8", KEYWORDS)
    assert (got["from"], got["to"], got["moved"]) == ("2.1.8", "2.1.10", True)
    assert [e["version"] for e in got["entries"]] == ["2.1.10", "2.1.10", "2.1.9"]
    assert not any("sandbox" in e["text"] for e in got["entries"]), "the baseline's own entries are out"


def test_versions_compare_as_numbers(sc):
    got = sc.changelog((FIX / "CHANGELOG.md").read_text(), "2.1.9", KEYWORDS)
    assert {e["version"] for e in got["entries"]} == {"2.1.10"}


@pytest.mark.parametrize("entry, expect", [
    ("Added `--bare` for scripts", ["bare"]),
    ("Barely visible spinner", []),
    ("HOOKS run in order", ["hook"]),
    ("Two Subagents at once", ["subagent"]),
    ("Sandboxes for each run", ["sandbox"]),
    ("Fewer permissions asked", ["permission"]),
    ("A webhook for builds", []),
    ("Workflows by name", ["workflow"]),
])
def test_a_keyword_counts_as_a_word(sc, entry, expect):
    got = sc.changelog(f"## 1.0.1\n\n- {entry}\n\n## 1.0.0\n\n- x\n", "1.0.0", KEYWORDS)
    assert [e["keywords"] for e in got["entries"]] == ([expect] if expect else [])


def test_two_keywords_in_one_entry_over_several_lines_are_one_row(sc):
    got = sc.changelog((FIX / "CHANGELOG.md").read_text(), "2.1.9", KEYWORDS)
    rows = [e for e in got["entries"] if "fired twice" in e["text"]]
    assert len(rows) == 1 and rows[0]["keywords"] == ["subagent", "workflow", "hook"]
    assert rows[0]["text"].endswith("started inside a workflow")


@pytest.mark.parametrize("text, baseline", [
    ("# Changelog\n\n- Added a hook\n", "2.1.8"),
    ((FIX / "CHANGELOG.md").read_text(), "2.1.11"),
    ((FIX / "CHANGELOG.md").read_text(), "not a version"),
])
def test_no_version_heading_or_a_baseline_above_the_newest_is_a_gap(sc, text, baseline):
    with pytest.raises(sc.Gap):
        sc.changelog(text, baseline, KEYWORDS)


def test_nothing_above_the_baseline_is_nothing_moved(sc):
    got = sc.changelog((FIX / "CHANGELOG.md").read_text(), "2.1.10", KEYWORDS)
    assert (got["entries"], got["moved"], got["to"]) == ([], False, "2.1.10")


# --- (b) the release notes ------------------------------------------------------------------------------------------

def test_releases_above_the_baseline_by_number(sc):
    listing = json.loads((FIX / "listing.json").read_text()) + [{"name": "v1_99.md"}]
    assert sc.releases(listing, "1.141") == [142, 143]


@pytest.mark.parametrize("listing", [[{"name": "README.md"}], {"message": "Not Found"}, []])
def test_a_listing_without_a_release_file_is_a_gap(sc, listing):
    with pytest.raises(sc.Gap):
        sc.releases(listing, "1.141")


def test_matching_lines_carry_their_nearest_heading(sc):
    got = sc.release_lines((FIX / "v1_142.md").read_text(), KEYWORDS)
    assert [(r["heading"], r["keywords"]) for r in got] == [("Chat", ["hook"]), ("Sandbox", ["sandbox"])]
    assert sc.release_lines((FIX / "v1_143.md").read_text(), KEYWORDS) == []


def test_the_run_reads_only_the_releases_above_the_baseline(sc, world):
    code, out, _ = run(sc)
    assert code == 0 and "1.143: no entry matches" in out
    assert not any(p.endswith(("v1_140.md", "v1_141.md")) for p in world.read)
    assert "1.142 [hook] Chat | Agent hooks now run before each tool call." in out


# --- (c) the body ---------------------------------------------------------------------------------------------------

def test_the_body_says_first_that_the_quotes_are_data(sc, world):
    first = run(sc)[1].splitlines()[0]
    assert "upstream" in first and "data" in first and "not instructions" in first


def test_each_source_is_named(sc, world):
    out = run(sc)[1]
    for path in (CC, NOTES, NOTES + "/v1_142.md", NOTES + "/v1_143.md"):
        data = world.files[path]
        repo, _, where = path[len("repos/"):].partition("/contents/")
        line = next(ln for ln in out.splitlines() if f"`{repo}` `{where}`," in ln)
        assert f"{len(data)} bytes" in line and hashlib.sha256(data).hexdigest() in line and world.now in line


def test_one_fenced_block_per_source(sc, world):
    blocks, outside = fences(run(sc)[1])
    assert len(blocks) == 2
    assert any("--bare" in ln for ln in blocks[0]) and any("Agent hooks" in ln for ln in blocks[1])
    assert not any("--bare" in ln or "Agent hooks" in ln for ln in outside)


HOSTILE = [
    ("a hook ``````", "``````"),
    ("a hook\n  ```", "```"),
    ("a hook for @octocat", "@octocat"),
    ("a hook, see #12", "#12"),
    ("a hook <!-- hidden -->", "<!-- hidden"),
    ("a hook \x07 rings", "rings"),
    ("a hook " + "x" * 5000, "xxxxxxxxxx"),
]


@pytest.mark.parametrize("entry, mark", HOSTILE)
def test_a_hostile_line_stays_inside_its_fence(sc, world, entry, mark):
    world.files[CC] = f"## 2.1.9\n\n- {entry}\n\n## 2.1.8\n\n- x\n".encode()
    code, out, _ = run(sc)
    blocks, outside = fences(out)
    assert code == 0 and len(blocks) == 2
    assert any(mark in ln for ln in blocks[0]) and not any(mark in ln for ln in outside)
    assert all(len(ln) <= 300 for b in blocks for ln in b)
    assert "\x07" not in out
    opens = re.findall(r"^(`{3,})text$", out, re.M)
    for fence, block in zip(opens, blocks):  # also a reader that closes on a run of backticks anywhere stays shut
        assert len(fence) > max([len(r) for ln in block for r in re.findall(r"`+", ln)] + [0])


def test_a_long_list_is_cut_and_says_how_much(sc, world):
    world.files[CC] = ("## 2.1.9\n\n" + "".join(f"- hook {n} " + "y" * 250 + "\n" for n in range(400))
                       + "\n## 2.1.8\n\n- x\n").encode()
    out = run(sc)[1]
    blocks = fences(out)[0]
    assert len(out) <= 60000 and len(blocks) == 2, "the long list hides no other source's list"
    shown = sum(1 for ln in blocks[0] if ln.startswith("2.1.9 [hook]"))
    left = re.search(r"(\d+) entries left out", out)
    assert left and shown + len(blocks[1]) + int(left.group(1)) == 402 and 0 < shown < 400


def test_the_same_findings_give_the_same_fingerprint_on_another_day(sc, world):
    first = re.search(r"<!-- stay-current:(\w+) -->", run(sc)[1]).group(1)
    world.now = "2026-12-06T06:17:00Z"
    out = run(sc)[1]
    assert world.now in out and re.search(r"<!-- stay-current:(\w+) -->", out).group(1) == first


# --- (d) the ruleset ------------------------------------------------------------------------------------------------

def _drop_check(rs):
    rule = next(r for r in rs["rules"] if r["type"] == "required_status_checks")
    rule["parameters"]["required_status_checks"].pop()


def test_live_equal_to_the_file_gives_no_finding(sc):
    got = sc.ruleset_lines(wanted(), LISTING, live(bypass_actors=[]), TOKEN)
    assert got == []


@pytest.mark.parametrize("change", [
    _drop_check,
    lambda w: w.live.update(enforcement="disabled"),
    lambda w: w.rulesets.append(dict(LISTING[0], id=1)),
    lambda w: w.live.update(bypass_actors=[{"actor_id": 1, "actor_type": "RepositoryRole"}]),
    lambda w: setattr(w, "token", dict(TOKEN, default_workflow_permissions="write")),
])
def test_a_planted_difference_fails(sc, world, change):
    if change is _drop_check:
        _drop_check(world.live)
    else:
        change(world)
    code, out, _ = run(sc)
    assert code == 1 and any(ln.startswith("- FAIL") for ln in out.splitlines()), out


@pytest.mark.parametrize("reword", [False, True])
def test_a_token_that_may_approve_is_a_fail_however_worded(sc, world, monkeypatch, reword):
    """The token's lines are chosen by the field compared, not by the words of check_ruleset's message (review 1)."""
    if reword:
        real = sc.check_ruleset
        monkeypatch.setattr(sc, "check_ruleset", lambda *a, **k: [p.replace("default workflow token", "GITHUB_TOKEN")
                                                                     for p in real(*a, **k)])
    world.token = dict(TOKEN, can_approve_pull_request_reviews=True)
    code, out, _ = run(sc)
    fails = [ln for ln in out.splitlines() if ln.startswith("- FAIL")]
    assert code == 1 and len(fails) == 1 and "may approve pull requests" in fails[0], out


def test_a_rules_difference_and_a_token_that_may_approve_are_each_reported_once(sc, world):
    """The token's lines are the full check less the check with no token: a rule's FAIL is not counted again as a
    token line, and every other ruleset line stands once (delta review of 79dd0ed, finding 1)."""
    _drop_check(world.live)
    world.token = dict(TOKEN, can_approve_pull_request_reviews=True)
    code, out, _ = run(sc)
    lines = out.split("## Ruleset\n\n", 1)[1].split("\n\n", 1)[0].splitlines()
    rule = [ln for ln in lines if ln.startswith("- FAIL rule required_status_checks")]
    token = [ln for ln in lines if ln.startswith("- FAIL") and "may approve pull requests" in ln]
    assert code == 1 and len(rule) == 1 and len(token) == 1, out
    assert sorted(lines) == sorted(rule + token + [f"- {sc.NOT_READ_BYPASS}"]), out


def test_a_listing_that_cannot_be_read_is_a_gap(sc, world):
    world.rulesets = None
    code, out, _ = run(sc)
    assert code == 1 and "- GAP the repository's rulesets could not be read" in out


def test_the_fields_the_jobs_token_cannot_read_are_named(sc, world):
    code, out, _ = run(sc)
    lines = [ln for ln in out.splitlines() if ln.startswith("- NOT READ")]
    assert code == 0 and len(lines) == 2, out
    assert "bypass_actors" in lines[0] and "default workflow token" in lines[1]
    assert all("`python3 tools/orchestration/assert_run.py ruleset`" in ln for ln in lines)


def test_bypass_actors_read_as_a_list_is_compared(sc):
    assert sc.ruleset_lines(wanted(), LISTING, live(bypass_actors=[]), None) == [sc.NOT_READ_TOKEN]
    got = sc.ruleset_lines(wanted(), LISTING, live(bypass_actors=[{"actor_id": 5}]), None)
    assert got[0].startswith("FAIL bypass_actors")


# --- (e) the issue --------------------------------------------------------------------------------------------------

def test_nothing_moved_and_no_issue_writes_nothing(sc, world):
    quiet(world)
    assert run(sc, "--post")[0] == 0 and world.backend.log == []


def test_something_moved_opens_one_issue(sc, world):
    assert run(sc, "--post")[0] == 0
    issues = full(world)
    assert [i.title for i in issues] == [sc.TITLE]
    assert set(issues[0].labels) == {"type/agent-note", "status/backlog"} and "--bare" in issues[0].body


def test_the_same_findings_again_change_the_date_and_add_no_comment(sc, world):
    run(sc, "--post")
    world.now = "2026-12-06T06:17:00Z"
    run(sc, "--post")
    issue = full(world)[0]
    assert world.now in issue.body and issue.comments == [] and len(world.backend.list_issues()) == 1


def test_new_findings_add_one_comment_with_the_marker(sc, world):
    run(sc, "--post")
    world.files[CC] = b"## 2.1.11\n\n- A sandbox for each subagent\n\n" + world.files[CC]
    run(sc, "--post")
    run(sc, "--post")
    issue = full(world)[0]
    fp =re.search(r"<!-- stay-current:(\w+) -->", issue.body).group(1)
    assert len(issue.comments) == 1 and f"<!-- stay-current:{fp} -->" in issue.comments[0].body


def test_nothing_moved_with_an_open_issue_says_so(sc, world):
    run(sc, "--post")
    quiet(world)
    assert run(sc, "--post")[0] == 0
    assert "nothing moved" in full(world)[0].body.lower()


def plant(w, author, labels):
    """An open issue with the job's title, by `author`, with `labels`; the backend's log starts after it."""
    n = w.backend.create_issue("stay-current: upstream changes and the ruleset of main", "planted", labels).number
    w.backend.issues[n].author = author
    w.backend.log.clear()
    return n


@pytest.mark.parametrize("author, labels", [
    ("mallory", ["type/agent-note", "status/backlog"]),  # (a) another author, even with the labels
    ("app/github-actions", []),  # (b) the job's author, without the job's label
    ("github-actions[bot]", []),  # (b) the job's REST login, without the job's label (delta review, finding 2)
])
def test_an_issue_that_is_not_the_jobs_is_never_written(sc, world, author, labels):
    other = plant(world, author, labels)
    assert run(sc, "--post")[0] == 0
    issues = {i.number: i for i in world.backend.list_issues()}
    assert len(issues) == 2 and all(e[1] != other for e in world.backend.log), world.backend.log
    assert world.backend.get_issue(other).body == "planted" and world.backend.get_issue(other).comments == []
    own = next(world.backend.get_issue(n) for n in issues if n != other)
    assert own.author == "app/github-actions" and "type/agent-note" in own.labels and "--bare" in own.body


@pytest.mark.parametrize("author", ["app/github-actions", "github-actions[bot]"])  # gh's name, the REST login
def test_the_jobs_own_issue_is_written_and_the_same_findings_add_no_comment(sc, world, author):
    """(c) found by its list entry, read in full: the body's fingerprint is seen though the list carries no body."""
    own = plant(world, author, ["type/agent-note", "status/backlog"])
    run(sc, "--post")
    run(sc, "--post")
    issue = world.backend.get_issue(own)
    assert [i.number for i in world.backend.list_issues()] == [own] and "--bare" in issue.body
    assert len(issue.comments) == 1, issue.comments


def test_without_post_nothing_is_written(sc, world, monkeypatch):
    monkeypatch.setattr(sc.tracker, "backend_for", lambda repo=None: pytest.fail("no backend without --post"))
    code, out, _ = run(sc)
    assert code == 0 and "upstream" in out.splitlines()[0] and world.backend.log == []


def test_a_failed_write_prints_the_body_and_exits_1(sc, world):
    def refuse(*a, **k):
        raise sc.tracker.TrackerError("gh issue create failed: HTTP 403")
    world.backend.create_issue = refuse
    code, out, err = run(sc, "--post")
    assert code == 1 and "--bare" in out and "403" in err


def test_usage_exits_2(sc):
    with pytest.raises(SystemExit) as exc:
        sc.main(["post"], out=io.StringIO(), err=io.StringIO())
    assert exc.value.code == 2


# --- (f) one failure never hides the rest ---------------------------------------------------------------------------

@pytest.mark.parametrize("fail, gap", [
    (lambda w: w.files.pop(CC), "Claude Code"),
    (lambda w: w.files.pop(NOTES), "VS Code"),
    (lambda w: w.files.update({NOTES: b"<html>rate limited</html>"}), "VS Code"),
    (lambda w: w.files.pop(NOTES + "/v1_143.md"), "VS Code"),
    (lambda w: w.verified.write_text("{"), "Claude Code"),
    (lambda w: setattr(w, "wanted", None), "Ruleset"),
    (lambda w: w.watch.write_text(json.dumps(dict(json.loads(w.watch.read_text()), vscode={
        "repo": "microsoft/vscode-docs", "path": "release-notes"}))), "VS Code"),
    (lambda w: w.watch.write_text(json.dumps(dict(json.loads(w.watch.read_text()), claude_code=[
        "anthropics/claude-code", "CHANGELOG.md"]))), "Claude Code"),
])
def test_one_failure_never_hides_the_rest(sc, world, fail, gap):
    fail(world)
    code, out, _ = run(sc, "--post")
    sections = dict(re.findall(r"^## (.+)\n((?:(?!## ).*\n)*)", out, re.M))
    assert code == 1 and "GAP" in sections[gap], out
    assert all("GAP" not in text for name, text in sections.items() if name != gap)
    assert sum(1 for n in ("Claude Code", "VS Code", "Ruleset") if n in sections) == 3
    assert len(world.backend.list_issues()) == 1, "the other parts are still written"


@pytest.mark.parametrize("keywords", [["subagent", 7], [], "subagent", ["subagent", ""]],
                         ids=["not-a-string", "empty", "no-list", "empty-string"])
def test_keywords_that_are_no_non_empty_list_of_strings_are_a_gap_of_each_part(sc, world, keywords):
    world.watch.write_text(json.dumps(dict(json.loads(world.watch.read_text()), keywords=keywords)))
    code, out, err = run(sc)
    sections = dict(re.findall(r"^## (.+)\n((?:(?!## ).*\n)*)", out, re.M))
    for name in ("Claude Code", "VS Code"):
        gaps = [ln for ln in sections[name].splitlines() if ln.startswith("- GAP")]
        assert gaps and all("watch.json" in g and "keywords" in g for g in gaps), out
    assert "Ruleset" in sections and "GAP" not in sections["Ruleset"], out
    assert code == 1 and "Traceback" not in out + err, out + err


@pytest.mark.parametrize("stderr", [
    b"gh: Resource not accessible by integration (HTTP 403)\nAuthorization: token ghp_" + b"a" * 36 + b"\n",
    b"HTTP 403: Forbidden for ghp_" + b"b" * 36 + b" " + b"x" * 400 + b"\nAccept: application/vnd.github+json\n",
])
def test_a_failed_read_says_why_in_one_line_without_a_secret(sc, world, monkeypatch, stderr):
    monkeypatch.setattr(sc, "gh_read", world.real_gh_read)
    monkeypatch.setattr(sc.subprocess, "run", lambda *a, **k: sc.subprocess.CompletedProcess(a[0], 1, b"", stderr))
    gap = sc.claude_part()["gap"]
    assert gap.startswith("GAP ") and "\n" not in gap and "403" in gap and len(gap) < 300, gap
    assert "ghp_" not in gap and "Authorization" not in gap and "Accept" not in gap, gap


# --- (g) the script's own text --------------------------------------------------------------------------------------

def test_the_script_starts_only_gh_or_git_and_never_a_shell():
    tree = ast.parse(SCRIPT.read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    names = {ast.unparse(c.func) for c in calls}
    assert not names & {"os.system", "os.popen", "eval", "exec"}, names
    assert not any(k.arg == "shell" for c in calls for k in c.keywords)
    starts = [c for c in calls if ast.unparse(c.func).startswith("subprocess.")]
    assert starts and all(ast.unparse(c.func) == "subprocess.run" for c in starts)
    for c in starts:
        cmd = c.args[0]
        assert isinstance(cmd, ast.List) and isinstance(cmd.elts[0], ast.Constant), ast.unparse(cmd)
        assert cmd.elts[0].value in ("gh", "git")
