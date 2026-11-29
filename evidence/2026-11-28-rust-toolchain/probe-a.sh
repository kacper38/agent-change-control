#!/usr/bin/env bash
# Probe (a): from a checkout of committed files only (git archive of HEAD), in a container of the pinned image with
# --network none: build.sh build, then build.sh test. Usage: probe-a.sh <worktree> <out folder (new)>
set -euo pipefail
IFS=$'\n\t'
trap 'echo "FAILED at line $LINENO" >&2' ERR

worktree=$1
out=$2
image='rust:1.100.0-slim-bookworm@sha256:bb875b0f8ce726053e259034848c471840e96bfe591fd52556178ae9a05e6126'
[[ ! -e "$out" ]] || { echo "probe-a: $out exists; use a fresh folder" >&2; exit 2; }
mkdir -p "$out/checkout"
head=$(git -C "$worktree" rev-parse HEAD)
git -C "$worktree" archive --format=tar "$head" | tar -C "$out/checkout" -xf -
{
    printf 'head %s\n' "$head"
    printf 'files in the checkout: %s (no .git: %s)\n' "$(find "$out/checkout" -type f | wc -l | tr -d ' ')" \
        "$([[ -e "$out/checkout/.git" ]] && echo no || echo yes)"
} > "$out/report.txt"
for verb in build test; do
    set +e
    docker run --rm --network none --user "$(id -u):$(id -g)" -v "$out/checkout:/src" -w /src "$image" \
        sh -c 'cat /proc/net/dev | tail -n +3 | cut -d: -f1 | tr -d " " | tr "\n" " "; echo "(network interfaces)"; '"sh tools/rs/build.sh $verb" \
        > "$out/$verb.txt" 2>&1
    status=$?
    set -e
    printf 'container: sh tools/rs/build.sh %s --network none exit=%s\n' "$verb" "$status" >> "$out/report.txt"
done
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$out/checkout:/src" -w /src "$image" \
    tools/rs/bin/guard build >> "$out/report.txt" 2>&1
cat "$out/report.txt"
