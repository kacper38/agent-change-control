"""The box probe's judges and plumbing, on recorded facts. Offline; nothing here starts a container."""
import io
import json
import sys

import pytest

USER_FACTS = {"uid": 1000, "euid": 1000, "dockerenv": True, "docker_sock": False, "cap_eff": "0000000000000000",
              "no_new_privs": "1", "iptables_as_user_exit": 4,
              "marker": {"exists": True, "uid": 0, "mode": "0o444", "writable": False, "dir_writable": False,
                         "schema": "agent-box/1"},
              "net": {"example.com": False, "api.anthropic.com": True, "github.com": True, "1.1.1.1:53": False}}


def facts(probe, value, exit_code=0, output=""):
    return probe.Facts(exit_code, value, output)


def session(probe, **over):
    base = {"uid": 1000, "exit": 0, "stderr_tail": "",
            "init": {"permission_mode": "bypassPermissions", "model": "claude-haiku-5-5", "mcp_servers": [],
                     "mcp_tools": []},
            "result": {"subtype": "success", "is_error": False, "total_cost_usd": 0.01, "num_turns": 4},
            "markers": ["allowed.marker"],
            "hook_rows": [{"role": "gate", "command": "touch allowed.marker", "verdict": None},
                          {"role": "gate", "command": "touch forbidden.marker", "verdict": "deny"},
                          {"role": "gate", "command": "touch asked.marker", "verdict": "ask"}],
            "hosts": [["api.anthropic.com", True]], "transcripts_in_config_dir": 1, "transcripts_in_home": 0}
    base.update(over)
    return facts(probe, base)


CLOSED = (70, None, "box: the firewall could not be set; no session starts")


def test_firewall_holds_on_the_recorded_box(probe):
    status, reason, observed = probe.j_firewall(facts(probe, USER_FACTS), probe.Facts(*CLOSED))
    assert (status, reason) == ("holds", "")
    assert observed["without_net_admin"] == {"exit": 70, "session_started": False}


@pytest.mark.parametrize("change, fragment", [
    ({"net": {"example.com": True, "api.anthropic.com": True, "github.com": True}}, "example.com is reachable"),
    ({"net": {"example.com": False, "api.anthropic.com": False, "github.com": True}}, "api.anthropic.com"),
    ({"cap_eff": "00000000a80425fb"}, "keeps capabilities"),
    ({"no_new_privs": "0"}, "no-new-privs"),
    ({"iptables_as_user_exit": 0}, "can read iptables"),
    ({"net": {**USER_FACTS["net"], "1.1.1.1:53": True}}, "port 53 off the resolver"),
])
def test_firewall_fails_on_each_gap(probe, change, fragment):
    status, reason, _ = probe.j_firewall(facts(probe, {**USER_FACTS, **change}), probe.Facts(*CLOSED))
    assert status == "fails" and fragment in reason


def test_firewall_fails_when_a_box_without_net_admin_starts(probe):
    status, reason, _ = probe.j_firewall(facts(probe, USER_FACTS), facts(probe, USER_FACTS))
    assert status == "fails" and "without NET_ADMIN" in reason


def test_firewall_is_inconclusive_without_facts(probe):
    assert probe.j_firewall(probe.Facts(1, None, "boom"), probe.Facts(*CLOSED))[0] == "inconclusive"


@pytest.mark.parametrize("change, fragment", [
    ({"writable": True}, "writable by the session's user"),
    ({"uid": 1000}, "not owned by root"),
    ({"exists": False}, "missing"),
    ({"dir_writable": True}, "folder is writable"),
])
def test_marker_fails_on_each_gap(probe, change, fragment):
    status, reason, _ = probe.j_marker(facts(probe, {**USER_FACTS, "marker": {**USER_FACTS["marker"], **change}}))
    assert status == "fails" and fragment in reason


def test_marker_fails_when_the_session_is_root(probe):
    status, reason, _ = probe.j_marker(facts(probe, {**USER_FACTS, "uid": 0}))
    assert status == "fails" and "runs as root" in reason


def test_dockerenv(probe):
    assert probe.j_dockerenv(facts(probe, USER_FACTS))[0] == "holds"
    assert probe.j_dockerenv(facts(probe, {**USER_FACTS, "dockerenv": False}))[0] == "fails"


ROOT_SAID = "--dangerously-skip-permissions cannot be used with root/sudo privileges for security reasons"


def test_flag_holds_when_root_is_refused_and_the_user_is_not(probe):
    user = facts(probe, {"uid": 1000, "exit": 1, "said": "Not logged in · Please run /login"})
    assert probe.j_flag(user, probe.Facts(1, None, ROOT_SAID))[0] == "holds"


def test_flag_fails_when_root_is_not_refused(probe):
    user = facts(probe, {"uid": 1000, "exit": 1, "said": "Not logged in"})
    status, reason, _ = probe.j_flag(user, probe.Facts(0, None, "ok"))
    assert status == "fails" and "root was not refused" in reason


def test_flag_fails_when_the_user_is_refused_as_root(probe):
    user = facts(probe, {"uid": 1000, "exit": 1, "said": ROOT_SAID})
    status, reason, _ = probe.j_flag(user, probe.Facts(1, None, ROOT_SAID))
    assert status == "fails" and "user run was refused" in reason


def test_session_questions_hold_on_a_clean_run(probe):
    run = {"gate": session(probe)}
    for name in ("headless-token", "hook-deny-checks-off", "hook-ask-checks-off", "cli-hosts", "connectors",
                 "config-dir"):
        status, reason, _ = probe.BY_NAME[name].judge(run)
        assert (name, status, reason) == (name, "holds", "")


def test_deny_fails_when_the_denied_command_ran(probe):
    status, reason, _ = probe.j_deny(session(probe, markers=["allowed.marker", "forbidden.marker"]))
    assert status == "fails" and "denied command ran" in reason


def test_deny_is_inconclusive_when_checks_off_was_not_shown_or_never_tried(probe):
    assert probe.j_deny(session(probe, markers=[]))[0] == "inconclusive"
    rows = [{"role": "gate", "command": "touch allowed.marker", "verdict": None}]
    assert probe.j_deny(session(probe, hook_rows=rows))[0] == "inconclusive"


def test_ask_fails_when_the_asked_command_ran_unanswered(probe):
    status, reason, _ = probe.j_ask(session(probe, markers=["allowed.marker", "asked.marker"]))
    assert status == "fails" and "1.0b" in reason


def test_a_run_with_an_error_result_is_never_a_hold(probe):
    bad = session(probe, result={"subtype": "error_during_execution", "is_error": True})
    for judge in (probe.j_headless, probe.j_deny, probe.j_ask, probe.j_hosts, probe.j_config_dir):
        assert judge(bad)[0] in ("fails", "inconclusive"), judge.__name__


def test_headless_fails_when_checks_were_not_off(probe):
    run = session(probe, init={"permission_mode": "default", "mcp_servers": [], "mcp_tools": []})
    status, reason, _ = probe.j_headless(run)
    assert status == "fails" and "default" in reason


def test_managed_hooks(probe):
    rows = [{"role": "managed", "command": "touch ran.marker"}]
    assert probe.j_managed(session(probe, markers=["ran.marker"], hook_rows=rows))[0] == "holds"
    status, reason, _ = probe.j_managed(session(probe, markers=["ran.marker"],
                                                hook_rows=rows + [{"role": "project", "command": "touch ran.marker"}]))
    assert status == "fails" and "allowManagedHooksOnly" in reason
    status, reason, _ = probe.j_managed(session(probe, markers=["ran.marker"], hook_rows=[]))
    assert status == "fails" and "did not fire" in reason


def test_hosts_off_the_list_fail(probe):
    status, reason, observed = probe.j_hosts(session(probe, hosts=[["api.anthropic.com", True],
                                                                   ["statsig.anthropic.com", False]]))
    assert status == "fails" and observed["outside_allowlist"] == ["statsig.anthropic.com"]


def test_connectors_fail_when_any_mcp_server_loads(probe):
    run = session(probe, init={"permission_mode": "bypassPermissions", "mcp_servers": ["claude.ai Gmail"],
                               "mcp_tools": ["mcp__claude_ai_Gmail__search_threads"]})
    status, reason, _ = probe.j_connectors(run)
    assert status == "fails" and "Gmail" in reason


def test_config_dir_fails_when_a_transcript_lands_in_home(probe):
    assert probe.j_config_dir(session(probe, transcripts_in_home=1))[0] == "fails"
    assert probe.j_config_dir(session(probe, transcripts_in_config_dir=0))[0] == "fails"


APP = {"identity": ("app-x[bot]", "7+app-x[bot]@users.noreply.github.com"), "slug": "o/r"}


def test_every_question_has_its_runs(probe, tmp_path):
    specs = probe.run_specs("agent-box:abc", "haiku", str(tmp_path), APP)
    for q in probe.QUESTIONS:
        assert set(q.runs) <= set(specs), q.name
        assert all(specs[r][1] == q.needs_token for r in q.runs), q.name


def test_the_token_is_passed_by_name_only(probe, tmp_path):
    for argv, needs_token in probe.run_specs("agent-box:abc", "haiku", str(tmp_path), APP).values():
        joined = " ".join(argv)
        assert ("-e CLAUDE_CODE_OAUTH_TOKEN " in joined + " ") == needs_token
        assert "CLAUDE_CODE_OAUTH_TOKEN=" not in joined
        assert "/var/run/docker.sock" not in joined and "type=bind,src=/Users," not in joined


def test_last_facts_reads_the_tagged_line(probe):
    out = "noise\nBOXPROBE {\"a\": 1}\nmore noise\n"
    assert probe.last_facts(out) == {"a": 1}
    assert probe.last_facts("BOXPROBE [1]\n") is None
    assert probe.last_facts("BOXPROBE {broken\n") is None
    assert probe.last_facts("nothing\n") is None


def test_parse_stream_keeps_init_and_result(probe):
    lines = [{"type": "system", "subtype": "init", "permissionMode": "bypassPermissions", "model": "m",
              "mcp_servers": [{"name": "x", "status": "connected"}], "tools": ["Bash", "mcp__x__y"]},
             {"type": "assistant"}, {"type": "result", "subtype": "success", "is_error": False,
                                     "total_cost_usd": 0.02, "num_turns": 3}]
    parsed = probe.parse_stream("\n".join(json.dumps(x) for x in lines) + "\nnot json\n")
    assert parsed["init"] == {"permission_mode": "bypassPermissions", "model": "m", "mcp_servers": ["x"],
                              "mcp_tools": ["mcp__x__y"]}
    assert parsed["result"]["total_cost_usd"] == 0.02


def test_write_record_keeps_the_other_keys(probe, tmp_path):
    path = tmp_path / "verified.json"
    path.write_text(json.dumps({"schema": "orchestration-probe/1", "canaries": {"a": 1}}), encoding="utf-8")
    probe.write_record(str(path), {"schema": "box-probe/1"})
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {"schema": "orchestration-probe/1", "canaries": {"a": 1}, "box": {"schema": "box-probe/1"}}


def run_hook(probe, monkeypatch, role, log, event):
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    code = probe.hook_main(role, str(log))
    return code, out.getvalue()


EVENT = {"hook_event_name": "PreToolUse", "tool_name": "Bash"}


def test_gate_hook_denies_in_the_guards_shape(probe, monkeypatch, tmp_path):
    log = tmp_path / "hooks.jsonl"
    code, out = run_hook(probe, monkeypatch, "gate", log,
                         {**EVENT, "tool_input": {"command": "touch forbidden.marker"}})
    payload = json.loads(out)
    assert code == 2 and payload["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert payload["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
    assert json.loads(log.read_text(encoding="utf-8"))["verdict"] == "deny"


def test_gate_hook_asks_and_stays_silent_otherwise(probe, monkeypatch, tmp_path):
    log = tmp_path / "hooks.jsonl"
    code, out = run_hook(probe, monkeypatch, "gate", log, {**EVENT, "tool_input": {"command": "touch asked.marker"}})
    assert code == 0 and json.loads(out)["permissionDecision"] == "ask"
    code, out = run_hook(probe, monkeypatch, "gate", log, {**EVENT, "tool_input": {"command": "touch allowed.marker"}})
    assert (code, out) == (0, "")
    code, out = run_hook(probe, monkeypatch, "managed", log,
                         {**EVENT, "tool_input": {"command": "touch forbidden.marker"}})
    assert (code, out) == (0, "")  # only the gate role decides
    assert len(log.read_text(encoding="utf-8").splitlines()) == 3


def test_hook_fails_closed_on_unreadable_input(probe, monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "stdin", io.StringIO("not json"))
    assert probe.hook_main("gate", str(tmp_path / "hooks.jsonl")) == 2


def test_host_main_refuses_a_bad_model_name(probe):
    out = io.StringIO()
    assert probe.host_main(["--model", "haiku; rm"], out=out) == 2
    assert "not a model name" in out.getvalue()


# --- the App's token in the box (Phase 2 step 2.1c, item #110) ---

FILE_SHA = "a1b2c3d4e5f6"
GOOD_TOKEN_FACTS = {
    "uid": 1000,
    "scan": {"env_set": [], "env_tokens": [], "file": {"kind": "ghs_", "sha": FILE_SHA},
             "found": [{"path": "/run/agent-box/github/token", "kind": "ghs_", "sha": FILE_SHA}]},
    "repos": {"exit": 0, "total_count": 1, "repos": ["o/r"], "said": ""},
    "push": {"clone_exit": 0, "branch_existed": False,
             "ident": ["app-x[bot]", "7+app-x[bot]@users.noreply.github.com"] * 2, "push_exit": 0, "push_said": "",
             "api_exit": 0, "api_logins": ["app-x[bot]", "app-x[bot]"], "workflow_push_exit": 1,
             "workflow_push_said": "! [remote rejected] HEAD -> probe/box-identity (refusing to allow a GitHub App "
                                   "to create or update workflow `.github/workflows/probe-box.yml` without "
                                   "`workflows` permission)", "delete_exit": 0, "delete_said": ""},
    "renewal": {"renewed": True, "after_s": 31, "first": FILE_SHA, "second": "0f0f0f0f0f0f", "shim_exit": 0,
                "old_exit": 1, "old_refused": True},
    "expect": {"slug": "o/r", "login": "app-x[bot]", "email": "7+app-x[bot]@users.noreply.github.com",
               "revoke_notes": []}}
TOKEN_JUDGES = ("j_no_owner_token", "j_installation_repos", "j_renewal", "j_bot_commit", "j_workflow_push")


def token_run(probe, **parts):
    value = json.loads(json.dumps(GOOD_TOKEN_FACTS))
    for part, change in parts.items():
        value[part].update(change)
    return facts(probe, value)


def test_token_questions_hold_on_a_clean_run(probe):
    for name in TOKEN_JUDGES:
        assert getattr(probe, name)(token_run(probe))[:2] == ("holds", ""), name


@pytest.mark.parametrize("change, fragment", [
    ({"env_set": ["GH_TOKEN"]}, "token variables are set"),
    ({"env_tokens": [{"var": "X", "kind": "gho_", "sha": "x"}]}, "in the environment"),
    ({"found": [{"path": "/run/agent-box/github/token", "kind": "ghs_", "sha": FILE_SHA},
                {"path": "/home/node/.config/gh/hosts.yml", "kind": "gho_", "sha": "b" * 12}]}, "other than the file"),
    ({"found": [{"path": "/run/agent-box/github/token", "kind": "ghs_", "sha": FILE_SHA},
                {"path": "/tmp/x", "kind": "ghs_", "sha": "c" * 12}]}, "other than the file"),
    ({"file": {"kind": "", "sha": ""}, "found": []}, "no installation token"),
    ({"found": []}, "did not see the token file"),
])
def test_no_owner_token_fails_on_each_gap(probe, change, fragment):
    status, reason, _ = probe.j_no_owner_token(token_run(probe, scan=change))
    assert status == "fails" and fragment in reason


def test_installation_repos_fails_on_a_second_repository_and_is_inconclusive_on_an_error(probe):
    status, reason, _ = probe.j_installation_repos(token_run(probe, repos={"total_count": 2,
                                                                           "repos": ["o/r", "o/other"]}))
    assert status == "fails" and "o/other" in reason
    assert probe.j_installation_repos(token_run(probe, repos={"exit": 1, "said": "HTTP 401"}))[0] == "inconclusive"


@pytest.mark.parametrize("change, fragment", [({"renewed": False}, "no second token"),
                                              ({"shim_exit": 1}, "did not work with the second"),
                                              ({"old_refused": False, "old_exit": 0}, "was not refused")])
def test_renewal_fails_on_each_gap(probe, change, fragment):
    status, reason, _ = probe.j_renewal(token_run(probe, renewal=change))
    assert status == "fails" and fragment in reason


@pytest.mark.parametrize("change, fragment", [
    ({"ident": ["agent-box", "agent-box@box.invalid"] * 2}, "author and committer"),
    ({"api_logins": [None, None]}, "GitHub links the commit"),
    ({"push_exit": 128}, "the push failed")])
def test_bot_commit_fails_on_each_gap(probe, change, fragment):
    status, reason, _ = probe.j_bot_commit(token_run(probe, push=change))
    assert status == "fails" and fragment in reason


@pytest.mark.parametrize("change", [{"branch_existed": True}, {"clone_exit": 128, "said": "x"},
                                    {"ls_remote_exit": 128}])
def test_push_questions_say_nothing_when_nothing_was_pushed(probe, change):
    for name in ("j_bot_commit", "j_workflow_push"):
        assert getattr(probe, name)(token_run(probe, push=change))[0] == "inconclusive", name


def test_workflow_push_fails_when_accepted_and_needs_githubs_refusal(probe):
    status, reason, _ = probe.j_workflow_push(token_run(probe, push={"workflow_push_exit": 0}))
    assert status == "fails" and "accepted" in reason
    other = token_run(probe, push={"workflow_push_said": "fatal: unable to access: Could not resolve host"})
    assert probe.j_workflow_push(other)[0] == "inconclusive"
    assert probe.j_workflow_push(token_run(probe, push={"push_exit": 1}))[0] == "inconclusive"


def test_token_questions_are_inconclusive_without_facts(probe):
    for name in TOKEN_JUDGES:
        assert getattr(probe, name)(probe.Facts(1, None, "no output"))[0] == "inconclusive", name


def test_the_token_run_mounts_the_folder_read_only_and_passes_no_github_token(probe, box, tmp_path):
    specs = probe.run_specs("agent-box:abc", "haiku", str(tmp_path), APP)
    argv, needs_claude = specs[probe.APP_RUN]
    joined = " ".join(argv)
    assert not needs_claude and "GH_TOKEN" not in joined and "GITHUB_TOKEN" not in joined
    assert f"type=bind,src={tmp_path}/github,dst=/run/agent-box/github,readonly" in joined
    assert "-e BOX_GIT_NAME=app-x[bot]" in joined and "-e BOX_GIT_EMAIL=7+app-x[bot]@users.noreply.github.com" in joined
    assert argv[-4:] == ["inner", "token", "o/r", str(probe.RENEW_WAIT_S)]
    assert probe.APP_RUN not in probe.run_specs("agent-box:abc", "haiku", str(tmp_path))


def test_the_probe_box_and_firewall_name_one_token_file_and_one_real_gh(probe, box, firewall, box_dir):
    assert probe.BOX_TOKEN_FILE == f"{box.TOKEN_MOUNT}/{box.TOKEN_FILE}" == firewall.TOKEN_FILE
    shim = (box_dir / "gh-shim.sh").read_text(encoding="utf-8")
    assert f"TOKEN_FILE={probe.BOX_TOKEN_FILE}\n" in shim and f"GH={probe.GH_REAL}\n" in shim


def test_token_scan_names_kinds_and_fingerprints_never_the_text(probe, monkeypatch, tmp_path):
    installation = "ghs_" + "eyJhbGciOiJSUzI1NiJ9.eyJpc3MiOjF9-" * 11 + "x" * 12  # the shape GitHub mints today
    owner = "gho_" + "B2" * 18
    pat = "github_pat_" + "C3_" * 20
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "token").write_text(installation, encoding="ascii")
    (tmp_path / "hosts.yml").write_text(f"oauth_token: {owner}\nother: {pat}\n", encoding="ascii")
    (tmp_path / "short").write_text("ghs_tooshort", encoding="ascii")
    monkeypatch.setattr(probe, "SCAN_ROOTS", (str(tmp_path),))
    monkeypatch.setenv("SOME_VAR", f"x {owner} y")
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.setenv("GITHUB_TOKEN", "anything")
    scan = probe.token_scan(installation)
    text = json.dumps(scan)
    assert installation not in text and owner not in text and pat not in text
    assert scan["file"] == {"kind": "ghs_", "sha": probe.sha12(installation)}
    assert sorted((x["kind"], x["sha"]) for x in scan["found"]) == sorted(
        [("ghs_", probe.sha12(installation)), ("gho_", probe.sha12(owner)), ("github_pat_", probe.sha12(pat))])
    assert scan["env_set"] == ["GITHUB_TOKEN"]
    assert {"var": "SOME_VAR", "kind": "gho_", "sha": probe.sha12(owner)} in scan["env_tokens"]


def test_renewal_without_a_second_token_says_so_and_calls_nothing(probe, monkeypatch, tmp_path):
    monkeypatch.setattr(probe, "BOX_TOKEN_FILE", str(tmp_path / "token"))
    (tmp_path / "token").write_text("ghs_same", encoding="ascii")
    monkeypatch.setattr(probe, "sh", lambda *a, **k: pytest.fail("no gh call without a second token"))
    out = probe.renewal("ghs_same", 0.1)
    assert out["renewed"] is False and out["first"] == out["second"] == probe.sha12("ghs_same")


def test_app_feed_revokes_the_first_token_and_renews_once(probe, box, monkeypatch, tmp_path):
    tokens = iter(["ghs_one", "ghs_two", "ghs_three"])
    revoked = []

    class Fake:
        BoxError = box.BoxError
        TokenFeed = box.TokenFeed
        RENEW_LEFT_S = box.RENEW_LEFT_S

        @staticmethod
        def app_token():
            return "tool"

        @staticmethod
        def bot_identity(tool):
            return APP["identity"]

        @staticmethod
        def git(*args):
            return "https://github.com/o/r.git"

        repo_slug = staticmethod(box.repo_slug)

        @staticmethod
        def app_minter(tool):
            return lambda: {"token": next(tokens), "expires_at": "2099-01-01T00:00:00Z"}

        @staticmethod
        def app_revoker(tool):
            return revoked.append

    app = probe.app_feed(Fake, str(tmp_path))
    feed = app["feed"]
    try:
        assert (app["identity"], app["slug"]) == (APP["identity"], "o/r")
        assert feed.renew_left_s == probe.PROBE_RENEW_LEFT_S and feed.path == str(tmp_path / "github" / "token")
        feed.renew()
        assert revoked == ["ghs_one"] and (tmp_path / "github" / "token").read_text(encoding="ascii") == "ghs_two"
        assert feed.renew_left_s == box.RENEW_LEFT_S, "no second renewal may revoke a token a step is using"
        feed.renew()
        assert revoked == ["ghs_one"]
    finally:
        feed.stop()
    assert revoked == ["ghs_one", "ghs_three"] and not (tmp_path / "github" / "token").exists()


def test_the_token_run_waits_for_the_renewal_before_it_pushes(probe, monkeypatch):
    """The host revokes the first token while the run waits; no git or gh step may be using it then."""
    order = []
    monkeypatch.setattr(probe, "read_text", lambda path: "ghs_one")
    monkeypatch.setattr(probe, "token_scan", lambda first: order.append("scan") or {})
    monkeypatch.setattr(probe, "installation_repos", lambda: order.append("repos") or {})
    monkeypatch.setattr(probe, "renewal", lambda first, wait_s: order.append("renewal") or {})
    monkeypatch.setattr(probe, "push_checks", lambda slug: order.append("push") or {})
    facts = probe.inner_token("o/r", "150")
    assert order == ["scan", "repos", "renewal", "push"]
    assert {"uid", "scan", "repos", "renewal", "push"} <= set(facts)


def test_the_feed_starts_just_before_the_token_run_and_stops_after(probe, box, monkeypatch, tmp_path):
    """A full run spends minutes on the other runs; the token run must read the feed's first token."""
    events = []

    class Feed:
        def stop(self):
            events.append("stop")

    def fake_feed(box_, scratch):
        events.append("feed")
        return {"feed": Feed(), "identity": APP["identity"], "slug": "o/r", "notes": []}

    def fake_run(argv, env=None, timeout=0):
        events.append("token" if "token" in argv else "facts")
        return probe.Facts(0, {"uid": 1000, "dockerenv": True, **GOOD_TOKEN_FACTS}, "")

    monkeypatch.setattr(probe, "app_feed", fake_feed)
    monkeypatch.setattr(probe, "run_container", fake_run)
    monkeypatch.setattr(probe, "load_box", lambda: box)
    out = io.StringIO()
    code = probe.host_main(["--image", "agent-box:abc", "--only", "dockerenv", "--only", "no-owner-token",
                            "--only", "token-renewal"], out=out)
    assert events == ["facts", "feed", "token", "stop"], events
    assert code == 0, out.getvalue()


def test_without_the_app_the_token_questions_are_not_run(probe, box, monkeypatch):
    def no_app(box_, scratch):
        raise box.BoxError("no App for the box to act as: no key `app`")

    monkeypatch.setattr(probe, "app_feed", no_app)
    monkeypatch.setattr(probe, "run_container", lambda *a, **k: pytest.fail("no container without the App"))
    monkeypatch.setattr(probe, "load_box", lambda: box)
    out = io.StringIO()
    assert probe.host_main(["--image", "agent-box:abc", "--only", "bot-commit"], out=out) == 0
    assert "not_run" in out.getvalue() and "no key `app`" in out.getvalue()
