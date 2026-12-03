"""Rows of `assert_run.py ruleset` (item #107, criterion 6; Phase 2 plan step 2.2, part 3).

The committed .github/rulesets/main.json is the gate's configuration under review; the live ruleset of the same name
must equal it, and the repository's default workflow token must be `read` and unable to approve. Before the switch
(step 2.7) the two differ by design, so the check fails there."""
import copy
import importlib.util
import io
import json
import pathlib

import pytest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FILE = ROOT / ".github" / "rulesets" / "main.json"


@pytest.fixture(scope="module")
def ar():
    spec = importlib.util.spec_from_file_location("assert_run", HERE.parent / "assert_run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def wanted():
    return json.loads(FILE.read_text())


def live(**over):
    """The live ruleset as the forge returns it: the file's keys and the forge's own."""
    d = {"id": 26124070, "source_type": "Repository", "source": "o/r", "node_id": "x", "created_at": "t",
         "updated_at": "t", "current_user_can_bypass": "never", "_links": {}, **copy.deepcopy(wanted())}
    d.update(over)
    return d


LISTING = [{"id": 26124070, "name": "main: PR + green ci, no force, no delete", "target": "branch"}]
TOKEN = {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False}


def check(ar, live_rs=None, listing=LISTING, token=TOKEN, want=None):
    return ar.check_ruleset(want or wanted(), listing, live() if live_rs is None else live_rs, token)


def test_the_file_holds_the_plans_ruleset():
    w = wanted()
    rules = {r["type"]: r.get("parameters") for r in w["rules"]}
    checks = rules["required_status_checks"]["required_status_checks"]
    assert [c["context"] for c in checks] == ["ci", "agent-approval-check", "decision-line"]
    assert {c["integration_id"] for c in checks} == {15368}
    assert rules["pull_request"]["required_approving_review_count"] == 0
    assert rules["pull_request"]["dismiss_stale_reviews_on_push"] is True
    assert w["bypass_actors"] == [] and w["enforcement"] == "active"
    assert w["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"]
    assert {"deletion", "non_fast_forward"} <= set(rules)


def test_equal_live_ruleset_passes(ar):
    assert check(ar) == []


def test_order_of_rules_and_checks_does_not_matter(ar):
    rs = live()
    rs["rules"] = list(reversed(rs["rules"]))
    rsc = next(r for r in rs["rules"] if r["type"] == "required_status_checks")
    rsc["parameters"]["required_status_checks"].reverse()
    assert check(ar, rs) == []


def _with(change):
    rs = live()
    change(rs)
    return rs


def _rule(rs, kind):
    return next(r for r in rs["rules"] if r["type"] == kind)


DIFFERENCES = [
    (lambda rs: rs.update(bypass_actors=[{"actor_id": 1, "actor_type": "RepositoryRole"}]), "bypass_actors"),
    (lambda rs: rs.update(enforcement="evaluate"), "enforcement"),
    (lambda rs: rs["conditions"]["ref_name"].update(include=["refs/heads/other"]), "conditions"),
    (lambda rs: _rule(rs, "pull_request")["parameters"].update(dismiss_stale_reviews_on_push=False), "pull_request"),
    (lambda rs: _rule(rs, "required_status_checks")["parameters"]["required_status_checks"].pop(), "decision-line"),
    (lambda rs: _rule(rs, "required_status_checks")["parameters"]["required_status_checks"][1].pop("integration_id"),
     "agent-approval-check"),
    (lambda rs: rs["rules"].remove(_rule(rs, "deletion")), "deletion"),
    (lambda rs: rs["rules"].append({"type": "update"}), "update"),
]


@pytest.mark.parametrize("change, word", DIFFERENCES)
def test_each_difference_fails_and_is_named(ar, change, word):
    got = check(ar, _with(change))
    assert got and all(p.startswith("FAIL") for p in got) and any(word in p for p in got), got


def test_the_ruleset_as_found_today_fails(ar):
    """Before step 2.7: ci only and unpinned, stale reviews kept."""
    def today(rs):
        p = _rule(rs, "required_status_checks")["parameters"]
        p["required_status_checks"] = [{"context": "ci"}]
        _rule(rs, "pull_request")["parameters"]["dismiss_stale_reviews_on_push"] = False
    assert len(check(ar, _with(today))) >= 2


@pytest.mark.parametrize("token, word", [
    ({"default_workflow_permissions": "write", "can_approve_pull_request_reviews": False}, "read"),
    ({"default_workflow_permissions": "read", "can_approve_pull_request_reviews": True}, "approve"),
    ({}, "read"),
])
def test_the_default_workflow_token_must_be_read_and_unable_to_approve(ar, token, word):
    got = check(ar, token=token)
    assert got and any(word in p for p in got), got


@pytest.mark.parametrize("listing", [[], LISTING * 2])
def test_none_or_two_rulesets_of_the_name_fail(ar, listing):
    got = check(ar, listing=listing)
    assert got and got[0].startswith("FAIL")


@pytest.mark.parametrize("which", ["listing", "live", "token"])
def test_what_cannot_be_read_is_a_gap(ar, which):
    args = {"listing": LISTING, "live_rs": live(), "token": TOKEN}
    args[which if which != "live" else "live_rs"] = None
    got = ar.check_ruleset(wanted(), args["listing"], args["live_rs"], args["token"])
    assert got and any(p.startswith("GAP") for p in got), got


def test_a_file_that_is_no_ruleset_fails(ar):
    assert check(ar, want={"rules": "x"})[0].startswith("FAIL")


def test_main_reads_the_forge_and_reports(ar, monkeypatch):
    seen = []

    def gh_api(path, repo):
        seen.append(path)
        if path.endswith("/rulesets"):
            return LISTING
        if path.endswith("/rulesets/26124070"):
            return live()
        if path.endswith("/actions/permissions/workflow"):
            return TOKEN
        raise AssertionError(path)

    monkeypatch.setattr(ar, "gh_api", gh_api)
    out = io.StringIO()
    assert ar.main(["ruleset", "--file", str(FILE)], out=out) == 0
    assert out.getvalue().endswith("assert_run ruleset: PASS\n")
    assert seen == ["repos/{owner}/{repo}/rulesets", "repos/{owner}/{repo}/rulesets/26124070",
                    "repos/{owner}/{repo}/actions/permissions/workflow"]


def test_main_fails_on_a_difference(ar, monkeypatch):
    monkeypatch.setattr(ar, "gh_api", lambda path, repo: LISTING if path.endswith("/rulesets") else
                        (live(enforcement="disabled") if "/rulesets/" in path else TOKEN))
    out = io.StringIO()
    assert ar.main(["ruleset", "--file", str(FILE)], out=out) == 1
    assert "enforcement" in out.getvalue()


# --- rules only: what merge-ready reads as the App (step 2.7) --------------------------------------------------------

def app_view(**over):
    """The live ruleset as the App's installation token reads it: bypass_actors is null (an admin's part)."""
    return live(bypass_actors=None, **over)


def test_rules_only_passes_on_the_apps_view(ar):
    assert ar.check_ruleset(wanted(), LISTING, app_view(), None, full=False) == []


def test_the_full_check_fails_on_the_apps_view(ar):
    got = ar.check_ruleset(wanted(), LISTING, app_view(), None)
    assert any("bypass_actors" in p for p in got) and any(p.startswith("GAP") for p in got), got


@pytest.mark.parametrize("change, word", [d for d in DIFFERENCES if d[1] != "bypass_actors"])
def test_rules_only_still_fails_on_each_rule_difference(ar, change, word):
    rs = _with(change)
    rs["bypass_actors"] = None
    got = ar.check_ruleset(wanted(), LISTING, rs, None, full=False)
    assert got and all(p.startswith("FAIL") for p in got) and any(word in p for p in got), got


def test_rules_only_leaves_out_the_admin_parts_by_design(ar):
    """The named limit: a bypass actor or a write-able workflow token is seen only by the full check."""
    rs = live(bypass_actors=[{"actor_id": 1, "actor_type": "RepositoryRole"}])
    bad = {"default_workflow_permissions": "write", "can_approve_pull_request_reviews": True}
    assert ar.check_ruleset(wanted(), LISTING, rs, bad, full=False) == []


@pytest.mark.parametrize("which", ["listing", "live"])
def test_rules_only_still_reports_a_gap(ar, which):
    args = {"listing": LISTING, "live": app_view()}
    args[which] = None
    got = ar.check_ruleset(wanted(), args["listing"], args["live"], None, full=False)
    assert got and all(p.startswith("GAP") for p in got), got


def test_read_ruleset_rules_only_never_reads_the_token(ar, monkeypatch):
    seen = []

    def gh_api(path, repo):
        seen.append(path)
        if path.endswith("/rulesets"):
            return LISTING
        if path.endswith("/rulesets/26124070"):
            return app_view()
        raise AssertionError(path)

    monkeypatch.setattr(ar, "gh_api", gh_api)
    assert ar.read_ruleset(str(FILE), str(ROOT), full=False) == []
    assert seen == ["repos/{owner}/{repo}/rulesets", "repos/{owner}/{repo}/rulesets/26124070"]
