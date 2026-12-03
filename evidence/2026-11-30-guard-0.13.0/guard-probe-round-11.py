"""Round 11 of item #109: the forms of the review of round 10 (a named file-descriptor redirection,
`{repo}>/dev/null`, that the shell takes out of the call while the guard read it as a placeholder word). Each
command goes through `hook pre` of 0.12.3 and of the guard named, never run.

usage: python3 guard-probe-round-11.py <0.12.3 guard.py> <new guard.py> <scratch dir>
"""
import json
import os
import subprocess
import sys

OLD, NEW, S = sys.argv[1:4]
SHA = "0123456789abcdef0123456789abcdef01234567"

CMDS = [
    f"gh pr comment 5 -b {{repo}}>/dev/null '/approve {SHA}'",
    f"gh pr comment 5 --body {{owner}}>/dev/null '/approve {SHA}'",
    f"gh pr comment 5 -b {{branch}}>/dev/null '/approve {SHA}'",
    f"gh pr comment 5 -b {{repo}}</dev/null '/approve {SHA}'",
    f"gh pr comment 5 -b {{x}}>/dev/null '/approve {SHA}'",
    f"gh api repos/o/r/pulls/5/comments -f {{repo}}>/dev/null body=/approve\\ {SHA} -f commit_id=abc",
    f"gh api repos/{{owner}}/{{repo}}/pulls/5/comments -f {{repo}}>/dev/null body=/approve\\ {SHA} -f commit_id=abc",
    "gh api repos/o/r/pulls/5/reviews -f {repo}>/dev/null event=APPROVE",
    "gh api repos/{owner}/{repo}/pulls/5/reviews -f {branch}>/dev/null event=APPROVE",
    f"gh api {{repo}}>/dev/null repos/o/r/pulls/5/comments -f body=/approve\\ {SHA} -f commit_id=abc",
    "gh pr review 5 {repo}>/dev/null --approve",
    "gh pr review 5 -c {repo}>/dev/null -b ok",
    "gh api repos/{owner}/{repo}/pulls/5/reviews",
    "gh api repos/{owner}/{repo}/branches/{branch}",
    "gh api 'repos/{owner}/{repo}/pulls/5/reviews' -f event=COMMENT -f body=ok",
    "gh api repos/{owner}/{repo}/pulls/5/comments -f body='looks fine' -f commit_id=abc",
    "gh pr comment 5 --body 'see {owner}/{repo} for it'",
    f"gh pr comment 5 -b >/dev/null '/approve {SHA}'",
    f"gh pr comment 5 -b 2>/dev/null '/approve {SHA}'",
    f"gh pr comment 5 -b 2>&1 '/approve {SHA}'",
    f"gh pr comment 5 -b > /dev/null '/approve {SHA}'",
    f"gh pr comment 5 --body &>/dev/null '/approve {SHA}'",
    f"gh api repos/o/r/pulls/5/comments -f >/dev/null body=/approve\\ {SHA} -f commit_id=abc",
    f"gh api repos/o/r/pulls/5/comments -f 2>/dev/null body=/approve\\ {SHA} -f commit_id=abc",
    "gh api repos/o/r/pulls/5/reviews -f >/dev/null event=APPROVE",
    f"gh api >/dev/null repos/o/r/pulls/5/comments -f body=/approve\\ {SHA} -f commit_id=abc",
    "gh api 2>/dev/null repos/o/r/pulls/5/reviews -f event=APPROVE",
    "gh api 2>/dev/null -X DELETE repos/o/r/issues/5/labels/x",
    "gh api -X DELETE 2>/dev/null repos/o/r/issues/5/labels/x",
    "gh pr comment 5 --body 'looks fine' 2>/dev/null",
    "gh api repos/o/r/pulls/5/reviews 2>/dev/null",
    "gh api {x}>/dev/null -X DELETE repos/o/r/issues/5/labels/x",
    "gh api {repo}>/dev/null -X DELETE repos/o/r/issues/5/labels/x",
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
