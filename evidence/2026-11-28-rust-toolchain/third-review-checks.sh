#!/bin/sh
# The runs behind the answers to the third review of item #119, by the orchestrating session. Run from a clone of the
# branch, it reads committed files only:
#   sh <clone>/evidence/2026-11-28-rust-toolchain/third-review-checks.sh <clone> <scratch folder for this run (new)>
# What it prints is third-review-checks-<head>.txt beside it.
# (1) the tests the whole suite skips, with -rs, on Python 3.13 and on 3.9; the rows of tools/tests/test_agents.py at
#     the head and at OLD, the head whose suite run counted nine skips;
# (2) what the guard answers to installer lines in a box and on the host (guard-probe-box.py, beside this file);
# (3) which cargo programs the box image holds;
# (4) `git ls-files` in a mounted git worktree and in a mounted clone: why the first Linux run of the tools/rs tests
#     (done-evidence-1-c877a38.txt, its log in done-evidence-1-c877a38-x-rs-py-linux.txt) failed two tests.
# BOX is a local image, in no registry: `bin/box build` tags an image with the commit it was built at, here d995e6a.
# Every part prints its exit code; the script goes on after a failure and exits 1 when a part did not end as expected.
set -u
[ "$#" -eq 2 ] || { echo "usage: third-review-checks.sh <clone> <scratch folder for this run (new)>" >&2; exit 2; }
[ ! -e "$2" ] || { echo "$2 exists; use a fresh folder" >&2; exit 2; }
W=$(cd "$1" && pwd -P) || exit 2
mkdir -p "$2" || exit 2
OUT=$(cd "$2" && pwd -P) || exit 2
HERE=$(cd "$(dirname "$0")" && pwd -P) || exit 2
BOX=agent-box:d995e6a896091b85e7d9b68e746a5bce442443e1
OLD=8f1b9d1
export PYTHONDONTWRITEBYTECODE=1
failed=0

cut_paths() { sed -e "s#$OUT#<scratch>#g" -e "s#$W#<clone>#g" -e "s#$HOME#<home>#g"; }
expect() {  # <what> <exit code> <expected exit code>
    [ "$2" -eq "$3" ] || failed=1
    echo "$1: exit $2 (expected $3)"
}
pytest_in() {  # <folder> <python version> <pytest arguments...>
    folder=$1
    version=$2
    shift 2
    (cd "$folder" && uv run --offline --no-project --with pytest --python "$version" python -m pytest -o addopts= \
        -p no:cacheprovider --rootdir "$folder" "$@")
}

echo "head $(git -C "$W" rev-parse HEAD)"
echo "clean: $([ -z "$(git -C "$W" status --porcelain)" ] && echo yes || echo no)"
echo "last commit of tools/ $(git -C "$W" log -1 --format=%h -- tools), of agents/ $(git -C "$W" log -1 --format=%h -- agents)"
echo "sha256 of this script $(shasum -a 256 "$0" | cut -d ' ' -f 1)"
git -C "$W" merge-base --is-ancestor "$OLD" HEAD
expect "$OLD is an ancestor of the head" $? 0

echo
echo "== (1) the skipped tests of the whole suite"
for version in 3.13 3.9; do
    pytest_in "$W" "$version" -rs tools > "$OUT/suite-py$version.txt" 2>&1
    expect "the whole suite on Python $version with -rs" $? 0
    grep -E '^(SKIPPED|FAILED|ERROR)' "$OUT/suite-py$version.txt" | cut_paths
    tail -n 1 "$OUT/suite-py$version.txt"
done
mkdir "$OUT/at-$OLD"
git -C "$W" archive "$OLD" agents tools/tests/test_agents.py | tar -x -C "$OUT/at-$OLD"
expect "an archive of agents/ and tools/tests/test_agents.py at $OLD" $? 0
for where in head "$OLD"; do
    [ "$where" = head ] && folder=$W || folder=$OUT/at-$OLD
    pytest_in "$folder" 3.13 -v tools/tests/test_agents.py > "$OUT/agents-$where.txt" 2>&1
    expect "tools/tests/test_agents.py at $where, each row" $? 0
    grep -E 'SKIPPED|FAILED|ERROR|rust-engineer' "$OUT/agents-$where.txt" | sed -E 's/ +\[ *[0-9]+%\]$//' | cut_paths
    tail -n 1 "$OUT/agents-$where.txt"
done

echo
echo "== (2) the guard's answers in a box and on the host"
python3 -B "$HERE/guard-probe-box.py" "$W" "$HERE/guard-probe-box-commands.txt" "$OUT/guard-probe-box" \
    > "$OUT/guard-probe-box.txt" 2>&1
code=$?
cut_paths < "$OUT/guard-probe-box.txt"
expect "guard-probe-box.py" "$code" 0

echo
echo "== (3) the cargo programs in $BOX"
docker run --rm --network none --entrypoint sh "$BOX" -c 'for p in cargo rustc rustup cargo-quickinstall \
    cargo-binstall cargo-install-update; do printf "%s: " "$p"; command -v "$p" || echo "not found"; done'
expect "the image's answer" $? 0

echo
echo "== (4) git ls-files in a mounted worktree and in a mounted clone ($BOX, no network)"
git -C "$W" worktree add -q --detach "$OUT/worktree" HEAD
expect "a git worktree of the clone under <scratch>/worktree" $? 0
echo ".git of that worktree: $(cut_paths < "$OUT/worktree/.git")"
for where in worktree clone; do
    [ "$where" = clone ] && folder=$W || folder=$OUT/worktree
    docker run --rm --network none -v "$folder:/w:ro" -w /tmp \
        -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e 'GIT_CONFIG_VALUE_0=*' \
        --entrypoint git "$BOX" -C /w ls-files -- tools/rs/toolchain > "$OUT/ls-files-$where.txt" 2>&1
    code=$?
    cut_paths < "$OUT/ls-files-$where.txt"
    [ "$where" = clone ] && want=0 || want=128
    expect "git -C /w ls-files with the $where mounted at /w" "$code" "$want"
done

echo
echo "a part did not end as expected: $failed"
exit "$failed"
