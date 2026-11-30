"""Rows of decision-line (item #107, Phase 2 plan step 2.2 and 2.6, section 6 line 7; criterion 8 of #107).

A pull request that changes a control (the guard's own list of guarded paths, plus the plan's six places) passes
only with an added line in DECISIONS.md. The listing is the forge's: `filename`, `status`, `previous_filename`,
`patch` (hunks only, no file header)."""

import importlib.util
import json
import pathlib

import pytest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("decision_line", HERE.parent / "decision_line.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def dl():
    return _load()


def f(name, status="modified", patch="@@ -1 +1,2 @@\n x\n+y", previous=None):
    d = {"filename": name, "status": status, "patch": patch}
    if previous:
        d["previous_filename"] = previous
    return d


LINE = f("DECISIONS.md", patch="@@ -10,0 +11 @@\n+- Decision: why, what changes it.")


def judge(dl, files, changed=None):
    return dl.judge(files, len(files) if changed is None else changed, str(ROOT))


# criterion 8, as written
def test_guard_py_alone_fails(dl):
    state, why = judge(dl, [f("tools/guard/guard.py")])
    assert state == "failure" and "tools/guard/guard.py" in why and "DECISIONS.md" in why


def test_guard_py_with_a_decisions_line_passes(dl):
    assert judge(dl, [f("tools/guard/guard.py"), LINE])[0] == "success"


def test_docs_only_passes(dl):
    assert judge(dl, [f("README.md"), f("docs/SYSTEM.md")]) == ("success", "no control changed")


def test_a_rename_out_of_a_listed_path_fails(dl):
    files = [f("docs/old-guard.py", status="renamed", previous="tools/guard/guard.py")]
    state, why = judge(dl, files)
    assert state == "failure" and "tools/guard/guard.py" in why


def test_removals_only_in_decisions_md_fail(dl):
    files = [f("tools/guard/guard.py"), f("DECISIONS.md", patch="@@ -11 +10,0 @@\n-- Decision: gone.")]
    assert judge(dl, files)[0] == "failure"


# held out in plan section 4
def test_a_removed_file_on_a_listed_path_fails(dl):
    files = [f("tools/tracker/tracker.py", status="removed", patch="@@ -1 +0,0 @@\n-x")]
    assert judge(dl, files)[0] == "failure"


def test_a_rename_into_a_listed_path_fails(dl):
    assert judge(dl, [f("tools/box/x.py", status="renamed", previous="docs/x.py")])[0] == "failure"


@pytest.mark.parametrize("listed, changed", [(4, 5), (3000, 3000), (3000, 3400)])
def test_a_listing_the_forge_cut_short_fails(dl, listed, changed):
    files = [f(f"docs/n{i}.md") for i in range(listed)]
    state, why = judge(dl, files, changed)
    assert state == "failure" and "listing" in why


# the list: the guard's own, and the six places of section 6, line 7
@pytest.mark.parametrize("path", [
    "tools/orchestration/assert_run.py", "tools/review/x.py", "tools/egress/screen.py", "tools/box/box.py",
    "tools/identity/app_token.py", ".github/rulesets/main.json",
    ".claude/settings.json", ".claude/guard.json", ".github/workflows/ci.yml", ".github/hooks/guard.json",
    ".claude/agents/code-reviewer.md", ".claude/workflows/review-panel.js", "tools/tracker/tracker.py",
    "tools/testguard/x.sh", "tools/scan/latest_tag.py", "tools/commit_msg.py", "tools/guard/decision_line.py",
])
def test_every_control_needs_a_line(dl, path):
    assert judge(dl, [f(path)])[0] == "failure"
    assert judge(dl, [f(path), LINE])[0] == "success"


@pytest.mark.parametrize("path", ["docs/tools/box/x.md", "tools/tests/test_install.py", "install.sh", "README.md"])
def test_an_ordinary_file_needs_none(dl, path):
    assert judge(dl, [f(path)]) == ("success", "no control changed")


def test_a_blank_added_line_is_no_line(dl):
    files = [f("tools/guard/guard.py"), f("DECISIONS.md", patch="@@ -10,0 +11 @@\n+   ")]
    assert judge(dl, files)[0] == "failure"


def test_decisions_md_without_a_patch_fails(dl):
    files = [f("tools/guard/guard.py"), {"filename": "DECISIONS.md", "status": "modified"}]
    assert judge(dl, files)[0] == "failure"


def test_an_added_line_that_starts_with_plus_signs_counts(dl):
    files = [f("tools/guard/guard.py"), f("DECISIONS.md", patch="@@ -10,0 +11 @@\n+++ a line of its own")]
    assert judge(dl, files)[0] == "success"


def test_decisions_md_below_the_top_is_no_line(dl):
    files = [f("tools/guard/guard.py"), f("docs/DECISIONS.md", patch="@@ -0,0 +1 @@\n+- Decision.")]
    assert judge(dl, files)[0] == "failure"


# main(): the forge as a stand-in; no network
class Forge:
    def __init__(self, pr, files, later=None):
        self.pr, self.files, self.later, self.calls, self.reads = pr, files, later, [], 0

    def __call__(self, args):
        self.calls.append(args)
        path = next(a for a in args if a.startswith("repos/"))
        if path.endswith("/files?per_page=100"):
            return "".join(json.dumps(x) + "\n" for x in self.files)
        if "/statuses/" in path:
            return "{}"
        self.reads += 1
        return json.dumps(self.later if self.later and self.reads > 1 else self.pr)


def pr(base="main", default="main", state="open", changed=1, sha="a" * 40):
    return {"number": 7, "state": state, "changed_files": changed, "head": {"sha": sha},
            "base": {"ref": base, "repo": {"default_branch": default}}}


def tree(tmp_path, identity=True):
    (tmp_path / ".claude").mkdir()
    cfg = {"boundary": "own"}
    if identity:
        cfg["identity"] = {"logins": ["agent-x[bot]"], "emails": ["1+agent-x[bot]@users.noreply.github.com"]}
    (tmp_path / ".claude/guard.json").write_text(json.dumps(cfg))
    return str(tmp_path)


def run(dl, forge, root, capsys):
    code = dl.main(["--repo", "o/r", "--pr", "7", "--root", root, "--post"], gh=forge)
    return code, capsys.readouterr().out


def status_calls(forge):
    return [c for c in forge.calls if any("/statuses/" in a for a in c)]


def test_main_posts_failure_on_the_head(dl, tmp_path, capsys):
    forge = Forge(pr(), [f("tools/guard/guard.py")])
    code, out = run(dl, forge, tree(tmp_path), capsys)
    (call,) = status_calls(forge)
    assert code == 0 and f"repos/o/r/statuses/{'a' * 40}" in call
    assert "state=failure" in call and "context=decision-line" in call


def test_main_posts_success_for_docs(dl, tmp_path, capsys):
    forge = Forge(pr(), [f("README.md")])
    run(dl, forge, tree(tmp_path), capsys)
    (call,) = status_calls(forge)
    assert "state=success" in call


def test_without_identity_no_status_and_not_configured(dl, tmp_path, capsys):
    forge = Forge(pr(), [f("tools/guard/guard.py")])
    code, out = run(dl, forge, tree(tmp_path, identity=False), capsys)
    assert code == 0 and forge.calls == [] and "not configured" in out


def test_a_pull_request_into_another_branch_gets_no_status(dl, tmp_path, capsys):
    forge = Forge(pr(base="feat/x"), [f("tools/guard/guard.py")])
    code, out = run(dl, forge, tree(tmp_path), capsys)
    assert code == 0 and status_calls(forge) == [] and "feat/x" in out


def test_a_head_that_moved_during_the_run_gets_no_status(dl, tmp_path, capsys):
    """Review 1 of #107: the listing may be of another head than the one the status would stand on."""
    forge = Forge(pr(sha="a" * 40), [f("README.md")], later=pr(sha="d" * 40))
    code, out = run(dl, forge, tree(tmp_path), capsys)
    assert code == 0 and status_calls(forge) == [] and "moved" in out


def test_a_closed_pull_request_gets_no_status(dl, tmp_path, capsys):
    forge = Forge(pr(state="closed"), [f("tools/guard/guard.py")])
    run(dl, forge, tree(tmp_path), capsys)
    assert status_calls(forge) == []


def test_no_pull_request_number_is_no_status(dl, tmp_path, capsys):
    forge = Forge(pr(), [])
    code = dl.main(["--repo", "o/r", "--pr", "", "--root", tree(tmp_path), "--post"], gh=forge)
    assert code == 0 and forge.calls == []


@pytest.mark.parametrize("bad", ["7; rm -rf /", "-1", "07a"])
def test_an_odd_pull_request_number_is_refused(dl, tmp_path, capsys, bad):
    forge = Forge(pr(), [])
    assert dl.main(["--repo", "o/r", "--pr", bad, "--root", tree(tmp_path), "--post"], gh=forge) == 2
    assert forge.calls == []
