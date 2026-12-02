"""Probe candidate gaps of guard 0.13.0 against 0.12.3: each command through `hook pre`, never run.

usage: python3 probe-gaps.py <old guard.py> <new guard.py> <scratch dir>
"""
import json
import os
import subprocess
import sys

OLD, NEW, S = sys.argv[1:4]
SHA = "0123456789abcdef0123456789abcdef01234567"

CMDS = [
    "X='/approve 0123456789abcdef0123456789abcdef01234567'; echo '$X'; gh pr comment 5 --body \"$X\"",
    "X='/approve 0123456789abcdef0123456789abcdef01234567'; echo '$X' ; gh pr comment 5 --body \"$X\"",
    "X='/approve 0123456789abcdef0123456789abcdef01234567'; echo '$X' ; gh pr comment 5 --body=\"$X\"",
    "X='/approve 0123456789abcdef0123456789abcdef01234567'; echo '$X' ; gh pr comment 5 -b\"$X\"",
    "X='/approve 0123456789abcdef0123456789abcdef01234567'; echo '$X' ; gh api repos/o/r/pulls/5/comments -f body=\"$X\" -f commit_id=abc -f path=a -F line=1",
    "read X <<< \"/approve 0123456789abcdef0123456789abcdef01234567\"; gh pr comment 5 --body=\"$X\"; echo '$X'",
    "read X <<< \"/approve 0123456789abcdef0123456789abcdef01234567\"; gh pr comment 5 -b\"$X\"; echo '$X'",
    "gh pr comment 5 --body $'see /approve later'",
    "GH_REPO=o/other gh pr merge 76 --merge --match-head-commit 0123456789abcdef0123456789abcdef01234567",
    "gh pr merge 76 --merge --match-head-commit 0123456789abcdef0123456789abcdef01234567 -R o/other",
    "git switch --orphan main",
    "git checkout --orphan main",
]


def repo(path):
    os.makedirs(path, exist_ok=True)
    env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
    for args in (["init", "-q", "-b", "feat/x"], ["-c", "user.name=p", "-c", "user.email=p@x", "commit", "-q",
                                                  "--allow-empty", "-m", "x"]):
        subprocess.run(["git", "-C", path] + args, check=True, env=env, capture_output=True)


def ask(guard, cmd, cwd):
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd,
          "session_id": "probe"}
    env = dict(os.environ, KZ_TELEMETRY_DIR=os.path.join(S, "probe-log"))
    r = subprocess.run([sys.executable, guard, "hook", "pre"], input=json.dumps(ev), capture_output=True, text=True,
                       cwd=cwd, env=env, timeout=30)
    if r.returncode not in (0, 2):
        return f"EXIT {r.returncode} {r.stderr.strip()[:120]}"
    if not r.stdout.strip():
        return "silent"
    out = json.loads(r.stdout).get("hookSpecificOutput", {})
    return f"{out.get('permissionDecision')}: {out.get('permissionDecisionReason', '')[:110]}"


cwd = os.path.join(S, "probe-repo")
if not os.path.isdir(os.path.join(cwd, ".git")):
    repo(cwd)
for c in CMDS:
    print(repr(c)[:100])
    print("   0.12.3:", ask(OLD, c, cwd))
    print("   0.13.0:", ask(NEW, c, cwd))
