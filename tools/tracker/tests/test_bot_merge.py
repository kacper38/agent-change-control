"""#106 (plan step 2.0): `owner done` accepts a bot merge of the head the owner approved, and `whoami` works under
an installation token. Written before the code: each test is an expected output of the item's criteria."""
import io
import json

import pytest
from test_ado import BOT
from test_ado import DONE as ADO_DONE
from test_ado import in_review as ado_in_review
from test_ado import run as ado_run
from test_verbs import in_review, run, statuses

HEAD = "1f" * 20  # the merged head
OLDER = "2e" * 20  # a head before it
MERGED_AT = "2026-11-29T20:00:00Z"
BEFORE = "2026-11-29T19:59:00Z"
AFTER = "2026-11-29T20:00:01Z"
APP = "agent-control-kacper[bot]"
OWNER = "kacper"
DONE = ["owner", "done", "1", "--waive", "1", "covered by CI", "--waive", "2", "n/a"]
COMMENT_URL = "https://fake/pull/1#issuecomment-1"
REVIEW_URL = "https://fake/pull/1#pullrequestreview-1"


@pytest.fixture
def fb(tracker):
    return tracker.FakeBackend(user="agent")


def comment(tracker, body, login=OWNER, at=BEFORE, bot=False, edited=False):
    return tracker.Approval("comment", login, bot, at, COMMENT_URL, body=body, edited=edited)


def review(tracker, commit=HEAD, login=OWNER, at=BEFORE, bot=False, state="APPROVED", url=REVIEW_URL):
    return tracker.Approval("review", login, bot, at, url, commit=commit, state=state)


def bot_merged(tracker, fb, tmp_path, *found, head=HEAD, merged_at=MERGED_AT):
    in_review(tracker, fb, tmp_path, merged_by=APP)
    pr = fb.prs["https://fake/pull/1"]
    pr.head_sha, pr.merged_at = head, merged_at
    fb.approvals_of[1] = list(found)
    fb.writers = {OWNER}
    fb.log.clear()
    return pr


def refused(tracker, fb, out, code):
    assert code == 2 and "not a human" in out
    issue = fb.get_issue(1)
    assert issue.state == "open" and statuses(issue) == ["status/review"]
    assert not [e for e in fb.log if e[0] in ("comment", "add", "remove", "close", "body")]


# --- accepted ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("form, text", [
    ("comment", f"/approve {HEAD}"), ("comment", f"  /approve {HEAD}\n"), ("comment", f"/approve {HEAD.upper()}"),
    ("review", "")])
def test_a_bot_merge_of_the_approved_head_is_accepted(tracker, fb, tmp_path, form, text):
    found = comment(tracker, text) if form == "comment" else review(tracker)
    bot_merged(tracker, fb, tmp_path, comment(tracker, "looks good"), found)
    code, out = run(tracker, fb, DONE, human=True)
    assert code == 0, out
    issue = fb.get_issue(1)
    assert issue.state == "closed" and statuses(issue) == ["status/done"]
    done = tracker.marks(issue, "done")[0]
    assert done["merged_by"] == APP
    assert done["approval"] == {"by": OWNER, "form": form, "head": HEAD, "at": BEFORE, "url": found.url}
    text = issue.comments[-1].body
    assert f"merged as abc123 by {APP}." in text and f"{form} by {OWNER}" in text and HEAD in text and found.url in text


def test_accept_all_shows_the_approval_before_it_asks(tracker, fb, tmp_path):
    bot_merged(tracker, fb, tmp_path, comment(tracker, f"/approve {HEAD}"))
    out = io.StringIO()
    code = tracker.main(["owner", "done", "1", "--accept-all"], backend=fb, human=True, out=out,
                        ask=lambda: "accept 1")
    shown = out.getvalue()
    assert code == 0, shown
    assert f"approved: comment by {OWNER}" in shown and HEAD in shown


# --- refused ----------------------------------------------------------------------------------------------


REFUSED = {
    "an older head": (lambda t: comment(t, f"/approve {OLDER}"), f"approves {OLDER[:10]}, not the merged head"),
    "a short SHA": (lambda t: comment(t, f"/approve {HEAD[:12]}"), "not `/approve <40-hex SHA>`"),
    "words beside it": (lambda t: comment(t, f"/approve {HEAD} looks good"), "not `/approve <40-hex SHA>`"),
    "an edited comment": (lambda t: comment(t, f"/approve {HEAD}", edited=True), "edited"),
    "a bot's comment": (lambda t: comment(t, f"/approve {HEAD}", login="agent-control-kacper", bot=True), "by a bot"),
    "a bot by its name": (lambda t: comment(t, f"/approve {HEAD}", login="helper[bot]"), "by a bot"),
    "a comment after the merge": (lambda t: comment(t, f"/approve {HEAD}", at=AFTER), "not written before the merge"),
    "a comment at the merge": (lambda t: comment(t, f"/approve {HEAD}", at=MERGED_AT), "not written before the merge"),
    "an unreadable time": (lambda t: comment(t, f"/approve {HEAD}", at="yesterday"), "not written before the merge"),
    "a stranger's comment": (lambda t: comment(t, f"/approve {HEAD}", login="someone"), "no write access"),
    "a review of an older head": (lambda t: review(t, commit=OLDER), f"approves {OLDER[:10]}, not the merged head"),
    "a bot's review": (lambda t: review(t, login="agent-control-kacper", bot=True), "by a bot"),
    "a review after the merge": (lambda t: review(t, at=AFTER), "not written before the merge"),
    "a stranger's review": (lambda t: review(t, login="someone"), "no write access"),
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_a_bot_merge_without_a_counted_approval_is_refused(tracker, fb, tmp_path, case):
    make, why = REFUSED[case]
    found = make(tracker)
    bot_merged(tracker, fb, tmp_path, found)
    code, out = run(tracker, fb, DONE, human=True)
    refused(tracker, fb, out, code)
    assert why in out and found.url in out


def test_a_bot_merge_with_no_approval_at_all_is_refused(tracker, fb, tmp_path):
    bot_merged(tracker, fb, tmp_path, comment(tracker, "LGTM"), comment(tracker, "please merge"))
    code, out = run(tracker, fb, DONE, human=True)
    refused(tracker, fb, out, code)
    assert "no `/approve` comment and no approving review" in out


@pytest.mark.parametrize("head, merged_at, why", [
    ("", MERGED_AT, "the merged head is unknown"), (HEAD[:12], MERGED_AT, "the merged head is unknown"),
    (HEAD, "", "the merge time is unknown")])
def test_a_bot_merge_with_an_unknown_head_or_time_is_refused(tracker, fb, tmp_path, head, merged_at, why):
    bot_merged(tracker, fb, tmp_path, comment(tracker, f"/approve {HEAD}"), head=head, merged_at=merged_at)
    code, out = run(tracker, fb, DONE, human=True)
    refused(tracker, fb, out, code)
    assert why in out


def test_a_human_merger_passes_as_before_and_no_approval_is_read(tracker, fb, tmp_path):
    in_review(tracker, fb, tmp_path)
    fb.log.clear()
    code, out = run(tracker, fb, DONE, human=True)
    assert code == 0, out
    assert not [e for e in fb.log if e[0] == "approvals"]
    assert "approval" not in tracker.marks(fb.get_issue(1), "done")[0]


def test_an_unknown_merger_is_refused_and_no_approval_is_read(tracker, fb, tmp_path):
    bot_merged(tracker, fb, tmp_path, comment(tracker, f"/approve {HEAD}"))
    fb.prs["https://fake/pull/1"].merged_by = ""
    code, out = run(tracker, fb, DONE, human=True)
    refused(tracker, fb, out, code)
    assert not [e for e in fb.log if e[0] == "approvals"]


def test_every_bot_merge_on_azure_repos_is_refused(tracker, ado_fake, tmp_path, monkeypatch):
    backend, fake = ado_fake()
    ado_in_review(tracker, backend, fake, tmp_path)
    fake.complete_pr(7, merge_sha="m3rg3", closed_by=BOT)
    fake.add_build("m3rg3")
    monkeypatch.setenv("KZ_TRACKER_BOTS", BOT)
    code, out = ado_run(tracker, backend, ADO_DONE, human=True)
    assert code == 2 and "not a human" in out and "approvals are not read on the ado backend" in out
    assert backend.get_issue(1).state == "open"


# --- the GitHub backend's reads, with gh faked ---------------------------------------------------------------


class FakeGh:
    """Stands in for GitHubBackend._run: the first answer whose prefix matches the call."""

    def __init__(self, tracker, answers):
        self.tracker, self.answers, self.calls = tracker, answers, []

    def __call__(self, args, input_text=None):
        self.calls.append(list(args))
        for prefix, answer in self.answers:
            if args[: len(prefix)] == prefix:
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise AssertionError(f"unexpected gh call {args}")


def gh(tracker, monkeypatch, *answers):
    backend = tracker.GitHubBackend("kacper38/agent-change-control")
    fake = FakeGh(tracker, list(answers))
    monkeypatch.setattr(backend, "_run", fake)
    return backend, fake


def refusal(tracker, status):
    return tracker.TrackerError(f"gh api user failed: gh: Resource not accessible by integration (HTTP {status})")


def test_whoami_falls_back_to_graphql_when_user_is_refused(tracker, monkeypatch):
    backend, fake = gh(tracker, monkeypatch, (["api", "user"], refusal(tracker, 403)),
                       (["api", "graphql"], f"{APP}\n"))
    assert backend.whoami() == APP and backend.whoami() == APP
    assert len(fake.calls) == 2 and "viewer" in " ".join(fake.calls[1])


def test_whoami_asks_graphql_only_after_a_refusal(tracker, monkeypatch):
    backend, fake = gh(tracker, monkeypatch, (["api", "user"], "kacper38\n"))
    assert backend.whoami() == "kacper38" and len(fake.calls) == 1
    backend, fake = gh(tracker, monkeypatch, (["api", "user"], refusal(tracker, 401)))
    with pytest.raises(tracker.TrackerError, match="HTTP 401"):
        backend.whoami()
    assert len(fake.calls) == 1


def test_whoami_refuses_an_empty_graphql_login(tracker, monkeypatch):
    backend, _ = gh(tracker, monkeypatch, (["api", "user"], refusal(tracker, 403)), (["api", "graphql"], "\n"))
    with pytest.raises(tracker.TrackerError, match="no login"):
        backend.whoami()


def pr_view(merged_by):
    return json.dumps({"number": 5, "url": "https://github.com/kacper38/agent-change-control/pull/5", "title": "t",
                       "body": "Refs #1", "headRefName": "feat/x", "baseRefName": "main", "state": "MERGED",
                       "mergedAt": MERGED_AT, "mergedBy": merged_by, "mergeCommit": {"oid": "ab" * 20},
                       "headRefOid": HEAD, "files": [{"path": "README.md"}]})


@pytest.mark.parametrize("merged_by, login", [
    ({"is_bot": True, "login": "app/agent-control-kacper"}, APP),  # the form gh gives for a bot (2026-11-29)
    ({"is_bot": True, "login": APP}, APP),
    ({"is_bot": False, "login": "app/x"}, "x[bot]"),
    ({"is_bot": False, "login": "kacper38"}, "kacper38"),
    (None, "")])
def test_pr_reads_the_head_the_merge_time_and_a_bot_merger(tracker, monkeypatch, merged_by, login):
    backend, _ = gh(tracker, monkeypatch, (["pr", "view"], pr_view(merged_by)))
    pr = backend.pr("5")
    assert pr.merged_by == login and pr.head_sha == HEAD and pr.merged_at == MERGED_AT


def graphql(comments, reviews, more=(False, False)):
    return json.dumps({"data": {"repository": {"pullRequest": {
        "comments": {"pageInfo": {"hasNextPage": more[0]}, "nodes": comments},
        "reviews": {"pageInfo": {"hasNextPage": more[1]}, "nodes": reviews}}}}})


def a_pr(tracker, url="https://github.com/kacper38/agent-change-control/pull/5"):
    return tracker.PR(5, url, "t", "Refs #1", "feat/x", "main", "merged", True, APP, "ab" * 20, [],
                      head_sha=HEAD, merged_at=MERGED_AT)


def test_approvals_reads_comments_and_approving_reviews(tracker, monkeypatch):
    comments = [
        {"author": {"login": "kacper38", "__typename": "User"}, "body": f"/approve {HEAD}", "createdAt": BEFORE,
         "lastEditedAt": None, "url": COMMENT_URL},
        {"author": {"login": "agent-control-kacper", "__typename": "Bot"}, "body": "x", "createdAt": BEFORE,
         "lastEditedAt": AFTER, "url": COMMENT_URL + "2"},
        {"author": None, "body": "ghost", "createdAt": BEFORE, "lastEditedAt": None, "url": COMMENT_URL + "3"}]
    reviews = [{"author": {"login": "kacper38", "__typename": "User"}, "state": "CHANGES_REQUESTED",
                "commit": {"oid": OLDER}, "submittedAt": BEFORE, "url": REVIEW_URL}]
    backend, fake = gh(tracker, monkeypatch, (["api", "graphql"], graphql(comments, reviews)))
    found = backend.approvals(a_pr(tracker))
    assert found == [
        tracker.Approval("comment", "kacper38", False, BEFORE, COMMENT_URL, body=f"/approve {HEAD}"),
        tracker.Approval("comment", "agent-control-kacper", True, BEFORE, COMMENT_URL + "2", body="x", edited=True),
        tracker.Approval("comment", "", True, BEFORE, COMMENT_URL + "3", body="ghost"),
        tracker.Approval("review", "kacper38", False, BEFORE, REVIEW_URL, commit=OLDER, state="CHANGES_REQUESTED")]
    call = fake.calls[0]
    assert "owner=kacper38" in call and "name=agent-change-control" in call and "number=5" in call
    query = " ".join(call)
    # the states the rule reads: a change request or a dismissed review withdraws; replies (COMMENTED) do not fill
    # the 100
    assert "reviews(first:100,states:[APPROVED,CHANGES_REQUESTED,DISMISSED]){" in query and "state commit{oid}" in query


@pytest.mark.parametrize("answer, why", [
    (graphql([], [], more=(True, False)), "more than 100 comments"),
    (graphql([], [], more=(False, True)), "more than 100 reviews"),
    (json.dumps({"data": {"repository": {"pullRequest": None}}}), "no pull request"),
    (json.dumps({"errors": [{"message": "x"}]}), "no pull request")])
def test_approvals_fails_closed_on_a_partial_or_empty_answer(tracker, monkeypatch, answer, why):
    backend, _ = gh(tracker, monkeypatch, (["api", "graphql"], answer))
    with pytest.raises(tracker.TrackerError, match=why):
        backend.approvals(a_pr(tracker))


def test_approvals_refuses_a_pull_request_address_it_cannot_read(tracker, monkeypatch):
    backend, fake = gh(tracker, monkeypatch)
    with pytest.raises(tracker.TrackerError, match="not a GitHub pull request address"):
        backend.approvals(a_pr(tracker, url="https://fake/pull/5"))
    assert fake.calls == []


@pytest.mark.parametrize("permission, can", [("admin", True), ("write", True), ("read", False), ("none", False),
                                             ("", False)])
def test_can_write_reads_the_collaborator_permission(tracker, monkeypatch, permission, can):
    backend, fake = gh(tracker, monkeypatch, (["api"], f"{permission}\n"))
    assert backend.can_write(a_pr(tracker), "kacper38") is can
    assert fake.calls[0][1] == "repos/kacper38/agent-change-control/collaborators/kacper38/permission"


@pytest.mark.parametrize("login", ["", "a/b", "x[bot]", "-lead", "a" * 40, "name?x=1"])
def test_can_write_puts_no_odd_login_into_a_path(tracker, monkeypatch, login):
    backend, fake = gh(tracker, monkeypatch)
    assert backend.can_write(a_pr(tracker), login) is False
    assert fake.calls == []


def test_the_version_is_0_4_0_and_the_help_names_the_bot_merge(tracker):
    assert tracker.VERSION == "0.4.0"
    assert "comment `/approve <40-hex SHA>` or an approving review of that head" in tracker.__doc__


# --- after the first review of pull request #123 ----------------------------------------------------------

BETWEEN = "2026-11-29T19:59:30Z"  # after BEFORE, before MERGED_AT
CHANGES_URL = "https://fake/pull/1#pullrequestreview-2"


def changes(tracker, at=BETWEEN, login=OWNER, state="CHANGES_REQUESTED"):
    return review(tracker, commit=HEAD, login=login, at=at, state=state, url=CHANGES_URL)


@pytest.mark.parametrize("state", ["CHANGES_REQUESTED", "DISMISSED"])
@pytest.mark.parametrize("form", ["comment", "review"])
@pytest.mark.parametrize("withdrawal_at", [BETWEEN, BEFORE, "yesterday"])
def test_an_approval_its_author_withdrew_before_the_merge_is_refused(tracker, fb, tmp_path, form, withdrawal_at,
                                                                     state):
    """GitHub keeps an approving review APPROVED when its author later requests changes; the tracker does not. A
    request for changes that someone dismissed (the App can) still withdraws: dismissed, it no longer says what it
    was (third review of #123)."""
    found = comment(tracker, f"/approve {HEAD}") if form == "comment" else review(tracker)
    bot_merged(tracker, fb, tmp_path, found, changes(tracker, at=withdrawal_at, state=state))
    code, out = run(tracker, fb, DONE, human=True)
    refused(tracker, fb, out, code)
    assert f"withdrawn by its author's later review {CHANGES_URL} ({state})" in out


@pytest.mark.parametrize("state", ["CHANGES_REQUESTED", "DISMISSED"])
@pytest.mark.parametrize("case", ["before the approval", "by someone else", "after the merge"])
def test_a_change_request_that_withdraws_nothing_leaves_the_approval(tracker, fb, tmp_path, case, state):
    other = {"before the approval": changes(tracker, at="2026-11-29T19:58:00Z", state=state),
             "by someone else": changes(tracker, login="someone", state=state),
             "after the merge": changes(tracker, at=AFTER, state=state)}
    bot_merged(tracker, fb, tmp_path, other[case], comment(tracker, f"/approve {HEAD}"))
    code, out = run(tracker, fb, DONE, human=True)
    assert code == 0, out


@pytest.mark.parametrize("state", ["COMMENTED", "DISMISSED", "PENDING", ""])
def test_a_review_that_is_not_approved_is_no_approval(tracker, fb, tmp_path, state):
    bot_merged(tracker, fb, tmp_path, review(tracker, state=state))
    code, out = run(tracker, fb, DONE, human=True)
    refused(tracker, fb, out, code)
    assert "no `/approve` comment and no approving review" in out


@pytest.mark.parametrize("url", ["https://github.com/someone/agent-change-control/pull/5",
                                 "https://github.com/kacper38/other/pull/5"])
def test_approvals_and_write_access_are_read_only_in_the_trackers_repository(tracker, monkeypatch, url):
    backend, fake = gh(tracker, monkeypatch)
    with pytest.raises(tracker.TrackerError, match="is not in kacper38/agent-change-control"):
        backend.approvals(a_pr(tracker, url=url))
    with pytest.raises(tracker.TrackerError, match="is not in kacper38/agent-change-control"):
        backend.can_write(a_pr(tracker, url=url), "kacper38")
    assert fake.calls == []
    backend, _ = gh(tracker, monkeypatch, (["api"], "write\n"))
    assert backend.can_write(a_pr(tracker, url="https://github.com/Kacper38/Agent-Change-Control/pull/5"), "kacper38")


@pytest.mark.parametrize("failing", ["approvals", "can_write"])
def test_a_read_error_stops_owner_done_before_any_write(tracker, fb, tmp_path, monkeypatch, failing):
    bot_merged(tracker, fb, tmp_path, comment(tracker, f"/approve {HEAD}"))

    def fail(*args):
        raise tracker.TrackerError(f"gh api graphql failed: {failing} (HTTP 502)")

    monkeypatch.setattr(fb, failing, fail)
    code, out = run(tracker, fb, DONE, human=True)
    assert code == 1 and "tracker: error:" in out and "HTTP 502" in out
    issue = fb.get_issue(1)
    assert issue.state == "open" and statuses(issue) == ["status/review"]
    assert not [e for e in fb.log if e[0] in ("comment", "add", "remove", "close", "body")]


GH_STANDIN = """#!/bin/sh
# Stands in for gh: `api user` fails as gh 2.92.0 does (stderr `gh: <message> (HTTP <status>)`, exit 1).
if [ "$1" = api ] && [ "$2" = user ]; then
  echo "gh: Resource not accessible by integration (HTTP $FAKE_GH_STATUS)" >&2
  exit 1
fi
echo "agent-control-kacper[bot]"
"""


@pytest.mark.parametrize("status, login", [("403", APP), ("401", None)])
def test_whoami_reads_the_status_from_the_real_run(tracker, tmp_path, monkeypatch, status, login):
    """`_run` as it is, with a stand-in `gh` first on the PATH: the status reaches the check in the form it tests."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(GH_STANDIN)
    (bin_dir / "gh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    monkeypatch.setenv("FAKE_GH_STATUS", status)
    backend = tracker.GitHubBackend("kacper38/agent-change-control")
    if login:
        assert backend.whoami() == login
    else:
        with pytest.raises(tracker.TrackerError, match=r"\(HTTP 401\)"):
            backend.whoami()
