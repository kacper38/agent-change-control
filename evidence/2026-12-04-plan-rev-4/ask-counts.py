#!/usr/bin/env python3
"""ask-counts: why plan rev 4 has 96 `delete-guard` asks in section 1 and 98 in finding 4 (item #141, first review).

  python3 ask-counts.py DECISIONS.jsonl SINCE FIRST SECOND

DECISIONS.jsonl is the guard's decision log (on the owner's machine, ~/.claude/telemetry/decisions.jsonl; it holds
no command text and is not in this repository). For `delete-guard` and `guard-config` the script counts the asks in
the lines from SINCE up to FIRST, and again up to SECOND, the way `tools/telemetry/ledger.py` counts its
`ran X of Y`: Y is the number of asks in lines answered `ask` that carry a call id, one per session and call, and X
is how many of them have a `ran` line. Then it names the asks logged between the two times.

The times are UTC as the log writes them (2026-12-03T16:54:09Z) and are compared as text. For the plan: FIRST is
when the session's run of `ledger.py cost --days 30` returned, SINCE is 30 days before it, and SECOND is when the
session's own join of the log with the transcripts returned. Read-only; standard library only.
Exit codes: 0; 1 when a line of the log is not JSON (the counts may then be short); 2 usage.
"""
import json
import pathlib
import sys

RULES = ("delete-guard", "guard-config")


def main(argv: list) -> int:
    if len(argv) != 4:
        sys.stderr.write(__doc__)
        return 2
    since, first, second = argv[1:]
    rows, not_json = [], 0
    for line in pathlib.Path(argv[0]).read_bytes().split(b"\n"):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        if not isinstance(row, dict):
            not_json += 1
        elif isinstance(row.get("rules"), dict) and since <= str(row.get("ts") or "") <= second:
            rows.append(row)
    print(f"ask-counts: lines of the decision log from {since}")
    for rule in RULES:
        for until in (first, second):
            asks = [r for r in rows if r["ts"] <= until and r["rules"].get(rule) == "ask"]
            markable = {(r.get("session"), r["call"]) for r in asks if r.get("verdict") == "ask" and r.get("call")}
            ran = {(r.get("session"), r.get("call")) for r in rows
                   if r["ts"] <= until and r.get("verdict") == "ran" and rule in r["rules"]}
            print(f"{rule}, up to {until}: {len(asks)} asks; {len(markable)} of them in a line answered `ask` "
                  f"with a call id; {len(markable & ran)} of those ran")
        between = [r["ts"] for r in rows if first < r["ts"] <= second and r["rules"].get(rule) == "ask"]
        print(f"{rule}, asks logged after {first} and up to {second}: {len(between)}"
              f"{' (' + ', '.join(between) + ')' if between else ''}")
    print(f"lines that are not JSON: {not_json}")
    return 1 if not_json else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
