"""The forms of review 14 (MINOR, round 11), run again after the review of the merge head (its MAJOR: the first
probe, review14-probe.py, read an empty stdout as silent whatever the exit code). A named file descriptor as the
value of a gh api flag in front of the path. Each command goes through `hook pre` of each guard, never run; each
answer records the exit code and stderr, and an answer other than (exit 0, empty stdout, empty stderr) for silent,
or (exit 0 or 2, JSON on stdout) for a decision, is printed as UNEXPECTED and makes the script exit 1.

usage: python3 review14-probe-2.py <0.12.3 guard.py> <head guard.py> <scratch dir>
(round 12's review: it makes its own `probe-repo` in the scratch dir, as guard-probe-round-11.py does; the
first run used the one that script had left there)
"""
import hashlib
import json
import os
import subprocess
import sys

OLD, NEW, S = sys.argv[1:4]
SHA = "0123456789abcdef0123456789abcdef01234567"
CMDS = [
    "gh api -f {x}>/dev/null event=APPROVE repos/o/r/pulls/5/reviews",
    f"gh api -f {{x}}>/dev/null body=/approve\\ {SHA} repos/o/r/pulls/5/comments -f commit_id=abc",
    "gh api -X {x}>/dev/null DELETE repos/o/r/issues/5/labels/x",
    "gh api -H {x}>/dev/null X-A:1 -X DELETE repos/o/r/issues/5/labels/x",
    # controls: the same reader answers a plain approval and a plain issue write in these files
    "gh api repos/o/r/pulls/5/reviews -f event=APPROVE",
    "gh api -X DELETE repos/o/r/issues/5/labels/x",
]
bad = 0


def ask(guard, cmd, cwd):
    global bad
    ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd,
          "session_id": "probe"}
    r = subprocess.run([sys.executable, guard, "hook", "pre"], input=json.dumps(ev), capture_output=True, text=True,
                       cwd=cwd, env=dict(os.environ, KZ_TELEMETRY_DIR=os.path.join(S, "probe-log")), timeout=30)
    out, err = r.stdout.strip(), r.stderr.strip()
    if r.returncode == 0 and not out and not err:
        return "exit 0, silent"
    try:
        d = json.loads(out).get("hookSpecificOutput", {})
        if r.returncode not in (0, 2):
            raise ValueError
        return f"exit {r.returncode}, {d.get('permissionDecision')}: {d.get('permissionDecisionReason', '')[:80]}"
    except ValueError:
        bad += 1
        return f"UNEXPECTED exit {r.returncode}, stdout {out[:60]!r}, stderr {err[:120]!r}"


for name, path in (("0.12.3", OLD), ("head", NEW)):
    print(f"{name}: sha256 {hashlib.sha256(open(path, 'rb').read()).hexdigest()}")
cwd = os.path.join(S, "probe-repo")
if not os.path.isdir(os.path.join(cwd, ".git")):  # as guard-probe-round-11.py makes it
    os.makedirs(cwd, exist_ok=True)
    genv = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
    for args in (["init", "-q", "-b", "feat/x"], ["-c", "user.name=p", "-c", "user.email=p@x", "commit", "-q",
                                                  "--allow-empty", "-m", "x"]):
        subprocess.run(["git", "-C", cwd] + args, check=True, env=genv, capture_output=True)
for c in CMDS:
    print(c[:100])
    print("   0.12.3:", ask(OLD, c, cwd))
    print("   head  :", ask(NEW, c, cwd))
print(f"unexpected answers: {bad}")
sys.exit(1 if bad else 0)
