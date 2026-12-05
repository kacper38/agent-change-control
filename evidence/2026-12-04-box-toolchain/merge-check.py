#!/usr/bin/env python3
"""Checks the merge of main into pull request #152 (item #139) from the commits alone: the merge commit is git's own
merge result for every file but DECISIONS.md, and its DECISIONS.md is main's file followed by the bytes the branch
added to the base's file.

  python3 -I merge-check.py MERGE BASE

Run from the checkout's top folder. MERGE is the merge commit, BASE the merge base it is said to have. The checks, in
this order, all of them run:
  1. MERGE has exactly two parents.
  2. git merge-base of the two parents equals BASE.
  3. git merge-tree --write-tree --name-only <parent 1> <parent 2> exits 1 with DECISIONS.md its only conflicted file.
  4. git diff --name-only <that tree> MERGE names DECISIONS.md only.
  5. DECISIONS.md at BASE, parent 1, parent 2 and MERGE (size and sha256 of each): parent 1's bytes start with BASE's,
     and MERGE's bytes are parent 2's followed by parent 1's after the length of BASE's.

Standard output is the record: this script's name and sha256, the time (UTC), one line per check with the values it
compared (check 5 lists the four files first), last one summary line naming every check that failed. The script
deletes nothing, writes no file and changes no ref; git merge-tree --write-tree writes tree objects, by design.
Exit code: 0 when every check holds, 1 when one fails, 2 usage or a git command that fails.
"""
import datetime
import hashlib
import os
import subprocess
import sys

HOME = os.path.expanduser("~")
DECISIONS = "DECISIONS.md"
VERDICT = {True: "holds", False: "FAILS"}


class GitFailed(Exception):
    """A git command failed or could not start; the message names it."""


def git(*args: str, ok: tuple = (0,)) -> tuple[int, bytes]:
    try:
        r = subprocess.run(["git", *args], capture_output=True)
    except OSError as exc:
        raise GitFailed(f"cannot run git: {exc}") from None
    if r.returncode not in ok:
        why = r.stderr.decode(errors="replace").strip().replace(HOME + os.sep, "~/")
        raise GitFailed(f"git {' '.join(args)} exited {r.returncode}: {why[:200] or 'no message'}")
    return r.returncode, r.stdout


def text(data: bytes) -> str:
    return data.decode(errors="replace").strip()


def info(blob: bytes) -> str:
    return f"{len(blob)} bytes, sha256 {hashlib.sha256(blob).hexdigest()}"


def check_parents(s: dict) -> bool:
    parents = text(git("rev-list", "--parents", "-n", "1", s["merge"])[1]).split()[1:]
    if len(parents) == 2:
        s["p1"], s["p2"] = parents
    ok = len(parents) == 2
    print(f"check 1, two parents: {len(parents)} ({', '.join(parents) or 'none'}): {VERDICT[ok]}")
    return ok


def check_base(s: dict) -> bool:
    found = text(git("merge-base", s["p1"], s["p2"])[1])
    ok = found == s["base"]
    print(f"check 2, merge base: git merge-base of the parents {found}, BASE {s['base']}: {VERDICT[ok]}")
    return ok


def check_merge_tree(s: dict) -> bool:
    code, out = git("merge-tree", "--write-tree", "--name-only", s["p1"], s["p2"], ok=(0, 1))
    lines = out.decode(errors="replace").split("\n")
    s["tree"] = lines[0].strip()
    conflicted = []
    for line in lines[1:]:
        if not line:  # a blank line ends the conflicted files; git's informational messages follow
            break
        conflicted.append(line)
    ok = code == 1 and conflicted == [DECISIONS]
    print(f"check 3, git's own merge: merge-tree exit {code}, tree {s['tree']}, conflicted: "
          f"{', '.join(conflicted) or 'none'}: {VERDICT[ok]}")
    return ok


def check_diff(s: dict) -> bool:
    if not s.get("tree"):
        print("check 4, MERGE against git's merge: not run, check 3 gave no tree: FAILS")
        return False
    names = text(git("diff", "--name-only", s["tree"], s["merge"])[1]).splitlines()
    ok = names == [DECISIONS]
    print(f"check 4, MERGE against git's merge: tree {s['tree']} and MERGE differ in: "
          f"{', '.join(names) or 'nothing'}: {VERDICT[ok]}")
    return ok


def check_bytes(s: dict) -> bool:
    blobs = []
    for label, commit in (("BASE", s["base"]), ("parent 1", s["p1"]), ("parent 2", s["p2"]), ("MERGE", s["merge"])):
        blobs.append(git("cat-file", "blob", f"{commit}:{DECISIONS}")[1])
        print(f"  {DECISIONS} at {label} {commit[:12]}: {info(blobs[-1])}")
    base, p1, p2, merge = blobs
    starts = p1.startswith(base)
    added = p1[len(base):]
    equal = merge == p2 + added
    first = added.split(b"\n", 1)[0].decode(errors="replace") if starts else None
    print(f"check 5, the bytes of {DECISIONS}: parent 1 starts with BASE's: {starts}; MERGE equals parent 2 followed "
          f"by parent 1 after byte {len(base)} ({info(added)}): {equal}; first line of that part: "
          f"{first!r}: {VERDICT[starts and equal]}")
    return starts and equal


CHECKS = (check_parents, check_base, check_merge_tree, check_diff, check_bytes)


def main(argv: list) -> int:
    if len(argv) != 2 or any(a.startswith("-") for a in argv):
        sys.stderr.write(__doc__ or "")
        return 2
    try:
        merge, base = (text(git("rev-parse", "--verify", f"{a}^{{commit}}")[1]) for a in argv)
    except GitFailed as exc:
        sys.stderr.write(f"merge-check: {exc}\n")
        return 2
    with open(__file__, "rb") as fh:
        print(f"script: merge-check.py, sha256 {hashlib.sha256(fh.read()).hexdigest()}")
    print(f"run: {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"MERGE {merge}, BASE {base}")
    s = {"merge": merge, "base": base}
    failed, errored = [], []
    for n, check in enumerate(CHECKS, 1):
        if n > 1 and "p1" not in s:
            print(f"check {n}: not run, MERGE has not exactly two parents: FAILS")
            failed.append(n)
            continue
        try:
            if not check(s):
                failed.append(n)
        except GitFailed as exc:
            print(f"check {n}: {exc}")
            errored.append(n)
    code = 2 if errored else 1 if failed else 0
    names = [f"check {n}{' (git failed)' if n in errored else ''}" for n in sorted(failed + errored)]
    print(f"summary: {'failed: ' + ', '.join(names) if names else 'every check holds'}; exit {code}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
