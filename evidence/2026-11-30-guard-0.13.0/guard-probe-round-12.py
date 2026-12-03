"""Round 12 of item #109 on real history: the host's exact-head merge under `approval: required`, in a scratch local
clone of this repository (no network). Its refs/remotes/origin/main gets one commit on top that writes
`"approval": "required"` into .claude/guard.json; each command goes through `hook pre` of each guard named, with
CLAUDE_PROJECT_DIR and the cwd at the clone, never run.

usage: python3 guard-probe-round-12.py <repository> <scratch dir> <name>=<guard.py> ...
"""
import json
import os
import subprocess
import sys

REPO, S = sys.argv[1:3]
GUARDS = [a.split("=", 1) for a in sys.argv[3:]]
C = os.path.join(S, "probe-r12-clone")
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "GH_REPO"}
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", C, "-c", "user.name=p", "-c", "user.email=p@example.invalid", "-c",
                           "commit.gpgsign=false", *args], check=True, capture_output=True, text=True,
                          env=ENV).stdout.strip()


def branch(name: str, path: str) -> str:
    """A head on the old main (`origin/main` before the policy commit) that changes path; returns its hash."""
    git("checkout", "-q", "--detach", "refs/probe/base")
    full = os.path.join(C, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "a") as f:
        f.write("probe\n")
    git("add", path)
    git("commit", "-q", "-m", name)
    return git("rev-parse", "HEAD")


if os.path.exists(C):
    sys.exit(f"{C} exists; this probe builds it fresh")
subprocess.run(["git", "clone", "-q", "--no-local", REPO, C], check=True, env=ENV)
git("remote", "set-url", "origin", "https://github.com/o/r.git")  # gh would merge here; nothing is run
base = git("rev-parse", "refs/remotes/origin/main")
git("update-ref", "refs/probe/base", base)
heads = {
    "a docs-only change": branch("docs", "docs/probe-r12.md"),
    "an unmerged workflow change": branch("workflow", ".github/workflows/probe-r12.yml"),
    "an unmerged guard change": branch("guard", "tools/guard/guard.py"),
    "an unmerged identity tool change": branch("identity", "tools/identity/probe-r12.py"),
}
git("checkout", "-q", "--detach", "refs/probe/base")
policy = json.loads(git("show", "refs/probe/base:.claude/guard.json"))
policy["approval"] = "required"
with open(os.path.join(C, ".claude", "guard.json"), "w") as f:
    json.dump(policy, f, indent=2)
git("add", ".claude/guard.json")
git("commit", "-q", "-m", "policy: approval required")
git("update-ref", "refs/remotes/origin/main", git("rev-parse", "HEAD"))
for label, ref in (("the head of #126 (guard 0.13.0, this branch)", "refs/remotes/origin/feat/guard-0.13.0"),
                   ("the head of #131 (L, merged into main)", "1c88049"),
                   ("the head of #127 (K, a workflow, merged into main)", "refs/remotes/origin/feat/approval-checks")):
    try:
        heads[label] = git("rev-parse", "--verify", ref + "^{commit}")
    except subprocess.CalledProcessError:
        heads[label] = f"(no {ref} in the clone)"
heads["a head the clone does not hold"] = "0123456789abcdef0123456789abcdef01234567"


def ask(guard: str, cmd: str) -> str:
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": C,
          "session_id": "probe"}
    env = dict(ENV, CLAUDE_PROJECT_DIR=C, KZ_TELEMETRY_DIR=os.path.join(S, "probe-log"))
    r = subprocess.run([sys.executable, guard, "hook", "pre"], input=json.dumps(ev), capture_output=True, text=True,
                       cwd=C, env=env, timeout=30)
    out, err = r.stdout.strip(), r.stderr.strip()
    if r.returncode == 0 and not out and not err:
        return "exit 0, silent"
    try:
        d = json.loads(out).get("hookSpecificOutput", {})
        return f"exit {r.returncode}, {d.get('permissionDecision')}: {d.get('permissionDecisionReason', '')[:70]}"
    except ValueError:
        return f"UNEXPECTED exit {r.returncode}, stdout {out[:60]!r}, stderr {err[:120]!r}"


print(f"main before the policy commit: {base}")
print(f"origin/main with approval required: {git('rev-parse', 'refs/remotes/origin/main')}")
for label, sha in heads.items():
    print(f"{label}: {sha}")
    for name, guard in GUARDS:
        print(f"   {name:>8}: {ask(guard, f'gh pr merge 1 --merge --match-head-commit {sha}')}")
