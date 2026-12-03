#!/bin/sh
# Every earlier probe of item #109 at a new head, its answers compared with the run at the head before.
# usage: sh probes-compare.sh <evidence dir> <0.12.3 guard.py> <new guard.py> <new sha> <old sha> <old outputs dir> <out dir>
E="$1"; OLD="$2"; NEW="$3"; NS="$4"; OS="$5"; OD="$6"; OUT="$7"
for n in ref review review2 round-5 clone round-6 round-6b round-7 round-8 round-9 round-10 round-11; do
  mkdir -p "$OUT/scr-$n"
  python3 "$E/guard-probe-$n.py" "$OLD" "$NEW" "$OUT/scr-$n" > "$OUT/probe-$n-$NS.txt" 2>&1
  rc=$?
  if cmp -s "$OUT/probe-$n-$NS.txt" "$OD/probe-$n-$OS.txt"; then
    echo "guard-probe-$n.py: exit $rc, the same answers as at $OS"
  else
    echo "guard-probe-$n.py: exit $rc, differs at $OS:"
    diff "$OUT/probe-$n-$NS.txt" "$OD/probe-$n-$OS.txt" | cut -c1-200
  fi
done
