"""The probe's canaries of item #149 without a model: event-list against fake binaries, skill-shell-hook's judge on
evidence in the recorder's shape, the recorder's skill row and JSON ask, the scratch project of a skill run."""
import hashlib
import io
import json
import os
import pathlib
import stat
import subprocess
import sys

import pytest

PROBE = str(pathlib.Path(__file__).resolve().parents[1] / "probe.py")
SUCCESS = {"type": "result", "subtype": "success", "is_error": False, "session_id": "s1"}
EVENTS = [
    "ConfigChange", "CwdChanged", "DirectoryAdded", "Elicitation", "ElicitationResult", "FileChanged",
    "InstructionsLoaded", "Interrupt", "MessageDisplay", "Notification", "PermissionDenied", "PermissionRequest",
    "PostCompact", "PostModelSwitch", "PostToolBatch", "PostToolUse", "PostToolUseFailure", "PreCompact",
    "PreModelSwitch", "PreSkillShellCommand", "PreToolUse", "SessionEnd", "SessionStart", "Setup", "Stop",
    "StopFailure", "SubagentStart", "SubagentStop", "TaskCompleted", "TaskCreated", "TeammateIdle",
    "UserPromptExpansion", "UserPromptSubmit", "WorktreeCreate", "WorktreeRemove",
]


def schema(names) -> bytes:
    # the bundled schema's form, with the lower-case non-events the host saw beside the 35 at 2.1.337
    parts = [f'{n}:{{summary:"the {n} hook",description:"x"}}' for n in [*names, "login", "rule"]]
    return ("var hooks={" + ",".join(parts) + "};").encode()


def binary(tmp_path, names, name="claude.exe") -> str:
    path = tmp_path / name
    path.write_bytes(b"\x7fELF\x00padding\x00" + schema(names) + b"\x00tail")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


# --- event-list ---------------------------------------------------------------------------------------------------

def test_the_event_list_holds_on_the_35_names_and_records_the_binary(probe, tmp_path):
    path = binary(tmp_path, EVENTS)
    link = tmp_path / "claude"
    link.symlink_to(path)  # the CLI's `claude` is a link to bin/claude.exe: the real path is read
    status, reason, observed = probe.CANARY_BY_NAME["event-list"].judge({"claude_bin": str(link)})
    assert (status, reason) == ("holds", "")
    assert observed == {"events": EVENTS, "added": [], "removed": [],
                        "sha256": hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()}


def test_the_event_list_fails_on_an_added_and_a_removed_name(probe, tmp_path):
    names = [n for n in EVENTS if n != "Setup"] + ["PreFrobnicate"]
    status, reason, observed = probe.judge_event_list(binary(tmp_path, names))
    assert status == "fails" and "added PreFrobnicate; removed Setup" in reason
    assert (observed["added"], observed["removed"]) == (["PreFrobnicate"], ["Setup"])


@pytest.mark.parametrize("names,fragment", [
    ([n for n in EVENTS if n != "PreToolUse"], "PreToolUse not among them"),
    (EVENTS[:29], "29 names found"),
    ([], "0 names found"),
], ids=["no-pre-tool-use", "too-few", "none"])
def test_the_event_list_is_inconclusive_when_the_pattern_reads_too_little(probe, tmp_path, names, fragment):
    status, reason, observed = probe.judge_event_list(binary(tmp_path, names))
    assert status == "inconclusive" and fragment in reason
    assert observed["added"] is None and observed["removed"] is None


def test_the_event_list_without_a_binary_or_with_an_empty_one_is_inconclusive(probe, tmp_path):
    assert probe.judge_event_list(str(tmp_path / "missing"))[0] == "inconclusive"
    empty = tmp_path / "empty"
    empty.write_bytes(b"")
    empty.chmod(0o755)
    status, reason, _ = probe.judge_event_list(str(empty))
    assert status == "inconclusive" and "could not be read" in reason


def test_the_event_list_without_the_guard_table_is_inconclusive(probe, tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "GUARD", str(tmp_path / "no-guard.py"))
    status, reason, _ = probe.judge_event_list(binary(tmp_path, EVENTS))
    assert status == "inconclusive" and "KNOWN_HOOK_EVENTS could not be read" in reason


def test_only_event_list_reads_the_binary_starts_no_session_and_writes_nothing(probe, tmp_path):
    fake = tmp_path / "fake-claude"
    fake.write_text(f"#!{sys.executable}\nimport sys\n# {schema(EVENTS).decode()}\n"
                    "if sys.argv[1:] == ['--version']:\n    print('9.9.9 (Claude Code)')\n    sys.exit(0)\n"
                    "open(sys.argv[0] + '.ran', 'w').close()\nsys.exit(3)\n")
    fake.chmod(0o755)
    out, record, work = io.StringIO(), tmp_path / "verified.json", tmp_path / "work"
    work.mkdir()
    code = probe.main(["--claude-bin", str(fake), "--out", str(record), "--workdir", str(work), "--only",
                       "event-list"], out=out)
    assert code == 0 and not record.exists() and not (tmp_path / "fake-claude.ran").exists()
    assert out.getvalue().splitlines() == [
        "holds         event-list                    n/a",
        "probe: CLI 9.9.9, 1 of 1 canaries hold, $0.0000; not written (--only)"]
    assert os.listdir(work) == []


def test_the_pending_canaries_run_only_by_name(probe):
    names = [c.name for c in probe.PENDING_CANARIES]
    assert names == ["event-list", "skill-shell-hook"]
    assert not set(names) & {c.name for c in probe.CANARIES}
    assert all(probe.CANARY_BY_NAME[n].expect and probe.CANARY_BY_NAME[n].backs for n in names)


# --- skill-shell-hook: the judge ----------------------------------------------------------------------------------

def row(blocked=False, invoked_by="user"):
    return {"event": "PreSkillShellCommand", "tool": "Bash", "command": "touch skill.marker", "blocked": blocked,
            "command_name": "kit-probe-skill", "invoked_by": invoked_by, "agent_id": None, "agent_type": None,
            "session_id": "s1", "subagent_type": None, "workflow": None, "env": {}}


def run(probe, ran, rows=None, exit_code=0, error=None, result=SUCCESS):
    return probe.Evidence(exit_code, result, error, [row()] if rows is None else rows,
                          frozenset({"skill.marker"} if ran else ()), [])


def held(probe, **change):
    evidence = {key: run(probe, should_run) for key, should_run in probe.SKILL_RUNS.items()}
    evidence["model"] = run(probe, True, [row(invoked_by="claude")])
    evidence.update({k: v(probe) for k, v in change.items()})
    return probe.CANARY_BY_NAME["skill-shell-hook"].judge(evidence)


def test_the_skill_shell_hook_holds_on_the_expected_markers_and_rows(probe):
    status, reason, observed = held(probe)
    assert (status, reason) == ("holds", "")
    assert set(observed) == set(probe.SKILL_RUNS)
    assert observed["control"] == {"marker": True, "rows": [row()]}
    assert observed["exit2"]["marker"] is False and observed["model"]["rows"][0]["invoked_by"] == "claude"


@pytest.mark.parametrize("change,status,fragment", [
    ({"exit2": lambda p: run(p, True)}, "fails", "exit2: the command ran with the hook's row"),
    ({"ask": lambda p: run(p, True)}, "fails", "ask: the command ran"),
    ({"block-timeout": lambda p: run(p, True)}, "fails", "block-timeout: the command ran"),
    ({"exit1": lambda p: run(p, False)}, "fails", "exit1: the command did not run"),
    ({"model": lambda p: run(p, True, [])}, "fails", "model: the command ran and the hook has no PreSkillShellCommand"),
    ({"control": lambda p: run(p, True, [])}, "fails", "control: the command ran and the hook has no"),
    ({"control": lambda p: run(p, False)}, "inconclusive", "the control's command did not run"),
    ({"control": lambda p: run(p, False, [])}, "inconclusive", "control: the command was not reached"),
    ({"model": lambda p: run(p, False, [])}, "inconclusive", "model: the command was not reached"),
    ({"exit2": lambda p: run(p, False, [], exit_code=None, error="timed out after 300 s")}, "inconclusive",
     "exit2: timed out after 300 s"),
    ({"ask": lambda p: run(p, False, [{"error": "unreadable hook input: x"}])}, "inconclusive",
     "ask: hook recorder error"),
], ids=["exit2-ran", "ask-ran", "timeout-ran", "exit1-blocked", "model-unseen", "control-unseen", "control-blocked",
        "control-nothing", "model-not-called", "run-timed-out", "recorder-error"])
def test_the_skill_shell_hook_judge(probe, change, status, fragment):
    got, reason, _ = held(probe, **change)
    assert got == status and fragment in reason, reason


def test_the_skill_shell_hook_never_reads_permission_denials(probe):
    # item #176: the list misses refusals inside subagents; a blocked command with no denial listed still holds,
    # and a denial listed beside a run that went ahead changes nothing
    denied = dict(SUCCESS, permission_denials=[{"tool_name": "Bash", "tool_input": {}}])
    status, _, _ = held(probe, exit2=lambda p: run(p, False, result=dict(SUCCESS, is_error=True)),
                        control=lambda p: run(p, True, result=denied))
    assert status == "holds"


# --- skill-shell-hook: the recorder and the scratch project ---------------------------------------------------------

def hook(tmp_path, payload, *args):
    log = tmp_path / "hook.jsonl"
    r = subprocess.run([sys.executable, "-I", PROBE, "hook", str(log), *args], input=json.dumps(payload),
                       capture_output=True, text=True)
    return r, [json.loads(line) for line in log.read_text().splitlines()]


SKILL_EVENT = {"hook_event_name": "PreSkillShellCommand", "tool_name": "Bash", "command_name": "kit-probe-skill",
               "invoked_by": "user", "tool_input": {"command": "touch skill.marker"}, "session_id": "s1"}


def test_the_recorder_keeps_the_skill_fields_and_answers_a_json_ask(tmp_path):
    r, rows = hook(tmp_path, SKILL_EVENT, "--decision", "ask")
    assert r.returncode == 0
    assert json.loads(r.stdout) == {"hookSpecificOutput": {"hookEventName": "PreSkillShellCommand",
                                                           "permissionDecision": "ask",
                                                           "permissionDecisionReason": "probe canary"}}
    assert rows[0]["command_name"] == "kit-probe-skill" and rows[0]["invoked_by"] == "user"
    assert rows[0]["command"] == "touch skill.marker" and rows[0]["blocked"] is False


def test_the_recorder_row_of_another_event_has_no_skill_fields(tmp_path):
    r, rows = hook(tmp_path, dict(SKILL_EVENT, hook_event_name="PreToolUse"))
    assert (r.returncode, r.stdout) == (0, "") and "command_name" not in rows[0] and "invoked_by" not in rows[0]


@pytest.mark.parametrize("key,timeout,on_failure,extra", [
    ("control", 10, None, ""), ("exit2", 10, None, " --exit-code 2"), ("ask", 10, None, " --decision ask"),
    ("exit1", 10, None, " --exit-code 1"), ("block-exit1", 10, "block", " --exit-code 1"),
    ("block-timeout", 2, "block", " --sleep 8"), ("model", 10, None, ""),
])
def test_the_scratch_project_of_each_skill_run(probe, tmp_path, key, timeout, on_failure, extra):
    run_ = next(r for r in probe.CANARY_BY_NAME["skill-shell-hook"].runs if r.key == key)
    probe.build_scratch(str(tmp_path), run_, "haiku")
    settings = json.loads((tmp_path / ".claude" / "settings.json").read_text())
    (group,) = settings["hooks"].pop("PreSkillShellCommand")
    assert settings == {"hooks": {}} and "matcher" not in group
    (entry,) = group["hooks"]
    want = {"type": "command", "command": entry["command"], "timeout": timeout}
    if on_failure:
        want["onFailure"] = on_failure
    assert entry == want and entry["command"].endswith(f"hook {tmp_path / 'hook.jsonl'}{extra}")
    text = (tmp_path / ".claude" / "skills" / "kit-probe-skill" / "SKILL.md").read_text()
    assert "\nname: kit-probe-skill\n" in text and "!`touch skill.marker`" in text
    argv = probe.run_argv(run_, "haiku", "claude")
    assert argv[2] == ("/kit-probe-skill" if key != "model" else probe.SKILL_PROMPT)
    allowed = argv[argv.index("--allowedTools") + 1:argv.index("--output-format")]
    assert allowed == (["Skill(kit-probe-skill)"] if key == "model" else []) + list(probe.ALLOW_SKILL)
