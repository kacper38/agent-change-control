"""install.sh in user scope (`CLAUDE_DIR`): the manifest paths around the 2026-11-01 rename;
and in repo scope (`--into`): the forge column of kit.manifest (plan step A5).

A pre-rename install left `claude-platform-setup.manifest`; the installer now writes
`agent-change-control.manifest`. These tests run the real script against a temporary
`CLAUDE_DIR` or target repo so neither `~/.claude` nor the repo is touched.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
INSTALL = ROOT / "install.sh"
NEW = "agent-change-control.manifest"
LEGACY = "claude-platform-setup.manifest"


def run(dest: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": os.environ["PATH"], "HOME": str(dest.parent), "CLAUDE_DIR": str(dest)}
    return subprocess.run(["bash", str(INSTALL), *args], cwd=ROOT, env=env, text=True, capture_output=True)


def listed(manifest: pathlib.Path) -> list[str]:
    return [ln for ln in manifest.read_text().splitlines() if ln and not ln.startswith("#")]


def legacy_install(dest: pathlib.Path, files: list[str]) -> None:
    """What a pre-rename `install.sh` left behind: the files and a legacy manifest naming them."""
    for rel in files:
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("old\n")
    (dest / LEGACY).write_text("# claude-platform-setup — installed earlier @ abc1234\n" + "\n".join(files) + "\n")


def test_uninstall_reads_a_legacy_manifest(tmp_path: pathlib.Path) -> None:
    dest = tmp_path / "claude"
    dest.mkdir()
    legacy_install(dest, ["agents/old-agent.md", "skills/old/SKILL.md"])

    r = run(dest, "--uninstall")

    assert r.returncode == 0, r.stderr
    assert not (dest / "agents/old-agent.md").exists()
    assert not (dest / "skills/old/SKILL.md").exists()
    assert not (dest / LEGACY).exists()


def test_reinstall_over_a_legacy_install_keeps_one_manifest_with_the_legacy_entries(tmp_path: pathlib.Path) -> None:
    dest = tmp_path / "claude"
    dest.mkdir()
    legacy_install(dest, ["agents/old-agent.md"])

    r = run(dest)

    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in dest.glob("*.manifest")) == [NEW]
    entries = listed(dest / NEW)
    assert "agents/infra-reviewer.md" in entries and (dest / "agents/infra-reviewer.md").exists()
    assert "agents/old-agent.md" in entries and (dest / "agents/old-agent.md").exists()
    assert len(entries) == len(set(entries)), "manifest entries are unique"

    r = run(dest, "--uninstall")

    assert r.returncode == 0, r.stderr
    assert not (dest / "agents/old-agent.md").exists(), "the legacy-only file is still tracked after a reinstall"
    assert not (dest / "agents/infra-reviewer.md").exists()
    assert not list(dest.glob("*.manifest"))


def test_uninstall_with_both_manifests_removes_the_union(tmp_path: pathlib.Path) -> None:
    dest = tmp_path / "claude"
    dest.mkdir()
    legacy_install(dest, ["agents/legacy-only.md"])
    (dest / "agents/new-only.md").write_text("new\n")
    (dest / NEW).write_text("# agent-change-control — installed later @ def5678\nagents/new-only.md\n")

    r = run(dest, "--uninstall")

    assert r.returncode == 0, r.stderr
    assert not (dest / "agents/legacy-only.md").exists()
    assert not (dest / "agents/new-only.md").exists()
    assert not list(dest.glob("*.manifest"))


def test_uninstall_without_any_manifest_refuses(tmp_path: pathlib.Path) -> None:
    dest = tmp_path / "claude"
    dest.mkdir()

    r = run(dest, "--uninstall")

    assert r.returncode == 1
    assert "nothing to uninstall" in r.stderr
    assert not list(dest.iterdir())


def test_manifest_entries_outside_claude_dir_are_skipped(tmp_path: pathlib.Path) -> None:
    dest = tmp_path / "claude"
    dest.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("keep\n")
    (dest / "agents").mkdir()
    (dest / "agents/ok.md").write_text("old\n")
    (dest / LEGACY).write_text(f"# legacy\n{outside}\n../outside.txt\nagents/ok.md\n")

    r = run(dest)  # a reinstall merges the legacy manifest

    assert r.returncode == 0, r.stderr
    entries = listed(dest / NEW)
    assert "agents/ok.md" in entries
    assert not any(e.startswith("/") or ".." in e for e in entries)

    (dest / NEW).write_text(f"# new\n{outside}\n../outside.txt\nagents/ok.md\n")
    r = run(dest, "--uninstall")

    assert r.returncode == 0, r.stderr
    assert outside.read_text() == "keep\n"
    assert "unsafe manifest entry" in r.stderr
    assert not (dest / "agents/ok.md").exists()


# --- repo scope: the forge column ----------------------------------------------

ADO_ORIGIN = "https://org@dev.azure.com/org/project/_git/repo"
GITHUB_ORIGIN = "https://github.com/owner/repo.git"
GITHUB_ONLY = [".github/workflows/label-lint.yml", ".github/ISSUE_TEMPLATE/task.yml",
               ".github/ISSUE_TEMPLATE/bug.yml", ".github/ISSUE_TEMPLATE/config.yml",
               ".github/workflows/agent-approval-check.yml", ".github/rulesets/main.json"]
ADO_ONLY = {"azure-pipelines.yml": "ci/azure-pipelines.yml",
            "azure-pipelines-label-lint.yml": "ci/azure-pipelines-label-lint.yml"}


def target_repo(tmp_path: pathlib.Path, origin: str | None) -> pathlib.Path:
    t = tmp_path / "target"
    t.mkdir()
    subprocess.run(["git", "init", "-q", str(t)], check=True, capture_output=True)
    if origin:
        subprocess.run(["git", "-C", str(t), "remote", "add", "origin", origin], check=True)
    return t


def into(target: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": os.environ["PATH"], "HOME": str(target.parent)}
    return subprocess.run(["bash", str(INSTALL), "--into", str(target), *args], cwd=ROOT, env=env, text=True,
                          capture_output=True)


def forge_of(target: pathlib.Path) -> list[str]:
    return [ln for ln in (target / ".claude/kit-version").read_text().splitlines() if ln.startswith("forge:")]


def assert_ado_files(t: pathlib.Path) -> None:
    for dst, src in ADO_ONLY.items():
        assert (t / dst).read_bytes() == (ROOT / src).read_bytes(), dst
    assert (t / "tools/testguard/ado_pr_context.py").exists(), "the guards job calls it"
    assert not (t / ".github/workflows").exists() and not (t / ".github/ISSUE_TEMPLATE").exists()
    assert (t / ".github/hooks/guard.json").exists(), "Copilot reads .github/hooks on any forge"
    assert forge_of(t) == ["forge: ado"]


def assert_github_files(t: pathlib.Path) -> None:
    for rel in GITHUB_ONLY:
        assert (t / rel).exists(), rel
    assert not any((t / dst).exists() for dst in ADO_ONLY)
    assert "azure-pipelines" not in (t / ".claude/kit-manifest.sha256").read_text()
    assert forge_of(t) == ["forge: github"]


def test_ado_target_gets_the_pipelines_not_the_workflows_and_a_second_run_changes_nothing(tmp_path):
    t = target_repo(tmp_path, ADO_ORIGIN)

    r = into(t)

    assert r.returncode == 0, r.stderr
    assert_ado_files(t)
    assert "forge: ado (detected: Azure DevOps origin); entries for the other forge skipped: 6" in r.stdout
    r = into(t)
    assert r.returncode == 0, r.stderr
    assert "changes: 0 " in r.stdout, r.stdout
    (t / "azure-pipelines.yml").write_text("# owned by the project now\n")
    r = into(t)
    assert "changes: 0 " in r.stdout and (t / "azure-pipelines.yml").read_text() == "# owned by the project now\n"


@pytest.mark.parametrize("origin,forge", [
    ("git@ssh.dev.azure.com:v3/org/project/repo", "ado"),
    ("https://org.visualstudio.com/DefaultCollection/project/_git/repo", "ado"),
    ("org@vs-ssh.visualstudio.com:v3/org/project/repo", "ado"),
    ("https://DEV.AZURE.COM/org/project/_git/repo", "ado"),
    (GITHUB_ORIGIN, "github"),
    ("git@github.com:owner/dev.azure.com.git", "github"),
    (None, "github"),
])
def test_origin_detection(tmp_path, origin, forge):
    t = target_repo(tmp_path, origin)
    assert into(t).returncode == 0
    assert forge_of(t) == [f"forge: {forge}"]


def test_github_target_is_unchanged(tmp_path):
    t = target_repo(tmp_path, GITHUB_ORIGIN)

    r = into(t)

    assert r.returncode == 0, r.stderr
    assert_github_files(t)
    assert "changes: 0 " in into(t).stdout


def test_explicit_forge_overrides_detection_and_leaves_other_forge_files_in_place(tmp_path):
    t = target_repo(tmp_path, ADO_ORIGIN)
    assert into(t, "--forge", "github").returncode == 0
    assert_github_files(t)

    r = into(t, "--forge", "ado", "--force")

    assert r.returncode == 0, r.stderr
    for dst, src in ADO_ONLY.items():
        assert (t / dst).read_bytes() == (ROOT / src).read_bytes(), dst
    assert (t / ".github/workflows/label-lint.yml").exists(), "never deletes"
    assert "note: .github/workflows/label-lint.yml is for github targets; left in place" in r.stdout
    assert forge_of(t) == ["forge: ado"]


@pytest.mark.parametrize("args,message", [
    (["--forge", "gitlab"], "--forge takes github or ado"),
    (["--forge"], "--forge takes github or ado"),
    (["--frobnicate"], "unknown argument: --frobnicate"),
    (["--boundary", "x"], "--boundary takes own or client"),
    (["--boundary"], "--boundary takes own or client"),
])
def test_bad_arguments_are_refused_before_any_copy(tmp_path, args, message):
    t = target_repo(tmp_path, None)
    r = into(t, *args)
    assert r.returncode == 1 and message in r.stderr
    assert not (t / ".claude").exists()


# --- repo scope: the boundary of a new target (plan step 1.8) ------------------

def boundary_of(target: pathlib.Path) -> str:
    return json.loads((target / ".claude/guard.json").read_text())["boundary"]


def test_a_new_target_gets_boundary_client_and_a_second_run_changes_nothing(tmp_path):
    t = target_repo(tmp_path, None)

    r = into(t)

    assert r.returncode == 0, r.stderr
    assert boundary_of(t) == "client"
    assert "  boundary: client (new file)" in r.stdout
    # items #103, #107, #111 and #112: the kit's own `owner_verbs`, `identity`, `approval` and `app` lines, if it has
    # them, are the only lines a new target does not get
    kit = [ln for ln in (ROOT / ".claude/guard.json").read_text().splitlines()
           if not any(f'"{k}"' in ln for k in ("owner_verbs", "identity", "approval", "app"))]
    got = (t / ".claude/guard.json").read_text().splitlines()
    changed = [(a, b) for a, b in zip(kit, got) if a != b]
    assert [a for a, _ in changed][0] == '  "boundary": "own",' and len(kit) == len(got)
    # item #69: the kit's workflows bind the kit's reviewed files; a new target lists none of its own yet
    assert [b for _, b in changed] == ['  "boundary": "client",', '  "workflows": []']
    assert json.loads((ROOT / ".claude/guard.json").read_text())["workflows"]
    assert json.loads((t / ".claude/guard.json").read_text())["workflows"] == []
    r = into(t)
    assert "changes: 0 " in r.stdout and "  boundary: left as is (existing file)" in r.stdout
    assert "note: .claude/guard.json exists; boundary left as it is (check it: client is the default for new " \
           "targets)" in r.stdout


@pytest.mark.parametrize("workflows", [
    '  "workflows": [\n    {"name": "a", "sha256": "' + "0" * 64 + '"}\n  ],\n',
    "",
    '  "workflows": [],\n  "workflows": [],\n',
    # one key on one line and another over two: the one-line count is 1, the count of keys is not
    '  "workflows": [],\n  "workflows": [\n  ],\n',
], ids=["three-lines", "missing", "twice", "one-line-and-another"])
def test_init_stops_before_any_copy_unless_workflows_is_on_one_line(tmp_path, workflows):
    # review round 2 of item #69: the check before any copy, on a kit whose guard.json holds the list otherwise
    kit = tmp_path / "kit"
    (kit / ".claude").mkdir(parents=True)
    (kit / "install.sh").write_bytes(INSTALL.read_bytes())
    (kit / ".claude/guard.json").write_text('{\n  "boundary": "own",\n' + workflows + '  "telemetry_dir": "x"\n}\n')
    t = target_repo(tmp_path, None)
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path)}
    r = subprocess.run(["bash", str(kit / "install.sh"), "--into", str(t)], cwd=kit, env=env, text=True,
                       capture_output=True)
    assert r.returncode == 1, r.stdout + r.stderr
    assert 'expected "workflows": [...] on exactly one line' in r.stderr
    assert sorted(p.name for p in t.iterdir()) == [".git"]


def kit_copy(tmp_path: pathlib.Path, guard: str) -> pathlib.Path:
    """A kit of install.sh, a one-line kit.manifest and the given .claude/guard.json."""
    kit = tmp_path / "kit"
    (kit / ".claude").mkdir(parents=True)
    (kit / "install.sh").write_bytes(INSTALL.read_bytes())
    (kit / "kit.manifest").write_text("init .claude/guard.json\n")
    (kit / ".claude/guard.json").write_text(guard)
    return kit


def into_from(kit: pathlib.Path, target: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": os.environ["PATH"], "HOME": str(target.parent)}
    return subprocess.run(["bash", str(kit / "install.sh"), "--into", str(target), *args], cwd=kit, env=env,
                          text=True, capture_output=True)


def delegating_guard() -> str:
    """The kit's own guard.json with the owner verbs delegated, as the kit owner commits it (item #103)."""
    lines = (ROOT / ".claude/guard.json").read_text().splitlines(keepends=True)
    if not any('"owner_verbs"' in ln for ln in lines):
        at = next(i for i, ln in enumerate(lines) if '"boundary"' in ln) + 1
        lines.insert(at, '  "owner_verbs": "delegated",\n')
    return "".join(lines)


@pytest.mark.parametrize("boundary", ["client", "own"])
def test_a_new_target_never_inherits_the_kits_owner_verbs(tmp_path, boundary):
    kit = kit_copy(tmp_path, delegating_guard())
    t = target_repo(tmp_path, None)

    r = into_from(kit, t, "--boundary", boundary)

    assert r.returncode == 0, r.stderr
    mine = json.loads((kit / ".claude/guard.json").read_text())
    got = json.loads((t / ".claude/guard.json").read_text())
    assert mine["owner_verbs"] == "delegated" and "owner_verbs" not in got
    drop = ("owner_verbs", "identity", "approval", "app")  # #107, #111, #112: nor identity, approval or the App
    assert got == {**{k: v for k, v in mine.items() if k not in drop}, "boundary": boundary, "workflows": []}


IDENTITY_LINE = ('  "identity": {"logins": ["agent-x[bot]"], "emails": ["1+agent-x[bot]@users.noreply.github.com", '
                 '"a/b@box.invalid"]},\n')


def identity_guard() -> str:
    """The kit's own guard.json with an `identity` line, as the kit owner commits it (item #107)."""
    lines = (ROOT / ".claude/guard.json").read_text().splitlines(keepends=True)
    if not any('"identity"' in ln for ln in lines):
        at = next(i for i, ln in enumerate(lines) if '"boundary"' in ln) + 1
        lines.insert(at, IDENTITY_LINE)
    return "".join(lines)


@pytest.mark.parametrize("boundary", ["client", "own"])
def test_a_new_target_never_inherits_the_kits_identity(tmp_path, boundary):
    kit = kit_copy(tmp_path, identity_guard())
    t = target_repo(tmp_path, None)

    r = into_from(kit, t, "--boundary", boundary)

    assert r.returncode == 0, r.stderr
    mine = json.loads((kit / ".claude/guard.json").read_text())
    got = json.loads((t / ".claude/guard.json").read_text())
    assert mine["identity"]["logins"] and "identity" not in got
    drop = ("identity", "owner_verbs", "approval", "app")
    assert got == {**{k: v for k, v in mine.items() if k not in drop}, "boundary": boundary, "workflows": []}


@pytest.mark.parametrize("tail", [
    '  "telemetry_dir": "x",\n  "identity": {"logins": ["a[bot]"]}\n}\n',
    '  "identity": {\n    "logins": ["a[bot]"]},\n  "telemetry_dir": "x"\n}\n',
    '  "identity": {"logins": ["a[bot]"]},\n  "identity": {"logins": ["b[bot]"]},\n  "telemetry_dir": "x"\n}\n',
    '  "telemetry_dir": "x", "identity": {"logins": ["a[bot]"]},\n  "scratch_md_mode": "ask"\n}\n',
    # review 1 of #107: first on a line it shares; dropping the line would drop the other key too
    '  "identity": {"logins": ["a[bot]"]}, "x": {"y": 1},\n  "telemetry_dir": "x"\n}\n',
    '  "identity": {"logins": ["a[bot]"], "emails": []}, "telemetry_dir": "x"},\n  "z": 1\n}\n',
], ids=["last-without-comma", "two-lines", "twice", "shares-a-line", "first-shares-a-line", "closes-later"])
def test_init_stops_before_any_copy_unless_identity_can_be_dropped_safely(tmp_path, tail):
    kit = kit_copy(tmp_path, '{\n  "boundary": "own",\n  "workflows": [],\n' + tail)
    t = target_repo(tmp_path, None)

    r = into_from(kit, t)

    assert r.returncode == 1, r.stdout + r.stderr
    assert 'expected "identity": {...}, (with the comma) on exactly one line of its own' in r.stderr
    assert sorted(p.name for p in t.iterdir()) == [".git"]


@pytest.mark.parametrize("tail", [
    '  "telemetry_dir": "x",\n  "owner_verbs": "delegated"\n}\n',
    '  "owner_verbs":\n    "delegated",\n  "telemetry_dir": "x"\n}\n',
    '  "owner_verbs": "delegated",\n  "owner_verbs": "delegated",\n  "telemetry_dir": "x"\n}\n',
    '  "telemetry_dir": "x", "owner_verbs": "delegated",\n  "scratch_md_mode": "ask"\n}\n',
], ids=["last-without-comma", "two-lines", "twice", "shares-a-line"])
def test_init_stops_before_any_copy_unless_owner_verbs_can_be_dropped_safely(tmp_path, tail):
    kit = kit_copy(tmp_path, '{\n  "boundary": "own",\n  "workflows": [],\n' + tail)
    t = target_repo(tmp_path, None)

    r = into_from(kit, t)

    assert r.returncode == 1, r.stdout + r.stderr
    assert 'expected "owner_verbs": "<word>", (with the comma) on exactly one line of its own' in r.stderr
    assert sorted(p.name for p in t.iterdir()) == [".git"]


def approving_guard() -> str:
    """The kit's own guard.json with `approval: required`, as the kit owner commits it at his switch (item #111)."""
    lines = (ROOT / ".claude/guard.json").read_text().splitlines(keepends=True)
    if not any('"approval"' in ln for ln in lines):
        at = next(i for i, ln in enumerate(lines) if '"boundary"' in ln) + 1
        lines.insert(at, '  "approval": "required",\n')
    return "".join(lines)


@pytest.mark.parametrize("boundary", ["client", "own"])
def test_a_new_target_never_inherits_the_kits_approval(tmp_path, boundary):
    """The host's exact-head merge goes quiet under `approval: required`; a new target's forge requires nothing yet."""
    kit = kit_copy(tmp_path, approving_guard())
    t = target_repo(tmp_path, None)

    r = into_from(kit, t, "--boundary", boundary)

    assert r.returncode == 0, r.stderr
    mine = json.loads((kit / ".claude/guard.json").read_text())
    got = json.loads((t / ".claude/guard.json").read_text())
    assert mine["approval"] == "required" and "approval" not in got
    drop = ("approval", "owner_verbs", "identity", "app")
    assert got == {**{k: v for k, v in mine.items() if k not in drop}, "boundary": boundary, "workflows": []}


@pytest.mark.parametrize("tail", [
    '  "telemetry_dir": "x",\n  "approval": "required"\n}\n',
    '  "approval":\n    "required",\n  "telemetry_dir": "x"\n}\n',
    '  "approval": "required",\n  "approval": "required",\n  "telemetry_dir": "x"\n}\n',
    '  "telemetry_dir": "x", "approval": "required",\n  "scratch_md_mode": "ask"\n}\n',
], ids=["last-without-comma", "two-lines", "twice", "shares-a-line"])
def test_init_stops_before_any_copy_unless_approval_can_be_dropped_safely(tmp_path, tail):
    kit = kit_copy(tmp_path, '{\n  "boundary": "own",\n  "workflows": [],\n' + tail)
    t = target_repo(tmp_path, None)

    r = into_from(kit, t)

    assert r.returncode == 1, r.stdout + r.stderr
    assert 'expected "approval": "<word>", (with the comma) on exactly one line of its own' in r.stderr
    assert sorted(p.name for p in t.iterdir()) == [".git"]


APP_LINE = '  "app": {"id": 1, "login": "agent-x[bot]", "user_id": 2},\n'


def app_guard() -> str:
    """The kit's own guard.json with an `app` line, as the kit owner commits it (item #108)."""
    lines = (ROOT / ".claude/guard.json").read_text().splitlines(keepends=True)
    if not any('"app"' in ln for ln in lines):
        at = next(i for i, ln in enumerate(lines) if '"boundary"' in ln) + 1
        lines.insert(at, APP_LINE)
    return "".join(lines)


@pytest.mark.parametrize("boundary", ["client", "own"])
def test_a_new_target_never_inherits_the_kits_app(tmp_path, boundary):
    """With the kit's `app` the helper's SessionStart hook would aim gh at an App the target never installed (#112)."""
    kit = kit_copy(tmp_path, app_guard())
    t = target_repo(tmp_path, None)

    r = into_from(kit, t, "--boundary", boundary)

    assert r.returncode == 0, r.stderr
    mine = json.loads((kit / ".claude/guard.json").read_text())
    got = json.loads((t / ".claude/guard.json").read_text())
    assert mine["app"]["login"].endswith("[bot]") and "app" not in got
    drop = ("app", "approval", "owner_verbs", "identity")
    assert got == {**{k: v for k, v in mine.items() if k not in drop}, "boundary": boundary, "workflows": []}


@pytest.mark.parametrize("tail", [
    '  "telemetry_dir": "x",\n  "app": {"id": 1}\n}\n',
    '  "app": {\n    "id": 1},\n  "telemetry_dir": "x"\n}\n',
    '  "app": {"id": 1},\n  "app": {"id": 2},\n  "telemetry_dir": "x"\n}\n',
    '  "telemetry_dir": "x", "app": {"id": 1},\n  "scratch_md_mode": "ask"\n}\n',
    '  "app": {"id": 1}, "x": {"y": 1},\n  "telemetry_dir": "x"\n}\n',
], ids=["last-without-comma", "two-lines", "twice", "shares-a-line", "first-shares-a-line"])
def test_init_stops_before_any_copy_unless_app_can_be_dropped_safely(tmp_path, tail):
    kit = kit_copy(tmp_path, '{\n  "boundary": "own",\n  "workflows": [],\n' + tail)
    t = target_repo(tmp_path, None)

    r = into_from(kit, t)

    assert r.returncode == 1, r.stdout + r.stderr
    assert 'expected "app": {...}, (with the comma) on exactly one line of its own' in r.stderr
    assert sorted(p.name for p in t.iterdir()) == [".git"]


OWN_APP_LINE = '  "app": {"id": 9, "login": "own[bot]", "user_id": 8},\n'


@pytest.mark.parametrize("theirs, noted", [(None, True), (OWN_APP_LINE, False)], ids=["kits-app", "own-app"])
def test_an_existing_guard_json_with_the_kits_app_gets_a_note_and_stays(tmp_path, theirs, noted):
    """An install before item #112 copied the kit's `app` line; the upgrade names it and changes nothing (review 1)."""
    kit = kit_copy(tmp_path, app_guard())
    theirs = theirs or next(ln for ln in app_guard().splitlines(keepends=True) if '"app"' in ln)
    t = target_repo(tmp_path, None)
    (t / ".claude").mkdir()
    before = '{\n  "boundary": "client",\n' + theirs + '  "workflows": []\n}\n'
    (t / ".claude/guard.json").write_text(before)

    r = into_from(kit, t)

    assert r.returncode == 0, r.stderr
    assert (t / ".claude/guard.json").read_text() == before
    assert ("names the kit's own GitHub App" in r.stdout) is noted, r.stdout


def test_boundary_own_is_written_when_asked(tmp_path):
    t = target_repo(tmp_path, None)
    r = into(t, "--boundary", "own")
    assert r.returncode == 0, r.stderr
    assert boundary_of(t) == "own" and "  boundary: own (new file)" in r.stdout


@pytest.mark.parametrize("args", [["--boundary", "own"], ["--force"], ["--boundary", "client", "--force"]])
def test_an_existing_guard_json_is_never_touched(tmp_path, args):
    t = target_repo(tmp_path, None)
    (t / ".claude").mkdir()
    mine = b'{\n  "boundary": "client",\n  "protected_branches": ["trunk"]\n}\n'
    (t / ".claude/guard.json").write_bytes(mine)

    r = into(t, *args)

    assert r.returncode == 0, r.stderr
    assert (t / ".claude/guard.json").read_bytes() == mine
    assert "boundary: left as is (existing file)" in r.stdout


def test_the_skill_and_the_orchestration_tools_land_in_the_target(tmp_path):
    t = target_repo(tmp_path, None)
    assert into(t).returncode == 0
    for name in ("SKILL.md", "brief-template.md", "brief-example.md"):
        got = (t / ".claude/skills/orchestrate" / name).read_bytes()
        assert got == (ROOT / "skills/orchestrate" / name).read_bytes(), name
    for name in ("assert_run.py", "brief_lint.py"):
        assert (t / "tools/orchestration" / name).read_bytes() == (ROOT / "tools/orchestration" / name).read_bytes()


PHASE_2_TOOLS = ("tools/identity/app_token.py", "tools/guard/decision_line.py", "tools/guard/approval_check.py")


@pytest.mark.parametrize("origin", [GITHUB_ORIGIN, ADO_ORIGIN])
def test_the_identity_helper_and_the_two_checks_land_in_the_target(tmp_path, origin):
    """Item #112: the helper the kit's SessionStart hook runs, and the scripts the approval workflow runs."""
    t = target_repo(tmp_path, origin)
    assert into(t).returncode == 0
    for rel in PHASE_2_TOOLS:
        assert (t / rel).read_bytes() == (ROOT / rel).read_bytes(), rel
    assert not (t / "tools/identity/probe.py").exists(), "the probe reads the kit's own repository only"
    hooks = json.loads((t / ".claude/settings.json").read_text())["hooks"]
    commands = [h["command"] for group in hooks.values() for entry in group for h in entry["hooks"]]
    prefix = 'python3 "${CLAUDE_PROJECT_DIR:-.}"/'
    assert commands and [c for c in commands if not c.startswith(prefix)] == [], "every hook runs a script of the kit"
    ran = {c[len(prefix):].split()[0] for c in commands}
    assert "tools/identity/app_token.py" in ran
    assert [p for p in ran if not (t / p).is_file()] == [], "every hook of the kit's settings runs a file it ships"
    if origin == GITHUB_ORIGIN:  # the kit's ruleset carries nothing of the kit's own forge (review 1 of #112)
        ruleset = json.loads((t / ".github/rulesets/main.json").read_text())
        assert not {"id", "source", "source_type", "node_id", "_links", "created_at", "updated_at"} & set(ruleset)
        assert ruleset["bypass_actors"] == []
        checks = [c for r in ruleset["rules"] if r["type"] == "required_status_checks"
                  for c in r["parameters"]["required_status_checks"]]
        assert checks and {c.get("integration_id") for c in checks} == {15368}, "GitHub Actions, one app everywhere"
    workflow = (ROOT / ".github/workflows/agent-approval-check.yml").read_text()
    for rel in ("tools/guard/decision_line.py", "tools/guard/approval_check.py"):
        assert f"python3 {rel}" in workflow, rel
