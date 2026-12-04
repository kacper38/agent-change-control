#!/usr/bin/env python3
"""ask-counts: why plan rev 4 has 96 `delete-guard` asks in section 1 and 98 in finding 4 (item #141, first review).

  python3 ask-counts.py DECISIONS.jsonl SINCE FIRST SECOND

DECISIONS.jsonl is the guard's decision log (on the owner's machine, ~/.claude/telemetry/decisions.jsonl; it holds
no command text and is not in this repository). For `delete-guard` and `guard-config` the script counts the asks in
the lines from SINCE up to FIRST, and again up to SECOND, the way `load_decisions` in `tools/telemetry/ledger.py`
counts its `ran X of Y`: Y is the number of asks in lines answered `ask` that carry a call id, one per session and
call, and X is how many of them have a `ran` line. As there, a `ran` line is not an ask, a line of an older guard
that lists its rules by name (or none) gives each name the line's verdict, and a line whose time does not read as
2026-12-03T16:54:09Z is left out. Then it names the asks logged between the two times.

The times are UTC as the log writes them (2026-12-03T16:54:09Z) and are compared as text. For the plan: FIRST is
when the session's run of `ledger.py cost --days 30` returned, SINCE is 30 days before it, and SECOND is when the
session's own join of the log with the transcripts returned. Read-only; standard library only. The output names
the run time, the sha256 of this script and of the log as read, and counts the lines it does not read.
Exit codes: 0; 1 when a line of the log is not JSON, or has no time in that form (the counts may then be short); 2
usage.
"""
import datetime
import hashlib
import json
import pathlib
import sys

RULES = ("delete-guard", "guard-config")


def main(argv: list) -> int:
    if len(argv) != 4:
        sys.stderr.write(__doc__)
        return 2
    since, first, second = argv[1:]
    path = pathlib.Path(argv[0])
    data = path.read_bytes()
    rows, lines, not_json, no_time, no_rules = [], 0, 0, 0, 0
    for line in data.split(b"\n"):
        if not line.strip():
            continue
        lines += 1
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        if not isinstance(row, dict):
            not_json += 1
            continue
        try:  # the time as ledger.py reads it; ledger.py leaves out a line whose time does not read
            datetime.datetime.strptime(row.get("ts", ""), "%Y-%m-%dT%H:%M:%SZ")
        except (TypeError, ValueError):
            no_time += 1
            continue
        if not isinstance(row.get("rules"), dict):  # an older guard's list of rule names, or none, read as in ledger.py
            no_rules += 1
            row["rules"] = {name: row.get("verdict", "ask") for name in row.get("rules") or ["?"]}
        if since <= row["ts"] <= second:
            rows.append(row)
    asked = [r for r in rows if r.get("verdict") != "ran"]  # as in ledger.py, a `ran` line is not an ask
    print(f"ask-counts, run {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"this script: sha256 {hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest()}")
    print(f"log: {path.name}, {lines} lines, {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}")
    print(f"ask-counts: lines of the decision log from {since}")
    for rule in RULES:
        for until in (first, second):
            asks = [r for r in asked if r["ts"] <= until and r["rules"].get(rule) == "ask"]
            markable = {(r.get("session"), r["call"]) for r in asks if r.get("verdict") == "ask" and r.get("call")}
            ran = {(r.get("session"), r.get("call")) for r in rows
                   if r["ts"] <= until and r.get("verdict") == "ran" and rule in r["rules"]}
            print(f"{rule}, up to {until}: {len(asks)} asks; {len(markable)} of them in a line answered `ask` "
                  f"with a call id; {len(markable & ran)} of those ran")
        between = [r["ts"] for r in asked if first < r["ts"] <= second and r["rules"].get(rule) == "ask"]
        print(f"{rule}, asks logged after {first} and up to {second}: {len(between)}"
              f"{' (' + ', '.join(between) + ')' if between else ''}")
    print(f"lines that are not JSON: {not_json}")
    print(f"lines without a time in that form, left out: {no_time}")
    print(f"lines with rules as a list of names or none, read as ledger.py reads them: {no_rules}")
    return 1 if not_json or no_time else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
