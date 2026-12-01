"""Interleaved timing of `hook pre` for two guard files on the same calls (round 8's load check).
usage: python3 ab-time.py <guard A> <guard B> <scratch dir> <runs>"""
import json, os, statistics, subprocess, sys, time
A, B, D, N = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
os.makedirs(D, exist_ok=True)
subprocess.run(["git", "init", "-q", D], check=True)
calls = ["gh pr comment 5 --body \"see $URL, owner to /approve later\"",
         "gh pr comment 5 --body 'see `x`; the owner will /approve later'",
         "git status --short",
         "cat <<'EOF'\n" + "it's a line of text $X {a,b}\n" * 400 + "EOF\ngh pr comment 5 --body \"$X\""]
env = dict(os.environ, KZ_TELEMETRY_DIR=os.path.join(D, "tel"))
times = {A: [], B: []}
for _ in range(N):
    for g in (A, B):
        for c in calls:
            ev = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": D, "tool_input": {"command": c}})
            t = time.perf_counter()
            subprocess.run([sys.executable, g, "hook", "pre"], input=ev, capture_output=True, text=True, env=env, cwd=D)
            times[g].append(time.perf_counter() - t)
for g in (A, B):
    print(f"{os.path.basename(g)}: median {statistics.median(times[g])*1000:.0f} ms, max {max(times[g])*1000:.0f} ms over {len(times[g])} calls")
