"""What the guard of a checkout answers in a box and on the host to a list of shell commands (third review of item
#119, finding 2). Nothing the lines name is run.

The box is injected as tools/guard/tests/test_heldout_0_12_0.py injects it: that file's child program (CHILD)
imports a copy of the guard, replaces `box_facts` with the facts of a valid box (VALID) and calls `main` with
`hook pre`. Both are read from the test's source here, not copied; the script stops when the source no longer holds
them as plain values. The copy of the guard is the judge (its folder holds the checkout's committed guard.json), and
the event's folder is a repository of its own with the same guard.json, so no local override is read. The host rows
call the checkout's guard as the hook does, with the facts of this machine.

usage: python3 -B guard-probe-box.py <checkout> <guard-probe-box-commands.txt> <scratch folder (new)>
"""
import ast
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
checkout, listing, out = (pathlib.Path(a).resolve() for a in sys.argv[1:4])
if out.exists():
    sys.exit(f"{out} exists; use a fresh folder")
source = checkout / "tools" / "guard" / "guard.py"
heldout = checkout / "tools" / "guard" / "tests" / "test_heldout_0_12_0.py"


def from_test(name: str):
    """The value the held-out test assigns to `name` at module level, when it is a plain literal."""
    for node in ast.parse(heldout.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == [name]:
            return ast.literal_eval(node.value)
    sys.exit(f"{heldout.name} assigns no plain value to {name}: this probe no longer knows how the box is injected")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout.strip()


CHILD, VALID = from_test("CHILD"), from_test("VALID")
committed = (checkout / ".claude" / "guard.json").read_text(encoding="utf-8")
judge = out / "judge"
(judge / "tools" / "guard").mkdir(parents=True)
(judge / ".claude").mkdir()
shutil.copyfile(source, judge / "tools" / "guard" / "guard.py")
(judge / ".claude" / "guard.json").write_text(committed, encoding="utf-8")
repo = out / "repo"
(repo / ".claude").mkdir(parents=True)
git("init", "-q", "-b", "feat/x", str(repo))
(repo / ".claude" / "guard.json").write_text(committed, encoding="utf-8")

version = subprocess.run([sys.executable, "-B", str(source), "version"], check=True, capture_output=True, text=True)
print(f"head {git('-C', str(checkout), 'rev-parse', 'HEAD')}, guard {version.stdout.strip()}")
print(f"guard.py last changed in {git('-C', str(checkout), 'log', '-1', '--format=%h', '--', 'tools/guard/guard.py')}, "
      f"clean: {not git('-C', str(checkout), 'status', '--porcelain', '--', 'tools/guard', '.claude/guard.json')}")
print(f"this script sha256 {hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}")
commands = [c for c in listing.read_text(encoding="utf-8").splitlines() if c.strip()]
cleared = ("CLAUDE_CODE_REMOTE", "CLAUDE_PROJECT_DIR")
failed = False
for where in ("box", "host"):
    print(f"== {where}")
    for i, command in enumerate(commands):
        tel = out / f"telemetry-{where}-{i}"
        tel.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("KZ_") and k not in cleared}
        env.update(KZ_TELEMETRY_DIR=str(tel), PYTHONDONTWRITEBYTECODE="1")
        event = {"cwd": str(repo), "session_id": "probe", "transcript_path": "/x", "permission_mode": "default",
                 "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                 "tool_use_id": f"toolu_{i}"}
        if where == "box":
            env["HELDOUT_FACTS"] = json.dumps(VALID)
            argv = [sys.executable, "-B", "-c", CHILD, str(judge / "tools" / "guard" / "guard.py"), "pre"]
        else:
            argv = [sys.executable, "-B", str(source), "hook", "pre", "--wrapper", "claude"]
        done = subprocess.run(argv, input=json.dumps(event), capture_output=True, text=True, env=env, cwd=str(repo))
        verdict, reason = "silent", ""
        if done.stdout.strip():
            answer = json.loads(done.stdout).get("hookSpecificOutput", {})
            verdict, reason = answer.get("permissionDecision", "?"), answer.get("permissionDecisionReason", "")
        else:
            log = tel / "decisions.jsonl"
            lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
            logged = sorted({json.dumps(x.get("rules")) for x in lines if x.get("verdict") == "logged"})
            if logged:
                verdict, reason = "logged", "; ".join(logged)
        print(f"{verdict:6} exit {done.returncode} | {command[:100]} | {reason[:120]}")
        if done.returncode not in (0, 2):
            failed = True
            print(f"       stderr: {done.stderr.strip()[-300:]}")
sys.exit(1 if failed else 0)
