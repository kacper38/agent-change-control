#!/bin/sh
# The done evidence of item #119, both parts in one run, by the orchestrating session at the workers' last head.
# <worktree> may be a clone of the branch at that head: then the run reads committed files only.
# usage: done-evidence-final.sh <worktree> <scratch folder for this run (new)> <probe-a.sh> <guard-probe.sh>
#        <guard-probe.py> <guard-probe-commands.txt>   (the last four: the paths of the files beside this one)
# BOX is a local image, in no registry: `bin/box build` tags an image with the commit it was built at, here
# d995e6a. Step 11b takes python3, pytest and git from it.
# Every line prints its exit code; the script goes on after a failure and exits 1 when any line failed.
set -u
W=$1
OUT=$2
PROBE_A=$3
GUARD_PROBE_SH=$4
PROBE_GUARD=$5
COMMANDS=$6
[ ! -e "$OUT" ] || { echo "$OUT exists; use a fresh folder" >&2; exit 2; }
mkdir -p "$OUT"
BOX=agent-box:d995e6a896091b85e7d9b68e746a5bce442443e1
BASE=5a20e6d
RUNNER="$W/tools/guard/tests/conformance/conformance_runner.py"
failed=0
step() {
    name=$1
    shift
    start=$(date +%s)
    "$@" > "$OUT/$name.txt" 2>&1
    code=$?
    [ "$code" -eq 0 ] || failed=1
    printf '%s: exit %s, %ss | %s\n' "$name" "$code" "$(($(date +%s) - start))" "$(tail -n 1 "$OUT/$name.txt" | cut -c 1-110)"
}
py() {
    version=$1
    shift
    uv run --offline --no-project --with pytest --python "$version" python -m pytest -o addopts= --rootdir "$W" "$@"
}
in_w() { (cd "$W" && "$@"); }

echo "head $(git -C "$W" rev-parse HEAD)"
step 01-ruff ruff check "$W/tools"
step 02-guard-version sh -c "python3 '$W/tools/guard/guard.py' version | grep -x 0.12.3"
step 03a-host-build sh "$W/tools/rs/build.sh" build
step 03b-host-test sh "$W/tools/rs/build.sh" test
step 03c-host-clippy sh "$W/tools/rs/build.sh" clippy
step 03d-host-fmt sh "$W/tools/rs/build.sh" fmt
step 03e-program sh -c "'$W/tools/rs/bin/guard' version && '$W/tools/rs/bin/guard' build"
step 04-container-no-network bash "$PROBE_A" "$W" "$OUT/probe-a"
step 05-vendor-check sh "$W/tools/rs/vendor.sh" check
step 06-conformance-rust-version python3 "$RUNNER" run --guard "$W/tools/rs/bin/guard" --only cli:version
step 07-latest-tag in_w python3 tools/scan/latest_tag.py scan
step 08-modes sh -c "git -C '$W' ls-files -s tools/rs/build.sh tools/rs/vendor.sh | tee /dev/stderr | grep -c '^100755 ' | grep -qx 2"
step 08b-tampering in_w bash tools/testguard/check-test-tampering.sh
step 08c-commit-msg in_w python3 tools/commit_msg.py --range "$BASE..HEAD"
step 09a-git-status sh -c "git -C '$W' status --porcelain | grep -v -E '^\?\? (result\.json|evidence/2026-11-28-rust-toolchain/)\$' | wc -l | tr -d ' ' | grep -qx 0"
step 09b-git-paths sh -c "git -C '$W' diff --name-only $BASE..HEAD | grep -v -E '^(tools/rs/|tools/guard/guard\.py\$|tools/guard/tests/|\.gitignore\$|\.gitattributes\$|pyproject\.toml\$|README\.md\$|DECISIONS\.md\$|docs/SYSTEM\.md\$|docs/RULES\.md\$|agents/rust-engineer\.md\$)' | wc -l | tr -d ' ' | grep -qx 0"
# the guard of this checkout, asked with the event's folder in the worktree (no local override there), and as a
# cloud session
step 10-guard-probe sh "$GUARD_PROBE_SH" "$W" "$PROBE_GUARD" "$COMMANDS" "$OUT/guard-probe"
# beyond the briefs: the Python tests of tools/rs on Linux, in a clone (a mounted worktree has no git folder of its own)
step 11a-clone sh -c "git clone -q --no-hardlinks '$W' '$OUT/clone' && git -C '$OUT/clone' rev-parse HEAD"
step 11b-rs-py-linux docker run --rm --network none -v "$OUT/clone:/w:ro" -w /tmp \
    -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e 'GIT_CONFIG_VALUE_0=*' \
    --entrypoint python3 "$BOX" -m pytest -o addopts= -p no:cacheprovider --rootdir /w /w/tools/rs -q
step 12-conformance-python python3 "$RUNNER" run --guard "python3 $W/tools/guard/guard.py"
step 13-suite-py39 py 3.9 "$W/tools"
step 14-suite-py313 py 3.13 "$W/tools"
echo "any line failed: $failed"
exit "$failed"
