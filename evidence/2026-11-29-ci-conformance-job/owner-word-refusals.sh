#!/usr/bin/env bash
# Runs owner-word-export.py on rows of a session's transcript and prints, for each, its exit code and its first line
# of output or refusal, so the refusal of rows the harness writes as the user's has a recorded run (fifth review's
# MINOR on the script, sixth review of item #118). Read-only; the transcript stays on the owner's machine.
# usage: owner-word-refusals.sh <transcript.jsonl> <row>...
#   bash owner-word-refusals.sh <transcript.jsonl> 1179 614 1157 1 > owner-word-refusals.txt
set -uo pipefail
[ $# -ge 2 ] || { echo "usage: owner-word-refusals.sh <transcript.jsonl> <row>..." >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
transcript=$1
shift
echo "owner-word-refusals.sh sha256 $(shasum -a 256 "$0" | cut -d' ' -f1)"
echo "owner-word-export.py sha256 $(shasum -a 256 "$here/owner-word-export.py" | cut -d' ' -f1)"
echo "transcript $(basename "$transcript")"
for row in "$@"; do
  marks=$(sed -n "${row}p" "$transcript" | python3 -I -c 'import json, sys
r = json.loads(sys.stdin.read())
print("type=%s userType=%s isMeta=%s isCompactSummary=%s" % (r.get("type"), r.get("userType"), r.get("isMeta"),
      r.get("isCompactSummary")))')
  out=$(python3 -I "$here/owner-word-export.py" "$transcript" "$row" 2>&1)
  code=$?
  echo
  echo "row $row ($marks): exit $code"
  if [ $code -eq 0 ]; then
    printf '%s\n' "$out" | grep -E '^(Typed|Text):'
  else
    printf '%s\n' "$out" | head -1
  fi
done
