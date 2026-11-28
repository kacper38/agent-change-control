#!/usr/bin/env python3
"""Where the time of one guard call goes (item #116): the guard as the hooks start it, against the same file
imported with cached bytecode, against the interpreter alone.

  python3 evidence/2026-11-27-conformance-runner/hook-start-time.py <checkout> [<python> ...]

Standard library only. It writes nothing into the checkout: guard.py is copied to a temporary folder, compiled to
bytecode there once per interpreter, and started 30 times each way in an environment built from nothing (PATH and
a HOME in the temporary folder). The figures are medians in milliseconds and depend on the machine.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

EVENT = (b'{"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git status"}, '
         b'"cwd": "/nonexistent"}')
ARGS = ["hook", "pre", "--wrapper", "claude"]
RUNS = 30


def median_ms(argv: list, stdin: bytes, env: dict, cwd: str) -> float:
    times = []
    for _ in range(RUNS):
        start = time.perf_counter()
        subprocess.run(argv, input=stdin, capture_output=True, env=env, cwd=cwd)
        times.append((time.perf_counter() - start) * 1000)
    return sorted(times)[len(times) // 2]


def main(argv: list) -> int:
    guard = pathlib.Path(argv[0]).resolve() / "tools" / "guard" / "guard.py"
    pythons = argv[1:] or [sys.executable]
    with tempfile.TemporaryDirectory(prefix="hook-start-") as tmp:
        folder = pathlib.Path(tmp) / "tools" / "guard"
        folder.mkdir(parents=True)
        shutil.copyfile(guard, folder / "guard.py")
        (folder / "launch_guard.py").write_text("import sys\nimport guard\nsys.exit(guard.main(sys.argv[1:]))\n")
        home = pathlib.Path(tmp) / "home"
        home.mkdir()
        env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(home), "KZ_TELEMETRY_DIR": str(home / "t")}
        print(f"guard.py: {sum(1 for _ in guard.open(encoding='utf-8'))} lines; {RUNS} runs each; medians in ms")
        for python in pythons:
            version = subprocess.run([python, "-c", "import sys; print(sys.version.split()[0])"],
                                     capture_output=True, text=True, env=env).stdout.strip()
            subprocess.run([python, "-m", "py_compile", str(folder / "guard.py")], env=env, cwd=tmp)  # the cache
            main_script = median_ms([python, str(folder / "guard.py"), *ARGS], EVENT, env, tmp)
            imported = median_ms([python, str(folder / "launch_guard.py"), *ARGS], EVENT, env, tmp)
            alone = median_ms([python, "-c", "pass"], b"", env, tmp)
            cached = sorted(p.name for p in (folder / "__pycache__").glob("*"))  # empty when the folder is not there
            print(f"python {version} ({python}): as a main script {main_script:.1f} | imported, cached bytecode "
                  f"{imported:.1f} | interpreter alone {alone:.1f} | bytecode beside the source: {cached}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
