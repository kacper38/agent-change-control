#!/usr/bin/env bash
# Round 5, point 1: what cargo 1.100.0 of the pinned image does with tools/rs/.cargo/config beside the committed
# config.toml. A git archive of <commit> in <out>/checkout; cargo by its full path in a container, --network none.
# Cases: as committed; a `config` that sets build.target-dir; a `config` with a broken line.
# Usage: probe-cargo-config.sh <worktree> <commit> <out folder (new)>
set -euo pipefail
IFS=$'\n\t'
trap 'echo "FAILED at line $LINENO" >&2' ERR

worktree=$1
commit=$2
out=$3
image='rust:1.100.0-slim-bookworm@sha256:bb875b0f8ce726053e259034848c471840e96bfe591fd52556178ae9a05e6126'
[[ ! -e "$out" ]] || { echo "probe: $out exists; use a fresh folder" >&2; exit 2; }
mkdir -p "$out/checkout"
git -C "$worktree" archive --format=tar "$commit" | tar -C "$out/checkout" -xf -
cfg="$out/checkout/tools/rs/.cargo/config"
# shellcheck disable=SC2016  # the text runs in the container, whose shell expands it
inner='cargo=$(ls -d /usr/local/rustup/toolchains/1.100.0-*/bin)/cargo
echo "files in .cargo: $(ls -A .cargo | tr "\n" " ")"
"$cargo" metadata --format-version 1 > /tmp/meta.json 2> /tmp/meta.err; echo "cargo metadata exit=$?"
sed "s/^/  stderr: /" /tmp/meta.err
grep -o "\"target_directory\":\"[^\"]*\"" /tmp/meta.json || echo "  (no metadata printed)"
grep -o "\"source\":\"[^\"]*\"" /tmp/meta.json | sort | uniq -c | sed "s/^/  /" || true'
run_case() {
    printf '\n=== %s\n' "$1"
    docker run --rm --network none --user "$(id -u):$(id -g)" -e CARGO_HOME=/tmp/cargo-home \
        -v "$out/checkout:/src:ro" -w /src/tools/rs "$image" sh -c "$inner" 2>&1
}
{
    printf 'commit %s\n' "$(git -C "$worktree" rev-parse "$commit")"
    run_case "as committed: .cargo/config.toml only"
    printf '[build]\ntarget-dir = "from-config"\n' > "$cfg"
    run_case "a .cargo/config beside it, setting build.target-dir = \"from-config\""
    printf 'this line is not toml\n' > "$cfg"
    run_case "a .cargo/config beside it, holding a broken line"
} > "$out/probe.txt"
cat "$out/probe.txt"
