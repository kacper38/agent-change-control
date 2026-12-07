"""bin/box (tools/box/box.py) without a container: names, tokens, policy, judge settings, mounts, argv."""
import io
import json
import os
import pathlib
import stat
import subprocess
import threading
import time

import pytest


def test_names_and_seats(box):
    for good in ("b", "build-1", "a" * 40):
        assert box.NAME.fullmatch(good)
    for bad in ("", "-x", "Upper", "a b", "a/b", "a" * 41, "../x"):
        assert not box.NAME.fullmatch(bad), bad


@pytest.mark.parametrize("url, slug", [
    ("https://github.com/kacper38/agent-change-control.git", "kacper38/agent-change-control"),
    ("https://github.com/kacper38/agent-change-control", "kacper38/agent-change-control"),
    ("git@github.com:kacper38/agent-change-control.git", "kacper38/agent-change-control"),
    ("ssh://git@github.com/o/r.git", "o/r"),
])
def test_repo_slug(box, url, slug):
    assert box.repo_slug(url) == slug


@pytest.mark.parametrize("url", ["https://gitlab.com/o/r.git", "https://github.com/o", "/local/path", "x"])
def test_repo_slug_refuses_what_is_not_github(box, url):
    with pytest.raises(box.BoxError, match="not a GitHub repository"):
        box.repo_slug(url)


def test_keychain_names_a_missing_entry_and_never_echoes(box, monkeypatch):
    calls = []

    def fake_run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 44, "", "not found")

    monkeypatch.setattr(box.subprocess, "run", fake_run)
    with pytest.raises(box.BoxError, match="agent-box-claude is missing"):
        box.keychain("agent-box-claude")
    assert calls[0][:2] == ["security", "find-generic-password"] and "-w" in calls[0]


def git_repo(path, guard):
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    if guard is not None:
        (path / ".claude").mkdir()
        (path / ".claude" / "guard.json").write_text(guard, encoding="utf-8")
    (path / "f").write_text("x", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t.invalid", "commit", "-q",
                    "-m", "init"], check=True)


@pytest.mark.parametrize("guard, boundary", [('{"boundary": "own"}', "own"), ('{"boundary": "client"}', "client"),
                                             ("{}", ""), ("not json", ""), (None, ""), ("[1]", "")])
def test_committed_boundary(box, tmp_path, guard, boundary):
    git_repo(tmp_path, guard)
    assert box.committed_boundary(str(tmp_path)) == boundary


def test_require_own_reads_the_commit_not_the_working_tree(box, tmp_path):
    git_repo(tmp_path, '{"boundary": "client"}')
    (tmp_path / ".claude" / "guard.json").write_text('{"boundary": "own"}', encoding="utf-8")  # uncommitted
    with pytest.raises(box.BoxError, match="boundary client, not own"):
        box.require_own(str(tmp_path), "HEAD", "the clone")


def test_managed_settings_from_the_real_project_settings(box, box_dir):
    data = box.managed_settings(str(box_dir.parents[1]))
    assert data["allowManagedHooksOnly"] is True and data["model"] == box.MODEL
    assert data["cleanupPeriodDays"] == 90
    commands = [h["command"] for groups in data["hooks"].values() for g in groups for h in g["hooks"]]
    assert commands and all(c.startswith("python3 /judge/tools/") for c in commands), commands
    assert any("guard.py hook pre" in c for c in commands)
    assert data["permissions"]["deny"], "the project's deny list travels with the hooks"


def test_managed_settings_fail_closed_on_a_hook_outside_the_judge(box, tmp_path):
    (tmp_path / ".claude").mkdir()
    settings = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": 'python3 "${CLAUDE_PROJECT_DIR:-.}"/tools/guard/guard.py hook pre'},
        {"type": "command", "command": "python3 /tmp/elsewhere.py"}]}]}}
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
    with pytest.raises(box.BoxError, match="does not resolve to the judge"):
        box.managed_settings(str(tmp_path))


def test_mounts_are_the_five_and_the_judge_and_the_token_are_read_only(box, tmp_path):
    m = box.mounts(str(tmp_path), "b1", "/j", "/m.json", "/jb")
    assert [(dst, ro) for _, dst, ro in m[:5]] == [("/work", False), ("/box-home", False), ("/judge", True),
                                                   ("/etc/claude-code/managed-settings.json", True),
                                                   ("/run/agent-box/github", True)]  # the sixth: test_rust.py
    assert m[4][0] == str(tmp_path / "boxes" / "b1" / "github")  # the folder, so a rename on the host shows inside
    box.check_mounts(m)


@pytest.mark.parametrize("src", ["~", "~/.ssh", "~/.claude", "~/.claude/projects", "~/.config/gh",
                                 "/var/run/docker.sock", "~/.docker"])
def test_check_mounts_refuses_home_credentials_and_the_socket(box, src):
    with pytest.raises(box.BoxError, match="refused mount"):
        box.check_mounts([(os.path.expanduser(src), "/x", True)])


BOT = ("app-x[bot]", "7+app-x[bot]@users.noreply.github.com")


def test_docker_argv_passes_the_claude_token_by_name_no_github_token_and_pins_the_model(box, tmp_path):
    m = box.mounts(str(tmp_path), "b1", "/j", "/m.json", "/jb")
    argv = box.docker_argv("agent-box:abc", "b1", "s1", "def", m, ["claude"], BOT)
    joined = " ".join(argv)
    i = argv.index("CLAUDE_CODE_OAUTH_TOKEN")
    assert argv[i - 1] == "-e" and "CLAUDE_CODE_OAUTH_TOKEN=" not in joined
    assert not [a for a in argv if "GH_TOKEN" in a or "GITHUB_TOKEN" in a], argv
    assert f"-e BOX_GIT_NAME={BOT[0]}" in joined and f"-e BOX_GIT_EMAIL={BOT[1]}" in joined
    assert "-e BOX_SEAT=s1" in joined and "-e BOX_JUDGE=def" in joined and "-e CLAUDE_CONFIG_DIR=/box-home" in joined
    assert "dst=/run/agent-box/github,readonly" in joined
    assert "docker.sock" not in joined and "--privileged" not in joined
    assert "dst=/judge,readonly" in joined
    h = box.HEADLESS
    assert h[h.index("--model") + 1] == box.MODEL and "--dangerously-skip-permissions" in h
    assert not [a for a in h if ">" in a or "<" in a], "no shell redirect: the host captures the output"


def test_rules_off_names_only_rules_the_guard_has(box, box_dir):
    """Guard 0.11.0 (item #66, D9): the box profile replaces the wrapper's KZ_RULES_OFF, so the wrapper sets none,
    and no file of the box or of bin/ names the variable except to say that it is no longer set."""
    argv = box.docker_argv("agent-box:abc", "b1", "s1", "def", [], ["claude"], BOT)
    assert not [a for a in argv if "KZ_RULES_OFF" in a], argv
    assert not hasattr(box, "RULES_OFF")
    here = pathlib.Path(__file__).resolve()
    # source files only: a run that writes bytecode leaves __pycache__/*.pyc of this module, whose docstring names
    # the variable (CI does; the owner's Mac sets PYTHONDONTWRITEBYTECODE)
    files = [p for p in [*box_dir.rglob("*"), *(box_dir.parent.parent / "bin").iterdir()]
             if p.is_file() and p != here and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    for path in files:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            assert "KZ_RULES_OFF" not in line or "no longer" in line, f"{path}: {line}"


def test_run_without_a_terminal_needs_a_brief(box, monkeypatch):
    monkeypatch.setattr(box.sys, "stdin", io.StringIO())
    with pytest.raises(box.BoxError, match="needs a terminal"):
        box.run("b1", "b1", brief=None)


def test_run_refuses_a_missing_brief(box, tmp_path):
    with pytest.raises(box.BoxError, match="no brief"):
        box.run("b1", "b1", brief=str(tmp_path / "nope.md"))


@pytest.mark.parametrize("name, seat, fragment", [("Bad", "s", "not a box name"), ("ok", "a b", "not a seat")])
def test_prepare_refuses_bad_names_before_reading_any_token(box, monkeypatch, name, seat, fragment):
    monkeypatch.setattr(box, "keychain", lambda s: pytest.fail("a token was read"))
    with pytest.raises(box.BoxError, match=fragment):
        box.prepare(name, seat)


PROBED = "agent-box:" + "a" * 40


def gate_record(tmp_path, cli="2.1.323", status="holds", image=PROBED):
    path = tmp_path / "verified.json"
    path.write_text(json.dumps({"canaries": {}, "box": {"cli_version": cli, "image": image, "questions": {
        "hook-deny-checks-off": {"status": status}}}}), encoding="utf-8")
    return str(path)


def unchanged(sha):
    return False


def test_probe_gate_passes_only_on_a_hold_for_the_pinned_cli(box, tmp_path):
    pins = {"CLAUDE_CODE": "2.1.323"}
    box.probe_gate(pins, gate_record(tmp_path), changed=unchanged)
    for cli, status in (("2.1.323", "not_run"), ("2.1.323", "fails"), ("2.1.323", "inconclusive"),
                        ("2.1.300", "holds")):
        with pytest.raises(box.BoxError, match="has not shown that a hook's deny holds"):
            box.probe_gate(pins, gate_record(tmp_path, cli, status), changed=unchanged)
    with pytest.raises(box.BoxError, match="no probe record"):
        box.probe_gate(pins, str(tmp_path / "missing.json"))


def test_the_committed_record_gates_today(box):
    """Until the token questions have run, the committed record must stop every session."""
    record = json.loads(open(box.VERIFIED, encoding="utf-8").read())["box"]["questions"][box.GATE]["status"]
    if record != "holds":
        with pytest.raises(box.BoxError):
            box.probe_gate(box.read_pins())


def test_prepare_checks_the_gate_before_any_token(box, monkeypatch):
    monkeypatch.setattr(box, "keychain", lambda s: pytest.fail("a token was read"))
    monkeypatch.setattr(box, "probe_gate", lambda pins: (_ for _ in ()).throw(box.BoxError("gate")))
    with pytest.raises(box.BoxError, match="gate"):
        box.prepare("b1", "b1")


def test_parse_clone_facts(box):
    sha = "a" * 40
    facts = box.parse_clone_facts(0, f"{sha}\nfeat/x\n{{\"boundary\": \"own\"}}\n")
    assert facts == {"head": sha, "branch": "feat/x", "boundary": "own"}
    assert box.parse_clone_facts(0, f"{sha}\nmain\n")["boundary"] == ""
    for code, out in ((1, f"{sha}\nmain\n"), (0, "not a sha\nmain\n"), (0, "")):
        with pytest.raises(box.BoxError, match="cannot read the box's clone"):
            box.parse_clone_facts(code, out)


def test_clone_facts_never_runs_the_owners_git_in_the_clone(box, monkeypatch):
    seen = []

    def fake_run(argv, **kw):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, "a" * 40 + "\nmain\n{}\n", "")

    monkeypatch.setattr(box.subprocess, "run", fake_run)
    box.clone_facts("agent-box:abc", "/c")
    (argv,) = seen
    assert argv[:2] == ["docker", "run"] and "--network" in argv and argv[argv.index("--network") + 1] == "none"
    assert "type=bind,src=/c,dst=/work,readonly" in argv


def test_write_new_never_replaces_or_follows(box, tmp_path):
    path = tmp_path / "result.json"
    box.write_new(str(path), {"a": 1})
    assert json.loads(path.read_text(encoding="utf-8")) == {"a": 1}
    with pytest.raises(FileExistsError):
        box.write_new(str(path), {"a": 2})
    target = tmp_path / "elsewhere"
    target.write_text("keep", encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises(OSError):
        box.write_new(str(link), {"a": 3})
    assert target.read_text(encoding="utf-8") == "keep"


def test_no_mount_source_holds_the_results_folder(box, tmp_path):
    root = str(tmp_path)
    results = os.path.join(root, "boxes", "b1", "results", "20261120T100000Z")
    m = box.mounts(root, "b1", os.path.join(root, "judge", "x"), os.path.join(root, "boxes", "b1", "m.json"),
                  os.path.join(root, "judge-bin", "x"))
    for src, dst, _ in m:
        src = os.path.realpath(src)
        assert not (results == src or results.startswith(src.rstrip(os.sep) + os.sep)), (src, dst)


def test_probe_gate_refuses_when_tools_box_changed_or_the_record_was_dirty(box, tmp_path):
    pins = {"CLAUDE_CODE": "2.1.323"}
    with pytest.raises(box.BoxError, match="changed since the probed image"):
        box.probe_gate(pins, gate_record(tmp_path), changed=lambda sha: True)
    with pytest.raises(box.BoxError, match="changed since the probed image"):
        box.probe_gate(pins, gate_record(tmp_path, image=PROBED + "-dirty"), changed=unchanged)


def test_box_changed_since(box):
    head = box.git("rev-parse", "HEAD")
    assert box.box_changed_since(head) is False
    assert box.box_changed_since("0" * 40) is True  # not a commit here: counts as changed


def fake_box_run(box, monkeypatch, tmp_path, stdout_text, after_fails=False):
    """run() with the containers faked: what it records from the container's stdout and the clone reads."""
    root = tmp_path / "root"
    monkeypatch.setattr(box, "box_root", lambda: str(root))
    mounts_ = box.mounts(str(root), "b1", "/j", "/m.json", "/jb")
    feed = FakeFeed()
    monkeypatch.setattr(box, "prepare", lambda name, seat: ("agent-box:abc", "def", mounts_, {}, BOT, feed))
    heads = iter(["1" * 40, "2" * 40])

    def facts(image, clone):
        head = next(heads)
        if after_fails and head.startswith("2"):
            raise box.BoxError("cannot read the box's clone")
        return {"head": head, "branch": "feat/x", "boundary": "own"}

    monkeypatch.setattr(box, "clone_facts", facts)
    seen = {}

    def fake_run(argv, **kw):
        seen["argv"], seen["stdin"] = argv, kw["stdin"].read()
        kw["stdout"].write(stdout_text.encode())
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(box.subprocess, "run", fake_run)
    brief = tmp_path / "brief.md"
    brief.write_text("do the thing\n", encoding="utf-8")
    out = io.StringIO()
    code = box.run("b1", "b1", brief=str(brief), out=out)
    path = out.getvalue().split("result ", 1)[1].strip()
    assert feed.stopped == 1, "run() stops the token feed when the session ends"
    seen["argv_identity"] = BOT[1] in " ".join(seen["argv"])
    return code, json.loads(open(path, encoding="utf-8").read()), seen


RESULT = {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.5, "num_turns": 3,
          "session_id": "s1", "result": "done"}


def test_run_records_the_last_stdout_line_and_both_heads(box, monkeypatch, tmp_path):
    code, record, seen = fake_box_run(box, monkeypatch, tmp_path,
                                      "firewall: set\n" + json.dumps(RESULT) + "\n")
    assert code == 0 and record["result"]["session_id"] == "s1" and record["result"]["total_cost_usd"] == 0.5
    assert (record["head_before"], record["head_after"], record["branch_after"]) == ("1" * 40, "2" * 40, "feat/x")
    assert seen["stdin"] == b"do the thing\n" and seen["argv"][-len(box.HEADLESS):] == box.HEADLESS
    assert seen["argv_identity"]
    assert record["brief_sha256"] and record["model"] == box.MODEL


def test_run_fails_on_output_it_cannot_read(box, monkeypatch, tmp_path):
    code, record, _ = fake_box_run(box, monkeypatch, tmp_path, "not json at all\n")
    assert code == 1 and record["result"] is None
    (tmp_path / "2").mkdir()
    code, record, _ = fake_box_run(box, monkeypatch, tmp_path / "2", json.dumps(RESULT, indent=2) + "\n")
    assert code == 1 and record["result"] is None  # multi-line JSON is not the CLI's form; it fails, never guesses


def test_run_records_a_clone_it_cannot_read_after(box, monkeypatch, tmp_path):
    code, record, _ = fake_box_run(box, monkeypatch, tmp_path, json.dumps(RESULT) + "\n", after_fails=True)
    assert code == 0 and record["head_after"] is None and record["head_before"] == "1" * 40


# --- the App's token for the box (Phase 2 step 2.1c, item #110) ---

class FakeFeed:
    def __init__(self):
        self.stopped = 0

    def stop(self):
        self.stopped += 1


def test_the_wrapper_no_longer_reads_the_box_github_token(box, box_dir):
    """Criterion 1 of #110: the Keychain entry of the owner's fine-grained token is read by nothing in the box."""
    assert not hasattr(box, "GITHUB_TOKEN") and list(box.TOKEN_ENV) == ["agent-box-claude"]
    for path in [*box_dir.glob("*.py"), box_dir / "entrypoint.sh", box_dir / "gitconfig", box_dir / "Dockerfile"]:
        assert "agent-box-github" not in path.read_text(encoding="utf-8"), path


def test_token_env_keeps_the_hosts_github_tokens_out_of_docker(box, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "ghs_host_session_token")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_owner_token")
    read = []
    monkeypatch.setattr(box, "keychain", lambda s: read.append(s) or "claude-secret")
    env = box.token_env()
    assert read == ["agent-box-claude"]
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "claude-secret"
    assert "GH_TOKEN" not in env and "GITHUB_TOKEN" not in env and env.get("PATH") == os.environ.get("PATH")


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def stamp(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def minter(clock, tokens, fail=None):
    """Mints the tokens in order, each valid an hour from the clock; raises fail() when it gives one."""
    it = iter(tokens)

    def mint():
        if fail and fail():
            raise box_error[0]("POST /app/installations/1/access_tokens: HTTP 502")
        return {"token": next(it), "expires_at": stamp(clock() + 3600), "repository": "o/r"}
    return mint


box_error = []


@pytest.fixture
def feed_parts(box, tmp_path):
    box_error[:] = [box.BoxError]
    clock = Clock()
    revoked = []
    folder = tmp_path / "boxes" / "b1" / "github"
    log = tmp_path / "boxes" / "b1" / "token.log"
    (tmp_path / "boxes" / "b1").mkdir(parents=True)
    return clock, revoked, folder, log


def wait_for(predicate, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_feed_writes_the_first_token_by_one_rename_into_a_closed_folder(box, feed_parts, monkeypatch):
    clock, revoked, folder, log = feed_parts
    renames = []
    real_replace = os.replace
    monkeypatch.setattr(box.os, "replace", lambda a, b: renames.append((a, b)) or real_replace(a, b))
    feed = box.TokenFeed(str(folder), minter(clock, ["ghs_first"]), revoked.append, str(log), check_s=60, now=clock)
    feed.start()
    try:
        token = folder / "token"
        assert token.read_text(encoding="ascii") == "ghs_first"
        assert stat.S_IMODE(token.stat().st_mode) == 0o600 and stat.S_IMODE(folder.stat().st_mode) == 0o700
        assert [os.path.basename(b) for _, b in renames] == ["token"] and os.listdir(folder) == ["token"]
        assert feed._thread.daemon, "the renewal lives only as long as the wrapper"
    finally:
        feed.stop()
    assert "ghs_first" not in log.read_text(encoding="utf-8")


NEW_SHAPE = "ghs_" + "eyJhbGciOiJSUzI1NiJ9.eyJpc3MiOjF9-" * 11 + "x" * 12  # 390 characters, as GitHub mints today


def test_feed_takes_the_token_shape_github_mints_today(box, feed_parts):
    clock, revoked, folder, log = feed_parts
    assert len(NEW_SHAPE) == 390
    feed = box.TokenFeed(str(folder), minter(clock, [NEW_SHAPE]), revoked.append, str(log), check_s=60, now=clock)
    feed.start()
    try:
        assert (folder / "token").read_text(encoding="ascii") == NEW_SHAPE
    finally:
        feed.stop()
    assert revoked == [NEW_SHAPE] and NEW_SHAPE not in log.read_text(encoding="utf-8")


def test_feed_that_cannot_mint_stops_the_start(box, feed_parts):
    clock, revoked, folder, log = feed_parts
    feed = box.TokenFeed(str(folder), minter(clock, [], fail=lambda: True), revoked.append, str(log), now=clock)
    with pytest.raises(box.BoxError, match="HTTP 502"):
        feed.start()
    assert not (folder / "token").exists() and feed._thread is None


WHEN = "2026-12-02T10:00:00Z"


@pytest.mark.parametrize("answer, fragment", [({"token": "ghs_a\nb", "expires_at": WHEN}, "not plain"),
                                              ({"token": "ghs_a b", "expires_at": WHEN}, "not plain"),
                                              ({"token": "ghs_a:b", "expires_at": WHEN}, "not plain"),
                                              ({"token": "", "expires_at": WHEN}, "not plain"),
                                              ({"token": "ghs_ok", "expires_at": "soon"}, "not a time"),
                                              (None, "not plain")])
def test_feed_refuses_an_answer_it_cannot_use_without_its_text(box, feed_parts, answer, fragment):
    clock, revoked, folder, log = feed_parts
    feed = box.TokenFeed(str(folder), lambda: answer, revoked.append, str(log), now=clock)
    with pytest.raises(box.BoxError, match=fragment) as exc:
        feed.start()
    assert "ghs_a" not in str(exc.value) and not (folder / "token").exists()


def test_feed_renews_only_when_less_than_the_margin_is_left(box, feed_parts):
    clock, revoked, folder, log = feed_parts
    feed = box.TokenFeed(str(folder), minter(clock, ["ghs_one", "ghs_two", "ghs_three"]), revoked.append, str(log),
                         check_s=0.01, now=clock)
    feed.start()
    try:
        clock.t += 3600 - 900 - 5  # 15 minutes and 5 seconds left: not yet
        time.sleep(0.2)
        assert (folder / "token").read_text(encoding="ascii") == "ghs_one"
        clock.t += 10  # less than 15 minutes left
        assert wait_for(lambda: (folder / "token").read_text(encoding="ascii") == "ghs_two")
        time.sleep(0.2)
        assert (folder / "token").read_text(encoding="ascii") == "ghs_two", "a fresh token is not replaced"
    finally:
        feed.stop()
    text = log.read_text(encoding="utf-8")
    assert "renewed, expires" in text and "ghs_" not in text


def test_feed_keeps_the_old_token_after_a_failed_renewal_and_retries_later(box, feed_parts, monkeypatch):
    clock, revoked, folder, log = feed_parts
    monkeypatch.setattr(box, "RETRY_S", 30)
    failing = [False]
    feed = box.TokenFeed(str(folder), minter(clock, ["ghs_one", "ghs_two"], fail=lambda: failing[0]),
                         revoked.append, str(log), check_s=0.01, now=clock)
    feed.start()
    try:
        failing[0] = True
        clock.t += 3600 - 60
        assert wait_for(lambda: "renewal failed" in log.read_text(encoding="utf-8"))
        assert (folder / "token").read_text(encoding="ascii") == "ghs_one"
        failing[0] = False
        time.sleep(0.2)
        assert (folder / "token").read_text(encoding="ascii") == "ghs_one", "no new attempt before RETRY_S"
        clock.t += 31
        assert wait_for(lambda: (folder / "token").read_text(encoding="ascii") == "ghs_two")
    finally:
        feed.stop()
    text = log.read_text(encoding="utf-8")
    assert text.count("renewal failed") == 1 and "HTTP 502" in text and "ghs_" not in text


def test_feed_stop_revokes_the_token_and_removes_the_file(box, feed_parts):
    clock, revoked, folder, log = feed_parts
    feed = box.TokenFeed(str(folder), minter(clock, ["ghs_one"]), revoked.append, str(log), check_s=0.01, now=clock)
    feed.start()
    feed.stop()
    assert revoked == ["ghs_one"] and not (folder / "token").exists()
    assert not feed._thread.is_alive()
    assert "the token at exit: revoked" in log.read_text(encoding="utf-8")


def test_feed_stop_goes_on_when_github_does_not_revoke(box, feed_parts):
    clock, revoked, folder, log = feed_parts

    def refuse(token):
        raise box.BoxError("GitHub did not revoke the token: DELETE /installation/token: HTTP 401")

    feed = box.TokenFeed(str(folder), minter(clock, ["ghs_one"]), refuse, str(log), check_s=60, now=clock)
    feed.start()
    feed.stop()
    assert not (folder / "token").exists()
    text = log.read_text(encoding="utf-8")
    assert "the token at exit: not revoked, it ends at its expiry" in text and "ghs_one" not in text


def test_feed_stop_removes_the_file_whatever_the_revoker_raises(box, feed_parts):
    clock, revoked, folder, log = feed_parts

    def broken(token):
        raise RuntimeError("an error nobody expected")

    feed = box.TokenFeed(str(folder), minter(clock, ["ghs_one"]), broken, str(log), check_s=60, now=clock)
    feed.start()
    feed.stop()  # raises nothing, so run()'s exit code stands
    assert not (folder / "token").exists()
    text = log.read_text(encoding="utf-8")
    assert "not revoked, it ends at its expiry: RuntimeError" in text
    assert "an error nobody expected" not in text, "the text of an error the kit did not write is not logged"


def test_a_mint_that_ends_after_stop_is_revoked_and_never_written(box, feed_parts, monkeypatch):
    clock, revoked, folder, log = feed_parts
    monkeypatch.setattr(box, "STOP_WAIT_S", 0.05)
    in_mint, release = threading.Event(), threading.Event()
    tokens = iter(["ghs_one", "ghs_late"])

    def mint():
        token = next(tokens)
        if token == "ghs_late":
            in_mint.set()
            release.wait(5)
        return {"token": token, "expires_at": stamp(clock() + 3600)}

    feed = box.TokenFeed(str(folder), mint, revoked.append, str(log), check_s=0.01, now=clock)
    feed.start()
    clock.t += 3600 - 60  # due: the thread starts a mint that hangs
    assert in_mint.wait(5)
    feed.stop()  # the join times out while the mint still runs
    assert revoked == ["ghs_one"] and not (folder / "token").exists()
    release.set()
    assert wait_for(lambda: revoked == ["ghs_one", "ghs_late"])
    feed._thread.join(5)
    assert not (folder / "token").exists(), "a token minted after the stop is never written"
    assert "a token minted after the stop: revoked" in log.read_text(encoding="utf-8")


def test_app_minter_and_revoker_turn_the_helpers_errors_into_box_errors(box):
    class TokenError(Exception):
        pass

    class Mod:
        def mint(self, root):
            raise TokenError("the Keychain entry `agent-app-key` cannot be read (security exit 51)")

        def api(self, method, path, auth, ok=(200,)):
            assert (method, path, ok) == ("DELETE", "/installation/token", (204,))
            raise TokenError(f"{method} {path}: HTTP 401")

    mod = Mod()
    mod.TokenError = TokenError
    with pytest.raises(box.BoxError, match="no token from the App: the Keychain entry"):
        box.app_minter(mod)()
    with pytest.raises(box.BoxError, match="did not revoke the token: DELETE /installation/token: HTTP 401"):
        box.app_revoker(mod)("ghs_x")


def test_bot_identity_comes_from_the_app_key(box):
    mod = box.app_token()
    name, address = box.bot_identity(mod)
    app = json.loads((pathlib.Path(box.REPO) / ".claude" / "guard.json").read_text(encoding="utf-8"))["app"]
    assert (name, address) == (app["login"], f"{app['user_id']}+{app['login']}@users.noreply.github.com")


def fake_prepare(box, monkeypatch, tmp_path, clone_exit):
    """prepare() up to the clone inside the box, with every outside call faked."""
    feeds = []

    class Feed(FakeFeed):
        def __init__(self, folder, mint, revoke, log, **kw):
            super().__init__()
            self.path, self.log_path, self.started = os.path.join(folder, "token"), log, False
            feeds.append(self)

        def start(self):
            self.started = True

    monkeypatch.setattr(box, "probe_gate", lambda pins: None)
    monkeypatch.setattr(box, "box_root", lambda: str(tmp_path / "root"))
    monkeypatch.setattr(box, "git", lambda *a, **k: "https://github.com/o/r.git")
    monkeypatch.setattr(box, "bot_identity", lambda mod: BOT)
    monkeypatch.setattr(box, "keychain", lambda s: "claude-secret")
    monkeypatch.setattr(box, "clean_image", lambda: "agent-box:" + "a" * 40)
    judge = tmp_path / "judge"
    judge.mkdir()
    monkeypatch.setattr(box, "take_judge", lambda root: ("b" * 40, str(judge)))
    monkeypatch.setattr(box, "judge_program", lambda image, root, sha, j: box.judge_bin_folder(root, sha))
    monkeypatch.setattr(box, "managed_settings", lambda j: {})
    monkeypatch.setattr(box, "TokenFeed", Feed)
    seen = []

    def fake_run(argv, **kw):
        seen.append((argv, kw.get("env")))
        return subprocess.CompletedProcess(argv, clone_exit)

    monkeypatch.setattr(box.subprocess, "run", fake_run)
    monkeypatch.setattr(box, "clone_facts", lambda image, clone: {"head": "c" * 40, "branch": "main",
                                                                   "boundary": "own"})
    monkeypatch.setattr(box, "set_hooks_path", lambda image, clone, name: None)
    return feeds, seen


def test_prepare_starts_the_feed_before_the_clone_and_hands_it_over(box, monkeypatch, tmp_path):
    feeds, seen = fake_prepare(box, monkeypatch, tmp_path, 0)
    monkeypatch.setenv("GH_TOKEN", "ghs_host_session_token")
    image, judge_sha, mount_list, env, identity, feed = box.prepare("b1", "b1")
    assert feed is feeds[0] and feed.started and feed.stopped == 0 and identity == BOT
    ((argv, docker_env),) = seen
    assert "git" in argv and f"BOX_GIT_EMAIL={BOT[1]}" in argv and "GH_TOKEN" not in docker_env


def test_prepare_stops_the_feed_when_the_clone_fails(box, monkeypatch, tmp_path):
    feeds, _ = fake_prepare(box, monkeypatch, tmp_path, 128)
    with pytest.raises(box.BoxError, match="the clone inside the box failed"):
        box.prepare("b1", "b1")
    assert feeds[0].started and feeds[0].stopped == 1
