#!/usr/bin/env bash
# Probe (c): what the rustup proxy of the pinned image does with a toolchain that is not installed, only in a
# container: `cargo +1.99.0 --version`, and `cargo --version` in a folder whose rust-toolchain.toml names 1.99.0,
# each with the network on and with --network none. Usage: probe-c.sh <out file>
set -euo pipefail
IFS=$'\n\t'
trap 'echo "FAILED at line $LINENO" >&2' ERR

out=$1
image='rust:1.100.0-slim-bookworm@sha256:bb875b0f8ce726053e259034848c471840e96bfe591fd52556178ae9a05e6126'
: > "$out"
docker run --rm --network none "$image" sh -c 'rustup --version 2>&1; rustup toolchain list' >> "$out" 2>&1
for network in bridge none; do
    for form in plus file; do
        if [[ "$form" == plus ]]; then
            inner='cargo +1.99.0 --version'
        else
            inner='mkdir -p /tmp/p && printf "[toolchain]\nchannel = \"1.99.0\"\n" > /tmp/p/rust-toolchain.toml && cd /tmp/p && cargo --version'
        fi
        printf '\n=== network=%s form=%s: %s\n' "$network" "$form" "$inner" >> "$out"
        start=$(python3 -c 'import time; print(time.time())')
        set +e
        docker run --rm --network "$network" "$image" sh -c \
            "$inner; echo \"exit=\$?\"; echo 'toolchains after:'; rustup toolchain list" > "$out.part" 2>&1
        status=$?
        set -e
        # a download prints one progress line per refresh; keep the first and last lines of each run
        if [[ $(wc -l < "$out.part") -gt 40 ]]; then
            { head -n 20 "$out.part"; echo '[...]'; tail -n 15 "$out.part"; } >> "$out"
        else
            cat "$out.part" >> "$out"
        fi
        end=$(python3 -c 'import time; print(time.time())')
        printf 'docker exit=%s seconds=%.1f\n' "$status" "$(python3 -c "print($end - $start)")" >> "$out"
    done
done
cat "$out"
