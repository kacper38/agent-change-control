"""Rows of agent-approval-check (item #107, Phase 2 plan step 2.2; section 6 line 9, the script of our own).

Agent work: the pull request's opener, or any commit's author or committer, by login or address, is in the key
`identity` (criterion 4 of #107). An approval counts by the tracker's `counted_approval` (tracker 0.4.0, item #106),
judged against the current head, so the gate and `owner done` read one rule."""

import dataclasses
import importlib.util
import json
import pathlib

import pytest

HERE = pathlib.Path(__file__).resolve().parent
HEAD = "c" * 40
OLD = "b" * 40
APP = "agent-x[bot]"
APP_MAIL = "1+agent-x[bot]@users.noreply.github.com"
BOX_MAIL = "agent-box@box.invalid"
MACHINE = "agent-machine"  # an identity login without `[bot]`: a machine user
IDENT = {"logins": [APP, "claude[bot]", MACHINE], "emails": [APP_MAIL, BOX_MAIL]}


def _load():
    spec = importlib.util.spec_from_file_location("approval_check", HERE.parent / "approval_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def ac():
    return _load()


def pr(opener="kacper38", commits=1, base="main", state="open"):
    return {"number": 7, "state": state, "commits": commits, "changed_files": 1, "user": {"login": opener},
            "html_url": "https://github.com/o/r/pull/7", "head": {"sha": HEAD, "ref": "feat/x"},
            "base": {"ref": base, "repo": {"default_branch": "main"}}}


def commit(author="owner@example.com", committer="owner@example.com", author_login="kacper38",
           committer_login="kacper38", sha=HEAD):
    return {"sha": sha, "commit": {"author": {"email": author}, "committer": {"email": committer}},
            "author": {"login": author_login} if author_login else None,
            "committer": {"login": committer_login} if committer_login else None}


# agent work
@pytest.mark.parametrize("kw, opener", [
    ({}, APP),
    ({"author": APP_MAIL}, "kacper38"),
    ({"committer": APP_MAIL}, "kacper38"),
    ({"committer": BOX_MAIL}, "kacper38"),
    ({"author_login": "claude[bot]"}, "kacper38"),
    ({"committer_login": APP}, "kacper38"),
    ({"author": APP_MAIL.upper()}, "kacper38"),
    ({}, "Agent-X[bot]"),
])
def test_agent_work_by_opener_author_or_committer(ac, kw, opener):
    assert ac.agent_work(pr(opener=opener), [commit(**kw)], IDENT)


def test_no_agent_work(ac):
    assert ac.agent_work(pr(commits=2), [commit(), commit(author_login=None, committer_login=None)], IDENT) is None


@pytest.mark.parametrize("listed, count", [(1, 2), (250, 250), (250, 300)])
def test_a_commit_list_cut_short_is_agent_work(ac, listed, count):
    assert "cut short" in ac.agent_work(pr(commits=count), [commit()] * listed, IDENT)


# the approval, through counted_approval
def approval(ac, form="comment", login="kacper38", body=f"/approve {HEAD}", commit_id="", edited=False,
             state="", at="2026-11-30T10:00:00Z", bot=False):
    return ac.tracker.Approval(form, login, bot, at, f"https://github.com/o/r/pull/7#{form}-{login}-{at}",
                               body=body, commit=commit_id, edited=edited, state=state)


def writers(*logins):
    return lambda _pr, login: login in logins


def judge(ac, found, can_write=None, opener=APP, commits=None):
    return ac.judge(pr(opener=opener), commits or [commit()], IDENT, lambda: found,
                    can_write or writers("kacper38"), "2026-11-30T12:00:00Z")


def test_without_agent_work_success_and_no_approval_read(ac):
    def never():
        raise AssertionError("approvals read for a pull request without agent work")
    state, why = ac.judge(pr(), [commit()], IDENT, never, writers(), "2026-11-30T12:00:00Z")
    assert state == "success" and "no agent work" in why


def test_agent_work_without_approval_is_pending(ac):
    state, why = judge(ac, [])
    assert state == "pending" and f"/approve {HEAD}" in why


def test_the_owners_approve_of_the_head_passes(ac):
    state, why = judge(ac, [approval(ac)])
    assert state == "success" and "kacper38" in why and HEAD[:12] in why


def test_an_approving_review_of_the_head_passes(ac):
    assert judge(ac, [approval(ac, form="review", body="", commit_id=HEAD, state="APPROVED")])[0] == "success"


@pytest.mark.parametrize("kw", [
    {"body": f"/approve {HEAD[:12]}"},                       # a short SHA: the action counts it, the tracker not
    {"body": f"/approve {OLD}"},                             # an older head
    {"edited": True},                                        # edited: the action counts it, the tracker not
    {"login": APP},                                          # the App, even typed as a user
    {"login": "claude[bot]"},
    {"login": "someone", "bot": True},                       # any bot
    {"login": "stranger"},                                   # no write access
    {"body": f"/approve {HEAD} please"},                     # not the whole text
    {"form": "review", "body": "", "commit_id": OLD, "state": "APPROVED"},  # a review of an older head
    {"form": "review", "body": "", "commit_id": HEAD, "state": "DISMISSED"},
    {"at": "2026-11-30T13:00:00Z"},                          # written after the judging time
])
def test_what_never_counts(ac, kw):
    assert judge(ac, [approval(ac, **kw)])[0] == "pending"


def test_a_later_request_for_changes_withdraws(ac):
    found = [approval(ac), approval(ac, form="review", body="", commit_id=HEAD, state="CHANGES_REQUESTED",
                                    at="2026-11-30T11:00:00Z")]
    assert judge(ac, found)[0] == "pending"


def test_an_identity_login_never_approves_even_as_a_user_with_write_access(ac):
    found = [approval(ac, login=MACHINE, bot=False)]
    assert judge(ac, found, can_write=writers(MACHINE, "kacper38"))[0] == "pending"


# main(): the forge as a stand-in; no network
class Forge:
    def __init__(self, pr, commits, comments=(), reviews=(), writers=("kacper38",), later=None, files=()):
        self.pr, self.commits, self.comments, self.reviews, self.writers = pr, commits, comments, reviews, writers
        self.files = files
        self.later, self.calls, self.reads = later, [], 0

    def __call__(self, args):
        self.calls.append(args)
        if args[:2] == ["api", "graphql"]:
            node = {"comments": {"pageInfo": {"hasNextPage": False}, "nodes": list(self.comments)},
                    "reviews": {"pageInfo": {"hasNextPage": False}, "nodes": list(self.reviews)}}
            return json.dumps({"data": {"repository": {"pullRequest": node}}})
        path = next(a for a in args if a.startswith("repos/"))
        if path.endswith("/commits?per_page=100"):
            return "".join(json.dumps(c) + "\n" for c in self.commits)
        if path.endswith("/files?per_page=100"):
            return "".join(json.dumps(f) + "\n" for f in self.files)
        if "/collaborators/" in path:
            return ("write" if path.split("/")[-2] in self.writers else "read") + "\n"
        if "/statuses/" in path:
            return "{}"
        self.reads += 1
        return json.dumps(self.later if self.later and self.reads > 1 else self.pr)


def comment(login="kacper38", body=f"/approve {HEAD}", edited=None, typename="User"):
    return {"author": {"login": login, "__typename": typename}, "body": body, "createdAt": "2026-11-30T10:00:00Z",
            "lastEditedAt": edited, "url": "https://github.com/o/r/pull/7#c1"}


def tree(tmp_path, identity=True):
    (tmp_path / ".claude").mkdir()
    cfg = {"boundary": "own", **({"identity": IDENT} if identity else {})}
    (tmp_path / ".claude/guard.json").write_text(json.dumps(cfg))
    return str(tmp_path)


def run(ac, forge, root):
    return ac.main(["--repo", "o/r", "--pr", "7", "--root", root, "--post"], gh=forge)


def status(forge):
    calls = [c for c in forge.calls if any("/statuses/" in a for a in c)]
    assert len(calls) == 1, calls
    assert f"repos/o/r/statuses/{HEAD}" in calls[0] and "context=agent-approval-check" in calls[0]
    return next(a.split("=", 1)[1] for a in calls[0] if a.startswith("state="))


def test_main_pending_then_success(ac, tmp_path):
    root = tree(tmp_path)
    assert run(ac, Forge(pr(opener=APP), [commit()]), root) == 0
    forge = Forge(pr(opener=APP), [commit()])
    run(ac, forge, root)
    assert status(forge) == "pending"
    forge = Forge(pr(opener=APP), [commit()], comments=[comment()])
    run(ac, forge, root)
    assert status(forge) == "success"


def test_main_an_edited_comment_stays_pending(ac, tmp_path):
    forge = Forge(pr(opener=APP), [commit()], comments=[comment(edited="2026-11-30T10:05:00Z")])
    run(ac, forge, tree(tmp_path))
    assert status(forge) == "pending"


def test_main_the_apps_comment_stays_pending(ac, tmp_path):
    forge = Forge(pr(opener=APP), [commit()], comments=[comment(login=APP, typename="Bot")], writers=(APP,))
    run(ac, forge, tree(tmp_path))
    assert status(forge) == "pending"


def test_main_a_human_pull_request_passes_without_reading_approvals(ac, tmp_path):
    forge = Forge(pr(), [commit()])
    run(ac, forge, tree(tmp_path))
    assert status(forge) == "success"
    assert not [c for c in forge.calls if c[:2] == ["api", "graphql"]]


def test_main_a_head_that_moved_during_the_run_gets_no_status(ac, tmp_path, capsys):
    """Review 1 of #107: the commits and approvals read may be of another head than the one posted on."""
    moved = pr(opener=APP)
    moved["head"] = {"sha": OLD, "ref": "feat/x"}
    forge = Forge(pr(opener=APP), [commit()], comments=[comment()], later=moved)
    assert run(ac, forge, tree(tmp_path)) == 0
    assert not [c for c in forge.calls if any("/statuses/" in a for a in c)]
    assert "moved" in capsys.readouterr().out


def test_a_forge_read_with_standard_input_is_refused(ac):
    """Review 1 of #107: the tracker's reader would lose a body sent on stdin through this `gh`."""
    backend = ac.forge_backend(lambda args: "{}", "o/r")
    assert backend._run(["api", "x"]) == "{}"
    with pytest.raises(RuntimeError, match="standard input"):
        backend._run(["api", "graphql"], input_text="query")


def test_main_without_identity_no_status(ac, tmp_path, capsys):
    forge = Forge(pr(opener=APP), [commit()])
    assert run(ac, forge, tree(tmp_path, identity=False)) == 0
    assert forge.calls == [] and "not configured" in capsys.readouterr().out


def test_main_a_pull_request_into_another_branch_gets_no_status(ac, tmp_path):
    forge = Forge(pr(opener=APP, base="feat/y"), [commit()], comments=[comment()])
    run(ac, forge, tree(tmp_path))
    assert not [c for c in forge.calls if any("/statuses/" in a for a in c)]


@pytest.mark.parametrize("bad", ["7 && true", "0", "x"])
def test_main_an_odd_pull_request_number_is_refused(ac, tmp_path, bad):
    forge = Forge(pr(opener=APP), [commit()])
    assert ac.main(["--repo", "o/r", "--pr", bad, "--root", tree(tmp_path), "--post"], gh=forge) == 2
    assert forge.calls == []


def test_the_approval_rule_is_the_trackers(ac):
    tracker_path = (HERE.parents[1] / "tracker" / "tracker.py").resolve()
    assert pathlib.Path(ac.tracker.__file__).resolve() == tracker_path
    assert ac.tracker.counted_approval is ac.counted_approval
    assert dataclasses.is_dataclass(ac.tracker.Approval)


# the owner's dated pause (item #168): agent work that leaves the merge gate alone passes without his approval
UNTIL = "2027-01-29"
ROOT = HERE.parents[2]


def listed(*names, status="modified", previous=None):
    return [{"filename": n, "status": status, **({"previous_filename": previous} if previous else {})}
            for n in names]


@pytest.mark.parametrize("path", [
    "tools/guard/approval_check.py", "tools/guard/decision_line.py", "tools/tracker/tracker.py",
    "tools/orchestration/assert_run.py", "tools/testguard/testguard.py", ".github/workflows/ci.yml",
    ".github/workflows/new.yml", ".github/rulesets/main.json", ".github/approval-pause.json", ".claude/guard.json",
    ".claude/settings.json", ".claude/skills/orchestrate/SKILL.md", "AGENTS.md", "CLAUDE.md", "pyproject.toml",
    "conftest.py", "tools/box/tests/conftest.py", "docs/AGENTS.md", "tools/x/CLAUDE.md",
    "tools/guard/tests/test_approval_check.py", "tools/guard/tests/test_decision_line.py", "tools/tracker/tests/x.py",
    "tools/orchestration/tests/test_assert_run.py", "tools/orchestration/tests/test_assert_run_ruleset.py",
    "tools/review/fresh_review.py", "tools/review/prompt.md", "bin/fresh-review", ".github/hooks/guard.json",
    ".github/instructions/review.instructions.md", "tools/review/tests/test_fresh_review.py", ".github/agents/x.md",
    ".github/copilot-instructions.md", ".claude/agents/code-reviewer.md", "tools/x/pyproject.toml", "pytest.ini",
    ".pytest.ini", "tox.ini", "setup.cfg", "ruff.toml", ".ruff.toml", "tools/x/pytest.ini", "tools/x/.pytest.ini",
    "tools/x/tox.ini", "tools/x/setup.cfg", "tools/x/ruff.toml", "tools/x/.ruff.toml", "tools/rs/Cargo.toml",
    "tools/rs/guard/Cargo.toml", "tools/rs/Cargo.lock", "tools/rs/.cargo/config.toml", ".cargo/config.toml",
    ".claude/settings.local.json", ".github/skills/orchestrate/SKILL.md", "tools/rs/rust-toolchain",
    "tools/rs/rust-toolchain.toml", "tools/rs/clippy.toml", "tools/rs/.clippy.toml", "rust-toolchain.toml",
    ".Claude/settings.local.json", ".CLAUDE/settings.json", "tools/x/claude.md", "tools/rs/cargo.lock",  # review 4
    "Tools/Guard/Approval_Check.py", ".Github/Workflows/ci.yml", "tools/rs/.CARGO/config.toml",
    "tools/rs/rustfmt.toml", "tools/rs/.rustfmt.toml", "tools/rs/deny.toml", "tools/rs/.config/nextest.toml",
    "tools/x/.python-version", "tools/x/uv.toml", "tools/x/uv.lock", "tools/x/requirements.txt",
    "tools/x/requirements-dev.txt", "tools/x/constraints.txt", "tools/x/pytest.toml", "tools/x/.pytest.toml",  # 6
    "tools/x/.python-versions", "tools/x/pylock.toml", "tools/x/poetry.lock", "tools/x/Pipfile", "tools/x/Pipfile.lock",
    "tools/x/requirements.in", "tools/x/requirements-test.txt", "tools/guard/tests/pytest.toml",
])
def test_the_merge_gate(ac, path):
    assert ac.gate_path(path)


@pytest.mark.parametrize("path", [
    "tools/rs/src/main.rs", "tools/guard/guard.py", "tools/scan/secret_scan.py", "tools/orchestration/stay_current.py",
    "tools/review/ci_review.py", "DECISIONS.md", "docs/RULES.md", "README.md", "AGENTS.md.bak",
    "tools/testguardx/a.py", ".github/workflowsx", ".github/approval-pause.json.old", "tools/tracker/trackerx.py",
    "my_conftest.py", "tools/review/tests/test_ci_review.py", "tools/orchestration/stay_current.py",
    ".github/ISSUE_TEMPLATE/task.yml",
])
def test_outside_the_merge_gate(ac, path):
    assert not ac.gate_path(path)


def test_every_gate_entry_has_a_row(ac):
    """A new GATE entry without a row in test_the_merge_gate fails here, so the list and its test stay one."""
    rows = {p for p in test_the_merge_gate.pytestmark[0].args[1]}
    assert all(any(r == g or (g.endswith("/") and r.startswith(g)) for r in rows) for g in ac.GATE)
    assert all(any(r.rsplit("/", 1)[-1] == n and "/" in r for r in rows) for n in ac.GATE_NAMES)  # below the root
    assert all(any(f"/{d}/" in r for r in rows) for d in ac.GATE_DIRS)


@pytest.mark.parametrize("text, until", [
    ('{"until": "2027-01-29"}', UNTIL),
    ('{"until": "2027-01-29", "why": "x"}', UNTIL),
    (None, None),                        # no file
    ("not json", None),
    ('["2027-01-29"]', None),
    ("{}", None),
    ('{"until": 20270129}', None),
    ('{"until": "2027-1-29"}', None),
    ('{"until": "2027-02-30"}', None),   # no such day
    ('{"until": "2027-01-29T00:00"}', None),
])
def test_the_pause_file(ac, tmp_path, text, until):
    if text is not None:
        (tmp_path / ".github").mkdir()
        (tmp_path / ".github/approval-pause.json").write_text(text)
    assert ac.pause_until(str(tmp_path)) == until


@pytest.mark.parametrize("today, stands", [("2027-01-28", True), ("2027-01-29", True), ("2027-01-30", False),
                                           ("2026-12-06", True), ("2028-01-01", False)])
def test_the_pause_ends_by_itself(ac, today, stands):
    assert ac.paused(UNTIL, today) is stands


def test_no_pause_file_no_pause(ac):
    assert not ac.paused(None, "2026-12-06")


@pytest.mark.parametrize("files, changed", [
    (listed("tools/rs/src/main.rs", "DECISIONS.md"), 2),
    (listed("tools/guard/guard.py", "tools/guard/tests/test_guard.py"), 2),     # the guard's rules are not the gate
    (listed("tools/rs/tests/new_test.py", status="added"), 1),
    (listed("tools/scan/tests/test_secret_scan.py"), 1),                       # a modified test file: the test guard
    (listed("tools/rs/tests/twins.rs"), 1),
    (listed("tools/rs/tests/fixtures/new.json", status="added"), 1),
    (listed("tools/rs/src/attestation.rs", status="removed"), 1),                       # "test" inside a word only
    (listed("docs/latest.md", status="removed"), 1),
    (listed("docs/new.md", status="renamed", previous="docs/old.md"), 1),
])
def test_what_the_pause_covers(ac, files, changed):
    assert ac.pause_refusal(files, changed) is None


@pytest.mark.parametrize("files, changed, words", [
    (listed("DECISIONS.md", "tools/guard/approval_check.py"), 2, "merge gate: tools/guard/approval_check.py"),
    (listed("docs/x.md", status="renamed", previous="AGENTS.md"), 1, "merge gate: AGENTS.md"),
    (listed(".github/approval-pause.json"), 1, "merge gate"),
    (listed("tools/egress/tests/conftest.py", status="added"), 1, "merge gate"),
    (listed("tools/guard/tests/test_guard.py", status="removed"), 1, "test file removed"),
    (listed("tools/guard/tests/test_new.py", status="renamed", previous="tools/guard/tests/test_old.py"), 1,
     "test file renamed"),
    (listed("tools/guard/helper.py", status="renamed", previous="tools/guard/x_test.py"), 1,
     "renamed: tools/guard/x_test.py"),
    (listed("tools/rs/tests/twins.rs", status="removed"), 1, "test file removed"),       # review 1: not only Python
    (listed("tools/rs/src/pattern_test.rs", status="removed"), 1, "test file removed"),
    (listed("tools/guard/tests/conformance/twins/vectors.jsonl", status="removed"), 1, "test file removed"),
    (listed("tools/x.json", status="renamed", previous="tools/rs/tests/fixtures/a.json"), 1, "test file renamed"),
    (listed("tools/rs/src/foo/tests.rs", status="removed"), 1, "test file removed"),     # review 2: Rust's tests.rs
    (listed("web/a.test.ts", status="removed"), 1, "test file removed"),
    (listed("web/a.spec.js", status="removed"), 1, "test file removed"),
    (listed("web/__tests__/a.js", status="removed"), 1, "test file removed"),
    (listed("pytest.ini", status="added"), 1, "merge gate: pytest.ini"),            # review 2: pytest settings
    (listed("tools/rs/Cargo.toml"), 1, "merge gate: tools/rs/Cargo.toml"),          # review 3: Rust's test settings
    (listed(".claude/settings.local.json", status="added"), 1, "merge gate"),        # review 3: hooks switched off
    (listed("tools/rs/src/parser_tests.rs", status="removed"), 1, "test file removed"),
    (listed("pkg/testdata/a.json", status="removed"), 1, "test file removed"),
    (listed("spec/foo_spec.rb", status="removed"), 1, "test file removed"),
    (listed("src/Tests/a.cs", status="removed"), 1, "test file removed"),
    (listed("src/FooTest.java", status="removed"), 1, "test file removed"),
    (listed("src/APITest.java", status="removed"), 1, "test file removed"),          # review 4: more capitals
    (listed("src/UITests.swift", status="removed"), 1, "test file removed"),
    (listed("src/TestFoo.java", status="removed"), 1, "test file removed"),
    (listed("src/FooSpec.kt", status="removed"), 1, "test file removed"),
    (listed("src/FooIT.java", status="removed"), 1, "test file removed"),
    (listed("src/integrationTest/java/UserDAOIT.java", status="removed"), 1, "test file removed"),  # review 6
    (listed("src/RestAPIIT.java", status="removed"), 1, "test file removed"),
    (listed("src/JSONSpec.kt", status="removed"), 1, "test file removed"),
    (listed("docs/AUDIT.md", status="removed"), 1, "test file removed"),             # a false match, the safe side
    (listed("a.md", "b.md"), 3, "2 of 3"),                                     # the forge cut the listing short
    (listed("a.md"), None, "of None"),
    ([{"status": "modified"}], 1, "no name"),
    (["a.md"], 1, "no name"),
])
def test_what_the_pause_does_not_cover(ac, files, changed, words):
    assert words in ac.pause_refusal(files, changed)


def test_a_listing_at_the_forges_limit_is_not_covered(ac):
    files = listed(*[f"docs/{i}.md" for i in range(3000)])
    assert "3000 of 3000" in ac.pause_refusal(files, 3000)


def test_judge_the_pause_passes_agent_work(ac):
    state, why = ac.judge(pr(opener=APP), [commit()], IDENT, lambda: [], writers("kacper38"), "2026-12-06T12:00:00Z",
                          lambda: (UNTIL, None))
    assert state == "success" and UNTIL in why and "pause" in why


def test_judge_a_refused_pause_stays_pending(ac):
    state, why = ac.judge(pr(opener=APP), [commit()], IDENT, lambda: [], writers("kacper38"), "2026-12-06T12:00:00Z",
                          lambda: (UNTIL, "merge gate: AGENTS.md"))
    assert state == "pending" and f"/approve of {HEAD[:12]}" in why and "AGENTS.md" in why


def test_judge_an_approval_is_reported_before_the_pause(ac):
    def never():
        raise AssertionError("the pause read although an approval counts")
    state, why = ac.judge(pr(opener=APP), [commit()], IDENT, lambda: [approval(ac)], writers("kacper38"),
                          "2026-11-30T12:00:00Z", never)
    assert state == "success" and "approved by kacper38" in why


def test_judge_no_pause_is_the_old_rule(ac):
    state, why = ac.judge(pr(opener=APP), [commit()], IDENT, lambda: [], writers("kacper38"), "2026-12-06T12:00:00Z",
                          lambda: None)
    assert state == "pending" and "agent work" in why


def paused_tree(tmp_path, until=UNTIL):
    root = tree(tmp_path)
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github/approval-pause.json").write_text(json.dumps({"until": until}))
    return root


def run_on(ac, forge, root, today):
    return ac.main(["--repo", "o/r", "--pr", "7", "--root", root, "--post"], gh=forge, today=today)


def test_main_the_pause_passes_agent_work(ac, tmp_path):
    forge = Forge(pr(opener=APP), [commit()], files=listed("tools/rs/src/main.rs"))
    run_on(ac, forge, paused_tree(tmp_path), "2027-01-29")
    assert status(forge) == "success"


def test_main_the_day_after_the_end_the_files_are_not_read(ac, tmp_path):
    forge = Forge(pr(opener=APP), [commit()], files=listed("tools/rs/src/main.rs"))
    run_on(ac, forge, paused_tree(tmp_path), "2027-01-30")
    assert status(forge) == "pending"
    assert not [c for c in forge.calls if any(a.endswith("/files?per_page=100") for a in c)]


def test_main_a_change_to_the_gate_waits(ac, tmp_path):
    forge = Forge(pr(opener=APP), [commit()], files=listed(".github/approval-pause.json"))
    run_on(ac, forge, paused_tree(tmp_path), "2026-12-06")
    assert status(forge) == "pending"


def test_main_the_pause_file_of_the_checkout_counts_not_the_pull_requests(ac, tmp_path):
    """The pull request's own copy of the file is never read: the job checks out the default branch only."""
    forge = Forge(pr(opener=APP), [commit()], files=listed("tools/rs/src/main.rs"))
    run_on(ac, forge, tree(tmp_path), "2026-12-06")
    assert status(forge) == "pending"


def test_main_a_human_pull_request_reads_no_files(ac, tmp_path):
    forge = Forge(pr(), [commit()], files=listed("AGENTS.md"))
    run_on(ac, forge, paused_tree(tmp_path), "2026-12-06")
    assert status(forge) == "success"
    assert not [c for c in forge.calls if any(a.endswith("/files?per_page=100") for a in c)]


def test_this_repositorys_pause_ends_on_the_29th_of_january_2027(ac):
    assert ac.pause_until(str(ROOT)) == UNTIL


def test_the_pause_file_stays_out_of_the_kit():
    """No other repository gets the pause: kit.manifest does not name it."""
    assert ".github/approval-pause.json" not in (ROOT / "kit.manifest").read_text()


def test_main_the_posted_reason_fits_the_forges_140_characters(ac, tmp_path):
    """Reviews 1 to 3: the poster cuts a description at 140 characters, so the reason comes first and a long path
    of the gate, or a long removed test file, keeps its name."""
    root = paused_tree(tmp_path)
    deep = "tools/guard/tests/conformance/patterns/a_fixture_name_long_enough_to_be_cut.jsonl"
    forge = Forge(pr(opener=APP), [commit()], files=listed(deep, status="removed"))
    run_on(ac, forge, root, "2026-12-06")
    call = next(c for c in forge.calls if any("/statuses/" in a for a in c))
    text = next(a.split("=", 1)[1] for a in call if a.startswith("description="))
    assert len(text) == 140 and text.startswith(f"pause to {UNTIL} not for test file removed: {deep}"), text  # review 4
    for files in (listed("tools/orchestration/tests/test_assert_run_ruleset.py"),
                  listed("tools/guard/tests/conformance/test_twin_vectors.py", status="removed")):
        forge = Forge(pr(opener=APP), [commit()], files=files)
        run_on(ac, forge, root, "2026-12-06")
        call = next(c for c in forge.calls if any("/statuses/" in a for a in c))
        text = next(a.split("=", 1)[1] for a in call if a.startswith("description="))
        assert status(forge) == "pending" and files[0]["filename"] in text and len(text) <= 140, text
        assert text.endswith(f"/approve of {HEAD[:12]}"), text
