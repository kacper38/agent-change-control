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
    def __init__(self, pr, commits, comments=(), reviews=(), writers=("kacper38",), later=None):
        self.pr, self.commits, self.comments, self.reviews, self.writers = pr, commits, comments, reviews, writers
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
