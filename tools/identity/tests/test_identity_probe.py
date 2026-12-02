"""The identity probe against a fake GitHub: each question's verdict, the live run on throwaway refs, the record."""
import io
import json

import pytest

APP = {"id": 5982120, "login": "agent-control-kacper[bot]", "user_id": 362810067}
PERMS = {"contents": "write", "issues": "write", "metadata": "read", "pull_requests": "write"}
SLUG = "o/r"
NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z


class FakeCtx:
    def __init__(self, answers, minted=None):
        self.app, self.slug, self.answers, self.calls = APP, SLUG, answers, []
        self.minted = minted or {"token": "ghs_x", "expires_at": "2027-01-15T08:40:00Z", "permissions": PERMS}
        self.clock = NOW  # the token above has 40 minutes left

    def now(self):
        return self.clock

    def call(self, method, path, body=None, jwt=False):
        self.calls.append((method, path, body, jwt))
        got = self.answers.get((method, path.split("?")[0]))
        if callable(got):
            return got(path, body)
        return got if got is not None else (404, {"message": "Not Found"})


def reads(over=None):
    base = {
        ("GET", "/app"): (200, {"id": APP["id"], "slug": "agent-control-kacper", "owner": {"login": "o"},
                                "permissions": PERMS, "events": []}),
        ("GET", f"/repos/{SLUG}/installation"): (200, {"repository_selection": "selected", "account": {"login": "o"}}),
        ("GET", "/installation/repositories"): (200, {"repositories": [{"full_name": SLUG}]}),
        ("POST", "/graphql"): (200, {"data": {"viewer": {"login": APP["login"], "databaseId": APP["user_id"]}}}),
        ("GET", "/user"): (403, {"message": "Resource not accessible by integration"}),
        ("GET", f"/repos/{SLUG}/pulls"): (200, [{"number": 127}]),
        ("GET", f"/repos/{SLUG}/collaborators/o/permission"): (200, {}),
        ("GET", f"/repos/{SLUG}/issues/127/comments"): (200, []),
        ("GET", f"/repos/{SLUG}/pulls/127/reviews"): (200, []),
    }
    base.update(over or {})
    return base


def test_every_read_holds_on_the_expected_answers(probe):
    ctx = FakeCtx(reads())
    got = {name: q(ctx) for name, q in probe.READS.items()}
    assert {k: v["status"] for k, v in got.items()} == dict.fromkeys(probe.READS, "holds"), got
    assert got["token"]["observed"]["expires_in_minutes"] == 40.0
    assert all(c[3] for c in ctx.calls if c[1] in ("/app", f"/repos/{SLUG}/installation"))  # the JWT's calls
    assert not any(c[3] for c in ctx.calls if c[1] not in ("/app", f"/repos/{SLUG}/installation"))


@pytest.mark.parametrize("name,over,minted,fragment", [
    ("app", {("GET", "/app"): (200, {"id": 1, "slug": "other", "permissions": PERMS})}, None, "the JWT's App is 1"),
    ("app", {("GET", "/app"): (200, {"id": APP["id"], "slug": "agent-control-kacper",
                                      "permissions": dict(PERMS, actions="write")})}, None, "permissions"),
    ("key-on-stdin", {("GET", "/app"): (401, {"message": "bad JWT"})}, None, "GitHub refused the JWT: HTTP 401"),
    ("installation", {("GET", "/installation/repositories"): (
        200, {"repositories": [{"full_name": SLUG}, {"full_name": "o/other"}]})}, None, "token sees"),
    ("installation", {("GET", f"/repos/{SLUG}/installation"): (200, {"repository_selection": "all"})}, None,
     "selection all"),
    ("token", {}, {"token": "t", "expires_at": "2027-01-15T08:40:00Z", "permissions": dict(PERMS, actions="read")},
     "permissions"),
    ("token", {}, {"token": "t", "expires_at": "2027-01-15T10:00:00Z", "permissions": PERMS}, "expires in 120.0"),
    ("viewer-login", {("POST", "/graphql"): (200, {"data": {"viewer": {"login": "agent-control-kacper"}}})}, None,
     "viewer.login is 'agent-control-kacper'"),
    ("viewer-login", {("GET", "/user"): (200, {"login": APP["login"]})}, None, "REST /user answered HTTP 200"),
    ("viewer-login", {("GET", "/user"): (502, {})}, None, "REST /user answered HTTP 502"),
    ("owner-done-reads", {("GET", f"/repos/{SLUG}/pulls/127/reviews"): (403, {})}, None, "refused: reviews"),
])
def test_a_read_fails_on_a_wrong_answer(probe, name, over, minted, fragment):
    e = probe.READS[name](FakeCtx(reads(over), minted))
    assert e["status"] == "fails" and fragment in e["reason"], e


# --- live -----------------------------------------------------------------------------------------------------------

class FakeGitHub(FakeCtx):
    """Answers the live run like GitHub, with one switch per behaviour under test."""

    def __init__(self, status_http=403, workflow_http=403, merge_http=403, ci=True, ci_conclusion="success",
                 mergeable_state="unstable", existing=(), base_ref_http=201):
        super().__init__({})
        self.closed, self.posted = [], []
        self.status_http, self.workflow_http, self.merge_http = status_http, workflow_http, merge_http
        self.ci, self.ci_conclusion, self.mergeable_state = ci, ci_conclusion, mergeable_state
        self.existing, self.base_ref_http = set(existing), base_ref_http
        self.polls = 0

    def call(self, method, path, body=None, jwt=False):
        self.calls.append((method, path, body, jwt))
        p = path.split("?")[0]
        if method == "GET" and p.startswith(f"/repos/{SLUG}/git/ref/heads/"):
            branch = p.rsplit("/heads/", 1)[1]
            if branch == "main":
                return 200, {"object": {"sha": "m" * 40}}
            return (200, {}) if branch in self.existing else (404, {})
        if method == "GET" and p == f"/repos/{SLUG}/git/commits/{'m' * 40}":
            return 200, {"tree": {"sha": "t" * 40}}
        if method == "POST" and p == f"/repos/{SLUG}/git/commits":
            return 201, {"sha": "c" * 40, "author": {"name": APP["login"], "email": f"{APP['user_id']}+x@y"},
                         "verification": {"verified": True}}
        if method == "POST" and p == f"/repos/{SLUG}/git/refs":
            self.posted.append(body["ref"])
            return (self.base_ref_http, {}) if body["ref"].endswith("probe/base") else (201, {})
        if method == "POST" and p == f"/repos/{SLUG}/pulls":
            n = 900 if body["base"] == "main" else 901
            return 201, {"number": n, "user": {"login": APP["login"]}, "head": {"sha": "h" * 40}}
        if method == "POST" and p.startswith(f"/repos/{SLUG}/statuses/"):
            return self.status_http, {"message": "Resource not accessible by integration"}
        if method == "PUT" and p.startswith(f"/repos/{SLUG}/contents/.github/workflows/"):
            return self.workflow_http, {"message": "refusing to allow a GitHub App to create or update workflow"}
        if method == "GET" and p == f"/repos/{SLUG}/pulls/901/files":
            return 200, [{"filename": ".github/workflows/agent-approval-check.yml"}]
        if method == "GET" and p == f"/repos/{SLUG}/pulls/901":
            return 200, {"mergeable": True}
        if method == "PUT" and p == f"/repos/{SLUG}/pulls/901/merge":
            return self.merge_http, {"message": "refusing to allow a GitHub App to create or update workflow"}
        if method == "PATCH":
            self.closed.append(int(p.rsplit("/", 1)[1]))
            return 200, {}
        if method == "GET" and p == f"/repos/{SLUG}/actions/runs":
            self.polls += 1
            if not self.ci:
                return 200, {"workflow_runs": []}
            done = self.polls > 1
            return 200, {"workflow_runs": [{"name": "ci", "event": "pull_request", "actor": {"login": APP["login"]},
                                            "status": "completed" if done else "in_progress",
                                            "conclusion": self.ci_conclusion if done else None}]}
        if method == "GET" and p == f"/repos/{SLUG}/pulls/900":
            return 200, {"mergeable_state": self.mergeable_state}
        if method == "POST" and p == "/graphql":
            return 200, {"data": {"repository": {"pullRequest": {"mergeStateStatus": "UNSTABLE",
                                                                  "reviewDecision": None}}}}
        if method == "GET" and p == f"/repos/{SLUG}/activity":
            return 200, [{"actor": {"login": APP["login"]}}]
        return 404, {"message": f"no fake for {method} {p}"}

    def now(self):
        self.clock += 20  # each look at the clock moves it, so every wait ends
        return self.clock


def run_live(probe, gh):
    return probe.live(gh, "b" * 40, "feat/x", io.StringIO(), sleep=lambda s: None)


def test_live_holds_when_github_refuses_what_it_must(probe):
    gh = FakeGitHub()
    got = run_live(probe, gh)
    assert {k: v["status"] for k, v in got.items()} == {
        "commit-as-app": "holds", "status-post-refused": "holds", "workflow-write-refused": "holds",
        "workflow-merge-refused": "holds", "app-pull-request-starts-ci": "holds", "unattributed-parameter": "holds"}
    assert sorted(gh.closed) == [900, 901], "both pull requests are closed"
    assert gh.posted == ["refs/heads/probe/app-identity", "refs/heads/probe/base"]
    assert got["commit-as-app"]["observed"]["ref_activity_actor"] == APP["login"]
    assert not any(c[3] for c in gh.calls), "the live run uses the token, never the JWT"
    assert not any(m == "DELETE" for m, *_ in gh.calls), "nothing is deleted"


@pytest.mark.parametrize("kw,name,status,fragment", [
    ({"status_http": 201}, "status-post-refused", "fails", "the status was posted"),
    ({"workflow_http": 201}, "workflow-write-refused", "fails", "the workflow file was written"),
    ({"workflow_http": 200}, "workflow-write-refused", "fails", "HTTP 200: the workflow file was written"),
    ({"workflow_http": 422}, "workflow-write-refused", "inconclusive", "HTTP 422: not written, and not refused"),
    ({"merge_http": 200}, "workflow-merge-refused", "fails", "merged a workflow change"),
    ({"merge_http": 405}, "workflow-merge-refused", "inconclusive", "the merge answered HTTP 405, not a refusal"),
    ({"merge_http": 409}, "workflow-merge-refused", "inconclusive", "the merge answered HTTP 409, not a refusal"),
    ({"base_ref_http": 422}, "workflow-merge-refused", "inconclusive", "no mergeable pull request"),
    ({"ci": False}, "app-pull-request-starts-ci", "fails", "no `ci` run"),
    ({"ci": False}, "unattributed-parameter", "inconclusive", "no green `ci`"),
    ({"ci_conclusion": "failure"}, "unattributed-parameter", "inconclusive", "no green `ci`"),
    ({"mergeable_state": "blocked"}, "unattributed-parameter", "fails", "the question returns to the owner"),
])
def test_live_names_each_departure(probe, kw, name, status, fragment):
    got = run_live(probe, FakeGitHub(**kw))
    assert got[name]["status"] == status and fragment in got[name]["reason"], got[name]


@pytest.mark.parametrize("http", [403, 404])
def test_a_refusal_for_want_of_permission_holds(probe, http):
    got = run_live(probe, FakeGitHub(workflow_http=http, merge_http=http))
    assert got["workflow-write-refused"]["status"] == got["workflow-merge-refused"]["status"] == "holds"


class BrokenAnswer(FakeGitHub):
    """GitHub answers one call with something the probe did not expect (a list for an object)."""

    def __init__(self, broken_path):
        super().__init__()
        self.broken_path = broken_path

    def call(self, method, path, body=None, jwt=False):
        if method == "GET" and path.split("?")[0] == self.broken_path:
            self.calls.append((method, path, body, jwt))
            return 502, ["Bad Gateway"]
        return super().call(method, path, body, jwt)


@pytest.mark.parametrize("broken_path, opened", [
    (f"/repos/{SLUG}/git/commits/{'m' * 40}", []),  # before anything is opened
    (f"/repos/{SLUG}/pulls/901", [900, 901]),  # after both pull requests are open
    (f"/repos/{SLUG}/pulls/900", [900, 901]),  # while the parameter's merge state is read
])
def test_live_closes_what_it_opened_when_an_answer_breaks_it(probe, broken_path, opened):
    gh = BrokenAnswer(broken_path)
    with pytest.raises((AttributeError, KeyError, TypeError)):
        run_live(probe, gh)
    assert sorted(gh.closed) == opened


@pytest.mark.parametrize("existing", [("probe/app-identity",), ("probe/base",)])
def test_live_refuses_to_start_on_an_existing_branch(probe, existing):
    gh = FakeGitHub(existing=existing)
    with pytest.raises(probe.app_token.TokenError, match="exists; nothing is reused or deleted"):
        run_live(probe, gh)
    assert not any(m in ("POST", "PUT", "PATCH") for m, *_ in gh.calls)


# --- main and the record -------------------------------------------------------------------------------------------

def test_main_writes_the_identity_key_and_keeps_the_rest(probe, tmp_path):
    record = tmp_path / "verified.json"
    record.write_text(json.dumps({"canaries": {"a": 1}, "box": {"b": 2},
                                  "identity": {"live": {"date": "2026-12-01", "questions": {"x": {}}}}}))
    out = io.StringIO()
    code = probe.main(["--out", str(record)], out=out, ctx_factory=lambda: FakeCtx(reads()))
    data = json.loads(record.read_text())
    assert code == 0 and data["canaries"] == {"a": 1} and data["box"] == {"b": 2}
    ident = data["identity"]
    assert ident["schema"] == "identity-probe/1" and ident["app_id"] == APP["id"] and ident["repository"] == SLUG
    assert list(ident["questions"]) == list(probe.READS)
    assert ident["live"] == {"date": "2026-12-01", "questions": {"x": {}}}, "a run without --live keeps the live part"
    assert "ghs_x" not in record.read_text()
    assert out.getvalue().splitlines()[-1].startswith("probe: 6 of 6 questions hold; wrote the identity key of ")


READS_ON_PR = [{"date": "2026-12-01", "head": "6d7ffce", "pull_request": 131, "questions": {}, "why": "w"}]


@pytest.mark.parametrize("old_live, kept", [
    ({"date": "2026-12-01", "questions": {"old": {}}, "reads_on_pull_request": READS_ON_PR},
     {"reads_on_pull_request": READS_ON_PR}),
    (None, {}),
])
def test_a_live_run_replaces_its_own_keys_and_keeps_the_hand_written_ones(probe, tmp_path, old_live, kept):
    record = tmp_path / "verified.json"
    record.write_text(json.dumps({"identity": {"live": old_live}}))
    probe.main(["--out", str(record), "--live", "--merge-base", "b" * 40, "--merge-head", "feat/x"],
               out=io.StringIO(), ctx_factory=FakeGitHub, sleep=lambda s: None)
    live = json.loads(record.read_text())["identity"]["live"]
    assert {k: v for k, v in live.items() if k not in ("date", "questions")} == kept
    assert live["date"] != "2026-12-01" and "old" not in live["questions"] and "commit-as-app" in live["questions"]


def test_only_writes_nothing(probe, tmp_path):
    record = tmp_path / "verified.json"
    out = io.StringIO()
    assert probe.main(["--out", str(record), "--only", "app"], out=out, ctx_factory=lambda: FakeCtx(reads())) == 0
    assert not record.exists() and out.getvalue().endswith("1 of 1 questions hold; not written (--only)\n")


def test_no_token_is_exit_2(probe, tmp_path):
    def broken():
        raise probe.app_token.TokenError("the Keychain entry `agent-app-key` cannot be read (security exit 44)")
    out = io.StringIO()
    assert probe.main(["--out", str(tmp_path / "v.json")], out=out, ctx_factory=broken) == 2
    assert out.getvalue() == "probe: the Keychain entry `agent-app-key` cannot be read (security exit 44)\n"


@pytest.mark.parametrize("argv", [["--live"], ["--live", "--merge-base", "b"], ["--live", "--merge-base", "b",
                                                                                 "--merge-head", "h", "--only", "app"]])
def test_live_needs_both_refs_and_no_only(probe, argv, capsys):
    with pytest.raises(SystemExit) as exc:
        probe.main(argv, ctx_factory=lambda: FakeCtx(reads()))
    assert exc.value.code == 2


def test_the_committed_record_holds_no_token_and_answers_the_reads(probe):
    data = json.loads(probe.VERIFIED.read_text(encoding="utf-8"))
    ident = data["identity"]
    assert ident["schema"] == "identity-probe/1" and list(ident["questions"]) == list(probe.READS)
    assert all(q["status"] in ("holds", "fails", "inconclusive") for q in ident["questions"].values())
    text = json.dumps(ident)
    assert "ghs_" not in text and "BEGIN" not in text and "/Users/" not in text
