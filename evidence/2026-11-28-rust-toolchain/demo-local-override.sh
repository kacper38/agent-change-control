#!/usr/bin/env bash
# Round 5, point 2: run the two guard tests of tools/rs/tests/test_build_sh.py in a checkout whose untracked
# .claude/guard.local.json switches delete-guard off, as the owner's main checkout does. A git archive of <commit>
# in <out>, `git init` there (the guard honours rules_off only beside .git), then pytest offline.
# Usage: demo-local-override.sh <worktree> <commit> <out folder (new)>
set -euo pipefail
IFS=$'\n\t'
trap 'echo "FAILED at line $LINENO" >&2' ERR

worktree=$1
commit=$2
out=$3
[[ ! -e "$out" ]] || { echo "demo: $out exists; use a fresh folder" >&2; exit 2; }
mkdir -p "$out"
git -C "$worktree" archive --format=tar "$commit" | tar -C "$out" -xf -
git init -q "$out"
printf '{"rules_off": ["delete-guard"]}\n' > "$out/.claude/guard.local.json"
{
    printf 'commit %s, with %s holding: %s\n' "$(git -C "$worktree" rev-parse "$commit")" \
        ".claude/guard.local.json" "$(cat "$out/.claude/guard.local.json")"
    trap - ERR
    set +e
    uv run --offline --no-project --with pytest --python 3.13 python -m pytest -o addopts= -p no:cacheprovider \
        --rootdir "$out" "$out/tools/rs/tests/test_build_sh.py" -k "the_guard_is_silent or the_guard_asks" -q -rf 2>&1 | tail -n 8
    printf 'pytest exit=%s\n' "${PIPESTATUS[0]}"
    set -e
} > "$out.txt"
cat "$out.txt"
