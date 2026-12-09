"""guard 0.14.0 (tracker item #149; plan rev 4 row 3.2d): the hook event PreSkillShellCommand (a skill's or a
command's inline shell command, Claude Code 2.1.332 and later) is answered as a Bash call is, except that where the
rules ask the answer is a deny with its own text; a deny stays a deny and silence stays silence. The answer and the
decision line name the event; the guard never sends `updatedInput` on it; `Bash` and `PowerShell` both count as shell.
rules_off, the box table and the cloud profile apply first, unchanged.

The rows were written before the code: every test name holds `new` (an answer 0.14.0 gives and 0.13.0 does not, so
each fails on 0.13.0 by design). The event's shape is fixtures/_shapes/claude/PreSkillShellCommand-Bash.json.
"""
import copy
import json
import os
import pathlib
import subprocess

import pytest

SHAPE = pathlib.Path(__file__).resolve().parent / "fixtures" / "_shapes" / "claude" / "PreSkillShellCommand-Bash.json"
SKILL_TEXT = "a skill cannot wait for an answer; run it as a Bash call, where the guard asks"
EVENT = "PreSkillShellCommand"
NO_MARKER = {"dockerenv": True, "marker_exists": False, "marker": None, "marker_uid": None, "marker_writable": False,
             "marker_dir_writable": False, "guard_writable": False, "euid": 1000}
VALID = dict(NO_MARKER, marker_exists=True, marker={"schema": "agent-box/1", "boundary": "own"}, marker_uid=0)
ASK = "rm -rf build"  # delete-guard asks
DENY = "git push --force origin main"  # git-guard denies
SILENT = "echo hi"


@pytest.fixture
def work(tmp_path):
    root = tmp_path / "work"
    subprocess.run(["git", "init", "-q", "-b", "feat/x", str(root)], check=True)
    (root / ".claude").mkdir()
    (root / ".claude" / "guard.json").write_text(json.dumps({"boundary": "own"}))
    return root


def _event(work, command, tool="Bash", event=EVENT) -> dict:
    raw = json.loads(SHAPE.read_text())
    raw.pop("_fixture")
    raw.update(cwd=str(work), tool_name=tool, tool_input={"command": command}, hook_event_name=event)
    return raw


def _run(guard, monkeypatch, capsys, raw, facts=NO_MARKER) -> tuple:
    """One event through `hook pre --wrapper claude`: (exit code, the printed answer or None, new log rows)."""
    log = pathlib.Path(os.environ["KZ_TELEMETRY_DIR"]) / "decisions.jsonl"
    before = len(log.read_text().splitlines()) if log.exists() else 0
    monkeypatch.setattr(guard, "box_facts", lambda: copy.deepcopy(facts))
    monkeypatch.setattr(guard, "guard_root", lambda: raw["cwd"])
    monkeypatch.setattr(guard, "current_branch", lambda cwd: "feat/x")
    monkeypatch.setattr(guard, "_read_event", lambda: copy.deepcopy(raw))
    capsys.readouterr()
    code = guard.run_hook("pre", "claude")
    out = capsys.readouterr().out.strip()
    rows = [json.loads(ln) for ln in log.read_text().splitlines()][before:] if log.exists() else []
    return code, json.loads(out) if out else None, rows


def _reason(answer) -> str:
    return answer["hookSpecificOutput"]["permissionDecisionReason"]


def test_new_the_event_is_normalised_for_the_rules(guard):
    assert guard.EVENT_NAMES["preskillshellcommand"] == EVENT
    ev = guard.Event(json.loads(SHAPE.read_text()))
    assert (ev.event, ev.wire, ev.harness, ev.kind) == ("PreToolUse", EVENT, "claude", "shell")
    assert ev.command == "git log --oneline -5"
    plain = guard.Event(dict(json.loads(SHAPE.read_text()), hook_event_name="PreToolUse"))
    assert (plain.event, plain.wire) == ("PreToolUse", "PreToolUse")


def test_new_a_deny_stays_a_deny(guard, monkeypatch, capsys, work):
    _, bash, _ = _run(guard, monkeypatch, capsys, _event(work, DENY, event="PreToolUse"))
    code, answer, rows = _run(guard, monkeypatch, capsys, _event(work, DENY))
    assert code == 2 and answer["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert _reason(answer) == _reason(bash) and SKILL_TEXT not in _reason(answer)
    assert rows[-1]["verdict"] == "deny" and rows[-1]["rules"].get("git-guard") == "deny"


def test_new_an_ask_class_is_denied_with_the_skill_text_and_the_rule_reason(guard, monkeypatch, capsys, work):
    _, bash, _ = _run(guard, monkeypatch, capsys, _event(work, ASK, event="PreToolUse"))
    assert bash["hookSpecificOutput"]["permissionDecision"] == "ask"
    code, answer, rows = _run(guard, monkeypatch, capsys, _event(work, ASK))
    assert code == 2 and answer["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert _reason(answer).startswith(SKILL_TEXT) and _reason(answer).endswith(_reason(bash))
    assert rows[-1]["verdict"] == "deny" and rows[-1]["rules"] == {"delete-guard": "deny"}


def test_new_silence_stays_silence_where_the_rules_read_the_event(guard, monkeypatch, capsys, work):
    code, answer, rows = _run(guard, monkeypatch, capsys, _event(work, SILENT))
    assert (code, answer, rows) == (0, None, [])
    assert _run(guard, monkeypatch, capsys, _event(work, ASK))[0] == 2  # the same event with rm: the rules read it


@pytest.mark.parametrize("command", [ASK, DENY])
def test_new_the_answer_and_the_log_line_name_the_event(guard, monkeypatch, capsys, work, command):
    _, answer, rows = _run(guard, monkeypatch, capsys, _event(work, command))
    assert answer["hookSpecificOutput"]["hookEventName"] == EVENT
    assert [r["event"] for r in rows] == [EVENT] and rows[0]["tool"] == "Bash"
    assert rows[0]["call"] == "toolu_01SkLsHe11CmdXa9QpRtVwYz"


@pytest.mark.parametrize("command", [ASK, DENY])
def test_new_no_updated_input_on_the_event(guard, monkeypatch, capsys, work, command):
    _, answer, _ = _run(guard, monkeypatch, capsys, _event(work, command))
    assert answer["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "updatedInput" not in json.dumps(answer)


def test_new_powershell_counts_as_shell(guard, monkeypatch, capsys, work):
    code, answer, rows = _run(guard, monkeypatch, capsys, _event(work, "Remove-Item -Recurse build", "PowerShell"))
    assert code == 2 and _reason(answer).startswith(SKILL_TEXT)
    assert rows[-1]["tool"] == "PowerShell" and rows[-1]["rules"].get("delete-guard") == "deny"
    _, answer, _ = _run(guard, monkeypatch, capsys, _event(work, DENY, "PowerShell"))
    assert answer["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_new_rules_off_applies_first(guard, monkeypatch, capsys, work):
    monkeypatch.setenv("KZ_RULES_OFF", "delete-guard")
    code, answer, rows = _run(guard, monkeypatch, capsys, _event(work, ASK))
    assert (code, answer) == (0, None)
    assert [(r["verdict"], r["event"], r["rules"]) for r in rows] == [("skipped", EVENT, {"delete-guard": "skipped"})]


def test_new_the_cloud_profile_applies_first(guard, monkeypatch, capsys, work):
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "1")
    code, answer, _ = _run(guard, monkeypatch, capsys, _event(work, ASK))
    assert code == 2 and _reason(answer).startswith("cloud session (CLAUDE_CODE_REMOTE)")
    assert SKILL_TEXT not in _reason(answer)
    assert answer["hookSpecificOutput"]["hookEventName"] == EVENT


def test_new_the_box_table_applies_first(guard, monkeypatch, capsys, work):
    # host-install's ask is a deny in the box's table, with the box's text, not the skill's
    code, answer, rows = _run(guard, monkeypatch, capsys, _event(work, "pip install requests"), facts=VALID)
    assert code == 2 and _reason(answer).startswith("box session: ")
    assert SKILL_TEXT not in _reason(answer)
    assert rows[-1]["event"] == EVENT and rows[-1]["profile"] == "box"
    # a local delete the box table logs runs there, with a logged line naming the event
    code, answer, rows = _run(guard, monkeypatch, capsys, _event(work, ASK), facts=VALID)
    assert (code, answer) == (0, None)
    assert [(r["verdict"], r["event"], r["rules"]) for r in rows] == [("logged", EVENT, {"delete-guard": "logged"})]
