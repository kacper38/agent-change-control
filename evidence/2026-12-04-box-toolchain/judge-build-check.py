#!/usr/bin/env python3
"""Host check of the judge's program (item #139, pull request #152): one real build through box.py's own functions
into a folder of its own, then what the check at every start says about two planted folders.

  python3 -I judge-build-check.py BOX_PY IMAGE JUDGE SHA WORK

BOX_PY is the box.py to load (by importlib; it is never started), so the same script runs against the code before
and after a fix. IMAGE is the box image's tag, looked up first. JUDGE is a folder with the judge's export (it holds
tools/rs); SHA is the judge's commit, used as a folder name only. WORK is an existing empty folder; any other is
refused.

Part 1, a real build: box.judge_program(IMAGE, WORK/clean, SHA, JUDGE). Each entry of the folder it returns (name,
kind by os.lstat, size, mode), the line in guard.sha256, the sha256 of guard computed here, and build.json; then a
second call of judge_program, and inode and st_mtime_ns of each entry before and after it. Expected: three regular
files, the record equal to the computed sha256, nothing changed by the second call.

Part 2, two planted folders, each with guard and build.json copied from part 1's folder by shutil.copy2:
WORK/planted-link/SHA/ whose guard.sha256 is a link to WORK/planted-link/outside.txt, which holds the right line, and
WORK/planted-extra/SHA/ whose guard.sha256 is a regular file with the right line beside a fourth entry, extra. For
each, box.check_judge_program(folder, JUDGE): `refused: <message>` on box.BoxError, ACCEPTED when it returns.
Expected: both refused. Not here: a link planted by a real build in the build's own output folder; the box's unit
tests plant links in the real temporary folder with a fake container.

Standard output is the record: this script's name and sha256, the time (UTC), the image by tag and id, the parts,
last one summary line naming the parts that did not meet the expectation; the home folder shows as ~, the checkout
this script lies in as CHECKOUT. The script deletes nothing: all it makes lies under WORK and stays.
Exit code: 0 when both parts meet the expectation, 1 otherwise or when a step fails, 2 usage.
"""
import datetime
import hashlib
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
from types import ModuleType
from typing import Optional

HOME = os.path.expanduser("~")
CHECKOUT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))


def shown(text: str) -> str:
    return text.replace(CHECKOUT + os.sep, "CHECKOUT/").replace(HOME + os.sep, "~/")


def sha256_of(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def kind(mode: int) -> str:
    if stat.S_ISLNK(mode):
        return "link"
    if stat.S_ISREG(mode):
        return "regular file"
    return "folder" if stat.S_ISDIR(mode) else "other"


def listing(folder: str) -> dict:
    """{name: os.lstat result} of each entry, printed one per line; a link shows its target."""
    found = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        st = found[name] = os.lstat(path)
        to = f" -> {shown(os.readlink(path))}" if stat.S_ISLNK(st.st_mode) else ""
        print(f"  {name}: {kind(st.st_mode)}, {st.st_size} bytes, mode {stat.S_IMODE(st.st_mode):04o}{to}")
    return found


def part1(box: ModuleType, image: str, work: str, sha: str, judge: str) -> Optional[str]:
    """The folder of a build that met the expectation, or None."""
    print("part 1: a real build, judge_program(IMAGE, WORK/clean, SHA, JUDGE)")
    try:
        folder = box.judge_program(image, os.path.join(work, "clean"), sha, judge)
    except (box.BoxError, OSError) as exc:
        print(f"  the build failed: {shown(str(exc))}")
        return None
    print(f"  returned {shown(folder)}, mode {stat.S_IMODE(os.lstat(folder).st_mode):04o}")
    before = listing(folder)
    bad = []
    if sorted(before) != ["build.json", "guard", "guard.sha256"] or any(
            not stat.S_ISREG(st.st_mode) for st in before.values()):
        bad.append("the folder does not hold exactly three regular files")
    try:
        with open(os.path.join(folder, "guard.sha256"), encoding="utf-8") as fh:
            record = fh.read()
        computed = sha256_of(os.path.join(folder, "guard"))
        with open(os.path.join(folder, "build.json"), encoding="utf-8") as fh:
            facts = fh.read().strip()
    except OSError as exc:
        print(f"  cannot read the folder's files: {shown(str(exc))}")
        return None
    print(f"  record in guard.sha256: {record!r}")
    print(f"  sha256 of guard, computed here: {computed}")
    if record != f"{computed}  guard\n":
        bad.append("the record is not the computed sha256")
    print(f"  build.json: {facts}")
    try:
        again = box.judge_program(image, os.path.join(work, "clean"), sha, judge)
    except (box.BoxError, OSError) as exc:
        print(f"  the second call failed: {shown(str(exc))}")
        return None
    print(f"  second call returned {'the same folder' if again == folder else shown(again)}; each entry after it:")
    after = {name: os.lstat(os.path.join(folder, name)) for name in sorted(os.listdir(folder))}
    for name in sorted(set(before) | set(after)):
        old = (before[name].st_ino, before[name].st_mtime_ns) if name in before else None
        new = (after[name].st_ino, after[name].st_mtime_ns) if name in after else None
        print(f"  {name}: before (inode, mtime_ns) {old}, after {new}: {'unchanged' if old == new else 'CHANGED'}")
        if old != new:
            bad.append(f"{name} changed")
    if again != folder:
        bad.append("the second call returned another folder")
    print(f"part 1: {'NOT MET: ' + '; '.join(bad) if bad else 'met'}")
    return None if bad else folder


def plant(work: str, which: str, sha: str, built: str) -> str:
    """WORK/<which>/SHA/ with guard and build.json copied from built and guard.sha256 as part 2 says."""
    base = os.path.join(work, which)
    folder = os.path.join(base, sha)
    os.makedirs(folder)
    for name in ("guard", "build.json"):
        shutil.copy2(os.path.join(built, name), os.path.join(folder, name))
    line = f"{sha256_of(os.path.join(folder, 'guard'))}  guard\n"
    record = os.path.join(base, "outside.txt") if which == "planted-link" else os.path.join(folder, "guard.sha256")
    with open(record, "x", encoding="utf-8") as fh:
        fh.write(line)
    if which == "planted-link":
        os.symlink(record, os.path.join(folder, "guard.sha256"))
    else:
        with open(os.path.join(folder, "extra"), "x", encoding="utf-8") as fh:
            fh.write("a fourth entry\n")
    return folder


def part2(box: ModuleType, work: str, sha: str, judge: str, built: str) -> bool:
    print("part 2: the check at every start, check_judge_program(folder, JUDGE), on two planted folders")
    refused = 0
    for which in ("planted-link", "planted-extra"):
        try:
            folder = plant(work, which, sha, built)
        except OSError as exc:
            print(f"  cannot plant {which}: {shown(str(exc))}")
            continue
        print(f"  {shown(folder)}:")
        listing(folder)
        try:
            box.check_judge_program(folder, judge)
        except box.BoxError as exc:
            print(f"  refused: {shown(str(exc))}")
            refused += 1
        else:
            print("  ACCEPTED")
    print(f"part 2: {'met' if refused == 2 else f'NOT MET: {refused} of 2 refused'}")
    return refused == 2


def main(argv: list) -> int:
    if len(argv) != 5 or any(a.startswith("-") for a in argv):
        sys.stderr.write(__doc__ or "")
        return 2
    box_py, image, judge, sha = argv[0], argv[1], os.path.abspath(argv[2]), argv[3]
    work = os.path.abspath(argv[4])
    if not os.path.isfile(box_py) or not os.path.isdir(os.path.join(judge, "tools", "rs")) or os.sep in sha or (
            sha in ("", ".", "..")):
        sys.stderr.write(f"judge-build-check: BOX_PY {shown(box_py)} is no file, JUDGE {shown(judge)} has no "
                         f"tools/rs, or SHA {sha!r} is no folder name\n")
        return 2
    if not os.path.isdir(work) or os.listdir(work):
        sys.stderr.write(f"judge-build-check: WORK {shown(work)} is not an existing empty folder\n")
        return 2
    print(f"script: judge-build-check.py, sha256 {sha256_of(__file__)}")
    print(f"run: {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    r = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", image], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        print(f"image: {image}: docker image inspect failed: {r.stderr.strip()[:200]}")
        print("summary: not met: part 1, part 2 (not run); exit 1")
        return 1
    print(f"image: {image}, id {r.stdout.strip()}")
    print(f"box.py: {shown(os.path.abspath(box_py))}, sha256 {sha256_of(box_py)}")
    print(f"judge: {shown(judge)}, commit {sha}")
    print(f"work: {shown(work)}")
    spec = importlib.util.spec_from_file_location("box_under_check", box_py)
    try:
        if spec is None or spec.loader is None:
            raise ImportError("importlib has no loader for it")
        box = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = box
        spec.loader.exec_module(box)
    except (OSError, SyntaxError, ImportError) as exc:
        print(f"summary: not met: part 1, part 2 (box.py cannot be loaded: {shown(str(exc))}); exit 1")
        return 1
    built = part1(box, image, work, sha, judge)
    if built is None:
        print("part 2: not run, part 1 gave no folder that met the expectation")
    ok2 = built is not None and part2(box, work, sha, judge, built)
    failed = [name for name, ok in (("part 1", built is not None), ("part 2", ok2)) if not ok]
    print(f"summary: {'not met: ' + ', '.join(failed) + '; exit 1' if failed else 'both parts met; exit 0'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
