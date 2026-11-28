#!/bin/sh
# The done evidence of the brief for item #116, re-run by the orchestrating session at the worker's final head.
# usage: sh done-evidence-116.sh <worktree> <output file>
W=$1
OUT=$2
: > "$OUT"
run() {
  name=$1
  shift
  start=$(date +%s)
  "$@" > "$OUT.$name.txt" 2>&1
  code=$?
  echo "$name: exit $code, $(( $(date +%s) - start )) s | $(tail -1 "$OUT.$name.txt" | cut -c1-110)" >> "$OUT"
}
echo "head $(git -C "$W" rev-parse HEAD)" >> "$OUT"
run suite313 uv run --offline --no-project --with pytest --python 3.13 python -m pytest -o addopts= --rootdir "$W" "$W/tools/guard/tests"
run conf39 uv run --offline --no-project --with pytest --python 3.9 python -m pytest -o addopts= --rootdir "$W" "$W/tools/guard/tests/conformance"
run runner python3 "$W/tools/guard/tests/conformance/conformance_runner.py" run --guard "python3 $W/tools/guard/guard.py"
run ruff ruff check "$W/tools"
run untouched git -C "$W" status --short tools/guard/guard.py tools/guard/tests/fixtures
echo "head after $(git -C "$W" rev-parse HEAD)" >> "$OUT"
cat "$OUT"
