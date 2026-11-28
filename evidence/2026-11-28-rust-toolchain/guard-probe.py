"""Ask the guard in this checkout what it answers to a list of shell commands (telemetry goes to a scratch folder).
usage: probe-guard.py <checkout> <cwd> <telemetry folder> <file with one command per line>"""
import json
import os
import pathlib
import subprocess
import sys

checkout, cwd, tele, listing = sys.argv[1:5]
env = dict(os.environ, KZ_TELEMETRY_DIR=tele)
for command in pathlib.Path(listing).read_text(encoding="utf-8").splitlines():
    if not command.strip():
        continue
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd,
             "session_id": "probe"}
    done = subprocess.run([sys.executable, str(pathlib.Path(checkout) / "tools/guard/guard.py"), "hook", "pre"],
                          input=json.dumps(event), capture_output=True, text=True, env=env)
    verdict, reason = "silent", ""
    if done.stdout.strip():
        out = json.loads(done.stdout).get("hookSpecificOutput", {})
        verdict, reason = out.get("permissionDecision", "?"), out.get("permissionDecisionReason", "")
    print(f"{verdict:6} exit {done.returncode} | {command[:90]} | {reason[:110]}")
