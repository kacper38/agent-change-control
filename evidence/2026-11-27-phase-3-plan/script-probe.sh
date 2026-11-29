#!/bin/sh
# Does `host-install` read the text of a script? Asked of the guard of a checkout for the review of the Phase 3 plan at
# its merge (2026-11-29). The event's folder is a repository of its own with the checkout's committed guard.json and
# three files whose text holds an install: a script x.sh (`cargo install ripgrep` and `rustup toolchain install
# nightly`), a Makefile whose target `build` runs `cargo install ripgrep`, and a tools/rs/build.sh with that line.
# The guard is then asked about calls of each file and about the two lines by themselves. Nothing the lines name is
# run. The guard is asked by evidence/2026-11-28-rust-toolchain/guard-probe.py of the same checkout.
# usage: sh script-probe.sh <checkout> <scratch folder (new)>
# What it prints is script-probe-<head>.txt beside it. The first output, script-probe-785371f.txt, is of this script
# as of commit e87b408, where the folder held x.sh only: its rows for make and tools/rs/build.sh show nothing.
set -eu
[ "$#" -eq 2 ] || { echo "usage: script-probe.sh <checkout> <scratch folder (new)>" >&2; exit 2; }
[ ! -e "$2" ] || { echo "$2 exists; use a fresh folder" >&2; exit 2; }
W=$(cd "$1" && pwd -P)
mkdir -p "$2/repo/.claude" "$2/repo/tools/rs"
OUT=$(cd "$2" && pwd -P)
git init -q -b feat/x "$OUT/repo"
cp "$W/.claude/guard.json" "$OUT/repo/.claude/guard.json"
printf '%s\n' '#!/bin/sh' 'cargo install ripgrep' 'rustup toolchain install nightly' > "$OUT/repo/x.sh"
printf 'build:\n\tcargo install ripgrep\n' > "$OUT/repo/Makefile"
printf '%s\n' '#!/bin/sh' 'cargo install ripgrep' > "$OUT/repo/tools/rs/build.sh"
printf '%s\n' 'sh x.sh' './x.sh' 'bash ./x.sh build' 'make build' 'sh tools/rs/build.sh build' \
    'tools/rs/build.sh build' 'cargo install ripgrep' 'rustup toolchain install nightly' > "$OUT/commands.txt"
echo "head $(git -C "$W" rev-parse HEAD), guard $(python3 -B "$W/tools/guard/guard.py" version)"
echo "last commit of tools/guard/guard.py $(git -C "$W" log -1 --format=%h -- tools/guard/guard.py)"
echo "sha256 of this script $(shasum -a 256 "$0" | cut -d ' ' -f 1)"
for f in x.sh Makefile tools/rs/build.sh; do
    echo "$f in the event's folder:"
    sed 's/^/    /' "$OUT/repo/$f"
done
echo "the guard's answers (verdict, exit code, command, reason):"
env -u CLAUDE_CODE_REMOTE -u KZ_HOST_INSTALL -u KZ_RULES_OFF -u KZ_BOUNDARY PYTHONDONTWRITEBYTECODE=1 \
    python3 -B "$W/evidence/2026-11-28-rust-toolchain/guard-probe.py" "$W" "$OUT/repo" "$OUT/telemetry" \
    "$OUT/commands.txt"
