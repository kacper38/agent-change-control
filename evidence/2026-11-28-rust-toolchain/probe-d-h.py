"""Probes (d) and (h) of item #119: build timings, and whether two builds of one commit give the same bytes.

(d) a cold build, a build with nothing changed and a build after one changed source line, on the host and in a
    container of the pinned image (--network none);
(h) the program's SHA-256 from two builds in one place, from two places on the host, and from two builds in the
    container. Recorded, not required.
Each place is a fresh `git archive` of HEAD under <out>. A second cold build in one place moves target/ aside.
Usage: python3 -I probe-d-h.py <worktree> <out folder (must not exist)>
"""
import hashlib
import os
import subprocess
import sys
import time

IMAGE = "rust:1.100.0-slim-bookworm@sha256:bb875b0f8ce726053e259034848c471840e96bfe591fd52556178ae9a05e6126"
worktree, out = sys.argv[1], os.path.abspath(sys.argv[2])
os.makedirs(out)  # refuses an existing folder
head = subprocess.run(["git", "-C", worktree, "rev-parse", "HEAD"], capture_output=True, text=True,
                      check=True).stdout.strip()
lines = [f"head {head}"]
log_number = 0


def checkout(name):
    folder = os.path.join(out, name)
    os.makedirs(folder)
    archive = subprocess.run(["git", "-C", worktree, "archive", "--format=tar", head], capture_output=True,
                             check=True).stdout
    subprocess.run(["tar", "-C", folder, "-xf", "-"], input=archive, check=True)
    return folder


def build(folder, where):
    """One build.sh build; returns seconds (host: wall; container: measured inside, docker start excluded)."""
    global log_number
    log_number += 1
    if where == "host":
        argv = ["sh", os.path.join(folder, "tools/rs/build.sh"), "build"]
    else:
        inner = ('a=$(date +%s%N); sh tools/rs/build.sh build; s=$?; b=$(date +%s%N); '
                 'echo "inner_ms=$(( (b - a) / 1000000 ))" >&2; exit $s')
        argv = ["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}",
                "-v", f"{folder}:/src", "-w", "/src", IMAGE, "sh", "-c", inner]
    start = time.monotonic()
    result = subprocess.run(argv, capture_output=True, text=True)
    wall = time.monotonic() - start
    with open(os.path.join(out, f"log-{log_number:02d}-{where}.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"$ {' '.join(argv)}\nexit={result.returncode}\n{result.stdout}{result.stderr}")
    if result.returncode != 0:
        raise SystemExit(f"build failed in {folder} ({where}), see log-{log_number:02d}-{where}.txt")
    if where == "container":
        inner_ms = [ln for ln in result.stderr.splitlines() if ln.startswith("inner_ms=")][-1]
        return int(inner_ms.split("=")[1]) / 1000, wall
    return wall, wall


def program_sha(folder):
    with open(os.path.join(folder, "tools/rs/bin/guard"), "rb") as fh:
        data = fh.read()
    return hashlib.sha256(data).hexdigest(), len(data)


def change_one_line(folder):
    path = os.path.join(folder, "tools/rs/guard/src/main.rs")
    text = open(path, encoding="utf-8").read()
    old = "/// Exit code of a denial: both harnesses read 2 as deny.\n"
    assert text.count(old) == 1
    open(path, "w", encoding="utf-8").write(text.replace(old, "/// Exit code of a denial (both harnesses: deny).\n"))


def move_target(folder):
    target = os.path.join(folder, "tools/rs/target")
    os.rename(target, target + ".first")


for where in ("host", "container"):
    one = checkout(f"{where}-1")
    cold, cold_wall = build(one, where)
    first = program_sha(one)
    again, again_wall = build(one, where)
    move_target(one)
    cold2, _ = build(one, where)
    second = program_sha(one)
    lines.append(f"\n[{where}] (d) cold build {cold:.1f} s (wall {cold_wall:.1f} s); nothing changed {again:.1f} s "
                 f"(wall {again_wall:.1f} s); second cold build in the same place {cold2:.1f} s")
    lines.append(f"[{where}] (h) twice in one place: {first[0]} ({first[1]} bytes) and {second[0]} -> "
                 f"{'same' if first == second else 'DIFFERENT'}")
    if where == "host":
        two = checkout("host-2")
        build(two, where)
        other = program_sha(two)
        lines.append(f"[host] (h) two places ({one} and {two}): {first[0]} and {other[0]} -> "
                     f"{'same' if first == other else 'DIFFERENT'}")
    change_one_line(one)
    changed, changed_wall = build(one, where)
    lines.append(f"[{where}] (d) after one changed source line {changed:.1f} s (wall {changed_wall:.1f} s)")

with open(os.path.join(out, "summary.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines) + "\n")
print("\n".join(lines))
