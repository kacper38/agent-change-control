"""The forms of review 14 (MINOR, round 11): a named file descriptor as the value of a gh api flag in front of the
path. Each command goes through `hook pre` of 0.12.3 and of the head, never run. usage: <0.12.3> <head> <scratch>"""
import json, os, subprocess, sys
OLD, NEW, S = sys.argv[1:4]
SHA = "0123456789abcdef0123456789abcdef01234567"
CMDS = [
    "gh api -f {x}>/dev/null event=APPROVE repos/o/r/pulls/5/reviews",
    f"gh api -f {{x}}>/dev/null body=/approve\\ {SHA} repos/o/r/pulls/5/comments -f commit_id=abc",
    "gh api -X {x}>/dev/null DELETE repos/o/r/issues/5/labels/x",
    "gh api -H {x}>/dev/null X-A:1 -X DELETE repos/o/r/issues/5/labels/x",
]
def ask(guard, cmd, cwd):
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd, "session_id": "probe"}
    r = subprocess.run([sys.executable, guard, "hook", "pre"], input=json.dumps(ev), capture_output=True, text=True,
                       cwd=cwd, env=dict(os.environ, KZ_TELEMETRY_DIR=os.path.join(S, "probe-log")), timeout=30)
    if not r.stdout.strip():
        return "silent"
    out = json.loads(r.stdout).get("hookSpecificOutput", {})
    return f"{out.get('permissionDecision')}: {out.get('permissionDecisionReason', '')[:90]}"
cwd = os.path.join(S, "probe-repo")
for c in CMDS:
    print(c[:100]); print("   0.12.3:", ask(OLD, c, cwd)); print("   head  :", ask(NEW, c, cwd))
