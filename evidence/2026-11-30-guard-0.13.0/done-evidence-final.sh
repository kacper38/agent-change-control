#!/bin/sh
# Final checks of item #109 (guard 0.13.0) at the head of feat/guard-0.13.0, run by the orchestrating session.
# usage: sh done-evidence-final.sh <worktree> <scratch>
W="$1"
S="$2"
cd "$W" || exit 2
PY="uv run --offline --no-project --with pytest --python"
BASE=$(git rev-parse f214685)
echo "head $(git rev-parse HEAD)"
run() { label="$1"; shift; echo; echo "== $label"; "$@" > "$S/final-out.txt" 2>&1; rc=$?; tail -3 "$S/final-out.txt"; echo "exit $rc"; }
run "1 ruff check tools" ruff check tools
run "2 pytest tools, Python 3.13" $PY 3.13 python -m pytest tools -o addopts= --rootdir "$W" -q
run "3 pytest tools, Python 3.9" $PY 3.9 python -m pytest tools -o addopts= --rootdir "$W" -q
run "4 guard.py version" python3 tools/guard/guard.py version
run "5 conformance, Python guard" python3 tools/guard/tests/conformance/conformance_runner.py run --guard "python3 tools/guard/guard.py"
run "6a rust build" sh tools/rs/build.sh build
run "6b rust test" sh tools/rs/build.sh test
run "6c conformance cli:version, Rust guard" python3 tools/guard/tests/conformance/conformance_runner.py run --guard tools/rs/bin/guard --only cli:version
run "7 commit messages since f214685" python3 tools/commit_msg.py --range "$BASE..HEAD"
echo; echo "== 8 git status"; git status --porcelain
