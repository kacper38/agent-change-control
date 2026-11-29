#!/usr/bin/env bash
# The checks of item #118 at one commit, in a fresh clone, so that only committed files count: ruff, actionlint,
# the collected counts of one full run against the two halves the CI jobs run, and the two halves themselves on
# Python 3.9 and 3.13, as the jobs `test` and `conformance` call pytest. Offline: uv from its cache, nothing installed.
# usage: checks.sh <repository> <commit> <empty folder for the clone>
#   bash checks.sh /path/to/agent-change-control 6db3813 /tmp/x/clone > checks-6db3813.txt
set -euo pipefail
[ $# -eq 3 ] || { echo "usage: checks.sh <repository> <commit> <empty folder for the clone>" >&2; exit 2; }
repo=$1 commit=$2 clone=$3
[ ! -e "$clone" ] || { echo "$clone exists; give a folder that does not" >&2; exit 2; }
script_sha=$(shasum -a 256 "$0" | cut -d' ' -f1)
git clone -q --no-hardlinks "$repo" "$clone"
cd "$clone"
git checkout -q --detach "$commit"
export PYTHONDONTWRITEBYTECODE=1
CONF=tools/guard/tests/conformance
run() { uv run --offline --no-project --python "$1" --with pytest --with ruff "${@:2}"; }
collected() { run "$1" python -m pytest -p no:cacheprovider --collect-only "${@:2}" 2>&1 | grep -E 'collected' | tail -1; }

echo "checks.sh sha256 $script_sha"
echo "head $(git rev-parse HEAD) ($(git log -1 --format=%s))"
echo "clean: $([ -z "$(git status --porcelain)" ] && echo yes || echo no)"
echo "uname $(uname -sm)"
echo
echo "== ruff (Python 3.13)"
run 3.13 ruff --version
run 3.13 ruff check tools
echo
echo "== actionlint"
actionlint -version | head -1
actionlint .github/workflows/ci.yml && echo "no finding"
for v in 3.9 3.13; do
  echo
  echo "== Python $v: $(run "$v" python -c 'import sys, pytest; print(sys.version.split()[0], "pytest", pytest.__version__)')"
  echo "collected, one full run:           $(collected "$v")"
  echo "collected, test (--ignore=$CONF): $(collected "$v" --ignore="$CONF")"
  echo "collected, conformance ($CONF):   $(collected "$v" "$CONF")"
  echo "run, test job's call:        $(run "$v" python -m pytest -p no:cacheprovider --ignore="$CONF" 2>&1 | tail -1)"
  echo "run, conformance job's call: $(run "$v" python -m pytest -p no:cacheprovider "$CONF" 2>&1 | tail -1)"
done
