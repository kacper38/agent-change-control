#!/bin/sh
# The done evidence of part 1 of item #119 (the Rust workspace, its vendored crates, build.sh), run again by the
# orchestrating session. usage: done-evidence-1.sh <worktree> <scratch folder for this run (new)> <probe-a.sh>
# BOX is a local image, in no registry: `bin/box build` tags an image with the commit it was built at, here
# d995e6a. Step x takes python3, pytest and git from it.
# Every line prints its exit code; the script goes on after a failure and exits 1 when any line failed.
set -u
W=$1
OUT=$2
PROBE_A=$3
[ ! -e "$OUT" ] || { echo "$OUT exists; use a fresh folder" >&2; exit 2; }
mkdir -p "$OUT"
BOX=agent-box:d995e6a896091b85e7d9b68e746a5bce442443e1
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
step 1-ruff ruff check "$W/tools"
step 3-rs-py39 py 3.9 "$W/tools/rs"
step 4a-host-build sh "$W/tools/rs/build.sh" build
step 4b-host-test sh "$W/tools/rs/build.sh" test
step 4c-host-clippy sh "$W/tools/rs/build.sh" clippy
step 4d-host-fmt sh "$W/tools/rs/build.sh" fmt
step 5-container-no-network bash "$PROBE_A" "$W" "$OUT/probe-a"
step 6-vendor-check sh "$W/tools/rs/vendor.sh" check
step 7-conformance-version python3 "$W/tools/guard/tests/conformance/conformance_runner.py" run \
    --guard "$W/tools/rs/bin/guard" --only cli:version
step 8-latest-tag in_w python3 tools/scan/latest_tag.py scan
step 9a-git-status sh -c "git -C '$W' status --porcelain | grep -v -E '^\?\? (result\.json|evidence/2026-11-28-rust-toolchain/)\$' | wc -l | tr -d ' ' | grep -qx 0"
step 9b-git-paths sh -c "git -C '$W' diff --name-only 5a20e6d..HEAD | grep -v -E '^(tools/rs/|\.gitignore\$|\.gitattributes\$|pyproject\.toml\$)' | wc -l | tr -d ' ' | grep -qx 0"
# beyond the brief: the Python tests of tools/rs on Linux, which the worker could not run (a local box image, no network)
# In the recorded run (done-evidence-1-c877a38.txt) this step failed, 2 of 30 tests: <worktree> was a git worktree,
# whose .git file names a folder that is not in the mount, so the two tests that call `git ls-files` got exit 128
# from git. A fault of this step's set-up and of no test: done-evidence-final.sh mounts a clone (its step 11b).
step x-rs-py-linux docker run --rm --network none -v "$W:/w:ro" -w /tmp --entrypoint python3 "$BOX" \
    -m pytest -o addopts= -p no:cacheprovider --rootdir /w /w/tools/rs -q
step 2-suite-py313 py 3.13 "$W/tools"
echo "any line failed: $failed"
exit "$failed"
