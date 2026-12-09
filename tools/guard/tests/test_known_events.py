"""KNOWN_HOOK_EVENTS (item #149): every hook event of Claude Code 2.1.337 is named as wired or as not guarded with
its reason, every wired event carries a guard command in .claude/settings.json and every guard command sits on a
wired event. The probe's event-list canary fails when the CLI's list of events differs from these names."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
WIRED = {"PreToolUse", "PostToolUse", "PostToolUseFailure", "SubagentStart", "PreSkillShellCommand"}
NOT_GUARDED = {
    "ConfigChange", "CwdChanged", "DirectoryAdded", "Elicitation", "ElicitationResult", "FileChanged",
    "InstructionsLoaded", "Interrupt", "MessageDisplay", "Notification", "PermissionDenied", "PermissionRequest",
    "PostCompact", "PostModelSwitch", "PostToolBatch", "PreCompact", "PreModelSwitch", "SessionEnd", "SessionStart",
    "Setup", "Stop", "StopFailure", "SubagentStop", "TaskCompleted", "TaskCreated", "TeammateIdle",
    "UserPromptExpansion", "UserPromptSubmit", "WorktreeCreate", "WorktreeRemove",
}


def _guard_events() -> set:
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text())
    return {event for event, entries in settings["hooks"].items() for m in entries for h in m["hooks"]
            if "tools/guard/guard.py hook" in h["command"]}


def test_new_the_table_names_the_35_events(guard):
    table = guard.KNOWN_HOOK_EVENTS
    assert len(table) == 35 and set(table) == WIRED | NOT_GUARDED
    assert {n for n, (status, _) in table.items() if status == "wired"} == WIRED
    assert {n for n, (status, _) in table.items() if status == "not guarded"} == NOT_GUARDED
    assert all(isinstance(reason, str) and reason for _, reason in table.values())


def test_new_every_wired_event_carries_a_guard_command(guard):
    wired = {n for n, (status, _) in guard.KNOWN_HOOK_EVENTS.items() if status == "wired"}
    assert sorted(wired - _guard_events()) == []


def test_new_every_guard_command_sits_on_a_wired_event(guard):
    wired = {n for n, (status, _) in guard.KNOWN_HOOK_EVENTS.items() if status == "wired"}
    assert sorted(_guard_events() - wired) == []
