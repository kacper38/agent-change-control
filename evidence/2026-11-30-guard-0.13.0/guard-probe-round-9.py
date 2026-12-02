"""Round 9 of item #109: the review of round 8 and this session's own probes (gh's flag spellings, the GraphQL
query field, the older class left as a limit). Each command goes through `hook pre` of 0.12.3 and of the guard
named, never run.

usage: python3 guard-probe-round-9.py <0.12.3 guard.py> <new guard.py> <scratch dir>
"""
import json
import os
import subprocess
import sys

OLD, NEW, S = sys.argv[1:4]
SHA = "0123456789abcdef0123456789abcdef01234567"

CMDS = [
    'X="/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body ~X',
    'OLDPWD="/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body ~-',
    'hash x="/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body =x',
    'gh pr comment 5 {-b,"/approve 0123456789abcdef0123456789abcdef01234567"}',
    'gh api repos/o/r/pulls/5/comments {-f,"body=/approve 0123456789abcdef0123456789abcdef01234567"} -f commit_id=abc',
    'gh pr review 5 {--approve,}',
    'gh api repos/o/r/pulls/5/reviews {-f,event=APPROVE}',
    '{git,} push --force origin main',
    'git push {--force,} origin main',
    '{rm,} -rf /tmp/x',
    'git -c {user.name,}=x commit -m y',
    'gh pr review 5 -ab ok',
    'gh pr review 5 --approve=true',
    'gh pr review 5 --approve=1',
    'gh pr review 5 -a=true',
    'gh pr review 5 -a=1',
    'gh pr review 5 --approve=false -c -b x',
    'gh pr comment 5 -b "\\/approve 0123456789abcdef0123456789abcdef01234567"',
    "gh pr review 5 $'-a'",
    'X=-a; gh pr review 5 $X',
    'gh pr comment 5 --body /etc(e:\'reply=("/approve 0123456789abcdef0123456789abcdef01234567")\':)',
    'read X <<< "/approve 0123456789abcdef0123456789abcdef01234567" # it\'s\ngh pr comment 5 --body="$X" # isn\'t',
    'cat <<\'EOF\'\nit\'s\nEOF\nread X <<< "/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body="$X"; cat <<\'EOF\'\nisn\'t\nEOF',
    "gh api -if body='/approve 0123456789abcdef0123456789abcdef01234567' repos/o/r/pulls/5/comments -f commit_id=abc",
    "gh api repos/o/r/pulls/5/comments -if body='/approve 0123456789abcdef0123456789abcdef01234567' -f commit_id=abc",
    "gh api repos/o/r/pulls/5/comments -f=body='/approve 0123456789abcdef0123456789abcdef01234567' -f commit_id=abc",
    'gh api repos/o/r/pulls/5/reviews -if event=APPROVE',
    'gh api repos/o/r/pulls/5/reviews -f=event=APPROVE',
    "gh pr comment 5 -b='/approve 0123456789abcdef0123456789abcdef01234567'",
    'gh api -iXDELETE repos/o/r/issues/5/labels/x',
    'gh api -XDELETE repos/o/r/issues/5/labels/x',
    "cd ~/x && gh pr comment 5 --body 'looks fine'",
    'gh api graphql -if query=\'mutation { addPullRequestReview(input: {pullRequestId: "X", event: APPROVE}) { clientMutationId } }\'',
    'gh api graphql -f=query=\'mutation { addPullRequestReview(input: {pullRequestId: "X", event: APPROVE}) { clientMutationId } }\'',
    'gh api graphql -f=query=\'mutation { addComment(input: {subjectId: "X", body: "looks fine"}) { clientMutationId } }\'',
    'gh api graphql -if query=\'mutation { createIssue(input: {repositoryId: "X", title: "t"}) { clientMutationId } }\'',
    'gh api graphql -f query=\'mutation { createIssue(input: {repositoryId: "X", title: "t"}) { clientMutationId } }\'',
    'gh api -X GET -X DELETE repos/o/r/issues/5/labels/x',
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
