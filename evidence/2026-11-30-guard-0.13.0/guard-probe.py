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
    # /approve bodies the tracker would count after str.strip()
    f"gh pr comment 76 --body '/approve {SHA}'",
    f"gh pr comment 76 --body $'/approve {SHA}'",
    f"gh pr comment 76 --body $'\\r/approve {SHA}'",
    f"gh pr comment 76 --body '\u00a0/approve {SHA}'",
    f"gh pr comment 76 --body '\u2003/approve {SHA}'",
    f"gh pr comment 76 --body '\x0c/approve {SHA}'",
    f"gh pr comment 76 --body '\r/approve {SHA}'",
    f"gh pr comment 76 --body \"$(printf '/approve {SHA}')\"",
    "gh pr comment 76 -F body.md",
    f"gh pr review 76 --comment -b '/approve {SHA}'",
    f"gh api repos/o/r/issues/76/comments -f body='/approve {SHA}'",
    "gh api graphql -f query='mutation{addComment(input:{subjectId:\"X\",body:\"/approve " + SHA
    + "\"}){clientMutationId}}'",
    # another credential for git
    "git -c http.extraHeader='Authorization: bearer x' push",
    "git -c core.askPass=/tmp/x push",
    "git -c core.sshCommand='ssh -i k' push",
    "GIT_SSH_COMMAND='ssh -i k' git push",
    "GIT_SSH=/tmp/x git push",
    # neighbours of the ref rows
    "git branch -c main backup",
    "git branch -m main old-main",
    "git branch -f main origin/main",
    "git fetch origin main:main",
    "git checkout -b feat/y main",
    "git switch -c feat/y origin/main",
    "git rebase origin/main",
    "git merge origin/main",
    "git push origin HEAD:refs/heads/feat/x",
    "git push -u origin feat/x",
    # habitual commands that must stay silent
    "git -c user.name=x log -1",
    "git commit -m 'docs: export GIT_AUTHOR_NAME=x is denied'",
    "echo 'export GIT_AUTHOR_NAME=x' >> notes.md",
    "gh auth status",
    "gh pr view 76 --json headRefOid",
    "git config --get user.name",
    "git config user.name",
    f"gh pr merge 76 --squash --match-head-commit {SHA}",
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
