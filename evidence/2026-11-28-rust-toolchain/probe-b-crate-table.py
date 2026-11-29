"""Probe (b): name, version and licence of every vendored crate, and the files and bytes of vendor/.

Usage: python3 -I probe-b-crate-table.py <tools/rs>   (reads only; prints the table)
"""
import os
import re
import sys

rs = sys.argv[1]
vendor = os.path.join(rs, "vendor")
rows = []
total_files = total_bytes = 0
for name in sorted(os.listdir(vendor)):
    folder = os.path.join(vendor, name)
    files = size = 0
    for here, _dirs, names in os.walk(folder):
        for n in names:
            files += 1
            size += os.path.getsize(os.path.join(here, n))
    total_files += files
    total_bytes += size
    text = open(os.path.join(folder, "Cargo.toml"), encoding="utf-8").read()
    package = text.split("[package]", 1)[1].split("\n[", 1)[0]
    field = {}
    for key in ("name", "version", "license", "license-file"):
        m = re.search(rf'^{key} = "(.*)"$', package, re.MULTILINE)
        field[key] = m.group(1) if m else "-"
    build = "build.rs" if os.path.exists(os.path.join(folder, "build.rs")) else ""
    proc = "proc-macro" if re.search(r"^proc-macro = true$", text, re.MULTILINE) else ""
    rows.append((field["name"], field["version"], field["license"], field["license-file"], files, size,
                 " ".join(x for x in (build, proc) if x)))
print(f"{'crate':<16} {'version':<10} {'licence':<38} {'files':>5} {'bytes':>9}  notes")
for r in rows:
    lic = r[2] if r[3] == "-" else f"{r[2]} (file {r[3]})"
    print(f"{r[0]:<16} {r[1]:<10} {lic:<38} {r[4]:>5} {r[5]:>9}  {r[6]}")
print(f"\n{len(rows)} crates, {total_files} files, {total_bytes} bytes in vendor/")
