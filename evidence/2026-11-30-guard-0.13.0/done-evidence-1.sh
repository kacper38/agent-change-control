#!/bin/sh
# The orchestrator's rerun of packet M part 1's done evidence (brief-m1-rows.md, evidence 5 corrected to the
# rootdir-relative --deselect). usage: sh m1-recheck.sh <worktree> <scratch>
W="$1"
S="$2"
cd "$W" || exit 2
PY="uv run --offline --no-project --with pytest --python"
echo "head $(git rev-parse HEAD)"
step() { echo; echo "== $*"; "$@" 2>&1 | tail -4; echo "exit $?"; }
run() { label="$1"; shift; echo; echo "== $label"; "$@" > "$S/m1-recheck-out.txt" 2>&1; rc=$?; tail -3 "$S/m1-recheck-out.txt"; echo "exit $rc"; }
run "1 ruff" ruff check tools
run "2 kept 3.13" $PY 3.13 python -m pytest tools/guard/tests/test_guard_0130.py -k kept -o addopts= --rootdir "$W" -q
run "3 kept 3.9" $PY 3.9 python -m pytest tools/guard/tests/test_guard_0130.py -k kept -o addopts= --rootdir "$W" -q
run "4 new rows red" python3 "$S/m1/new-rows-red.py" "$W"
run "5 rest of guard suite 3.13" $PY 3.13 python -m pytest tools/guard/tests --deselect tools/guard/tests/test_guard_0130.py -o addopts= --rootdir "$W" -q
run "5b rest of guard suite 3.9" $PY 3.9 python -m pytest tools/guard/tests --deselect tools/guard/tests/test_guard_0130.py -o addopts= --rootdir "$W" -q
echo; echo "== 6 tree"; git status --porcelain; git diff --name-only f214685..HEAD; git log --format='%h %s' f214685..HEAD
