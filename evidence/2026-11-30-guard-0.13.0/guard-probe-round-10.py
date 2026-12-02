"""Round 10 of item #109: the forms of the review of round 9 (a plain body beside an unread word, gh's path
placeholders, `-F=-`). Each command goes through `hook pre` of 0.12.3 and of the guard
named, never run.

usage: python3 guard-probe-round-10.py <0.12.3 guard.py> <new guard.py> <scratch dir>
"""
import json
import os
import subprocess
import sys

OLD, NEW, S = sys.argv[1:4]
SHA = "0123456789abcdef0123456789abcdef01234567"

CMDS = [
    'gh pr comment 5 --body /appro\\ve\\ 0123456789abcdef0123456789abcdef01234567 $X',
    'gh pr comment 5 --body "/app""rove 0123456789abcdef0123456789abcdef01234567" --repo "$R"',
    'gh api repos/o/r/pulls/5/comments -f body=/appro\\ve\\ 0123456789abcdef0123456789abcdef01234567 -f commit_id=$C',
    'gh api repos/o/r/pulls/5/reviews -f event=APPRO\\VE -f body=$B',
    "echo '/approve 0123456789abcdef0123456789abcdef01234567' | gh pr comment 5 -F=-",
    "echo 'looks fine' | gh pr comment 5 -F=-",
    'gh api repos/{owner}/{repo}/pulls/5/reviews',
    'gh api repos/{owner}/{repo}/pulls/5/reviews --jq \'.[] | select(.state == "APPROVED") | .user.login\'',
    'gh api repos/o/r/pulls/5/reviews --jq ".[] | select(.user.login == \\"$ME\\") | .state" | grep -c APPROVED',
    'gh api repos/{owner}/{repo}/pulls/5/reviews -f event=$E',
    "gh api repos/{owner}/{repo}/pulls/5/comments -f body='see /approve later' -f commit_id=abc",
    'gh api repos/{owner}/{repo}/pulls/5/comments {-f,"body=/approve 0123456789abcdef0123456789abcdef01234567"} -f commit_id=abc',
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
