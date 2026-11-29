#!/bin/sh
# What the guard of a checkout answers to Rust calls, asked by the orchestrating session of item #119: on the host
# with the event's folder in that checkout (so no local override of another checkout is read), and as a cloud
# session under both modes of host_install.
# usage: guard-probe.sh <checkout> <guard-probe.py> <guard-probe-commands.txt> <scratch (new)>
set -eu
W=$1
PROBE=$2
COMMANDS=$3
OUT=$4
[ ! -e "$OUT" ] || { echo "$OUT exists; use a fresh folder" >&2; exit 2; }
mkdir -p "$OUT"
printf 'cargo build\ncargo install ripgrep\n' > "$OUT/cloud-commands.txt"
echo "head $(git -C "$W" rev-parse HEAD), guard $(python3 "$W/tools/guard/guard.py" version)"
echo "== host, the event's folder in the checkout, host_install at its default (auto)"
env -u CLAUDE_CODE_REMOTE -u KZ_HOST_INSTALL -u KZ_RULES_OFF python3 "$PROBE" "$W" "$W" "$OUT/host" "$COMMANDS"
for mode in auto ask; do
    echo "== cloud session (CLAUDE_CODE_REMOTE=true), host_install $mode"
    env -u KZ_RULES_OFF CLAUDE_CODE_REMOTE=true KZ_HOST_INSTALL="$mode" \
        python3 "$PROBE" "$W" "$W" "$OUT/cloud-$mode" "$OUT/cloud-commands.txt"
    echo "   decision log: $(cut -c 1-400 "$OUT/cloud-$mode"/*.jsonl | grep -o '"rules": {[^}]*}' | sort | uniq -c | tr '\n' ' ')"
done
