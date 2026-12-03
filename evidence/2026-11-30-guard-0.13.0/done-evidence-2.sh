#!/bin/sh
# The orchestrator's rerun of packet M part 2's done evidence (brief-m2-code.md, evidence 1-8).
# usage: sh m2-recheck.sh <worktree> <scratch>
W="$1"
S="$2"
cd "$W" || exit 2
PY="uv run --offline --no-project --with pytest --python"
BASE=$(git rev-parse f214685)
echo "head $(git rev-parse HEAD)"
run() { label="$1"; shift; echo; echo "== $label"; "$@" > "$S/m2-recheck-out.txt" 2>&1; rc=$?; tail -4 "$S/m2-recheck-out.txt"; echo "exit $rc"; }
run "1 ruff" ruff check tools
run "2 whole suite 3.13" $PY 3.13 python -m pytest tools -o addopts= --rootdir "$W" -q
run "3 guard suite 3.9" $PY 3.9 python -m pytest tools/guard/tests -o addopts= --rootdir "$W" -q
run "4 version" python3 "$W/tools/guard/guard.py" version
run "5 conformance python" python3 "$W/tools/guard/tests/conformance/conformance_runner.py" run --guard "python3 $W/tools/guard/guard.py"
run "6a rust build" sh "$W/tools/rs/build.sh" build
run "6b rust test" sh "$W/tools/rs/build.sh" test
run "6c rust cli:version" python3 "$W/tools/guard/tests/conformance/conformance_runner.py" run --guard "$W/tools/rs/bin/guard" --only cli:version
run "7 commit messages" python3 "$W/tools/commit_msg.py" --range "$BASE..HEAD"
echo; echo "== 8 tree"; git status --porcelain; git diff --name-only 8a16d0a..HEAD
