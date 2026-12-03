#!/bin/sh
# The 45-day replay of guard 0.12.3 against 0.13.0 in both boundaries (replay-pair.sh of
# docs/handover-2026-11-17/g090/orch, with the paths of this session). Read-only; numbers only (--no-text).
# usage: sh run.sh <old guard.py> <new guard.py> <out dir> [<days>]
R=$(dirname "$0")
OLD="$1"; NEW="$2"; OUT="$3"; DAYS="${4:-45}"
mkdir -p "$OUT"
for B in own client; do
  python3 -I "$R/replay.py" "$OLD" "$NEW" "$DAYS" --boundary $B --no-text --log "$OUT/$B.jsonl" > "$OUT/$B.log" 2> "$OUT/$B.err"
  echo "boundary $B: exit $? | stderr lines $(grep -c '' "$OUT/$B.err")"
  grep -E '^(transcripts|tool calls|weaker|stronger|crash)' "$OUT/$B.log"
done
