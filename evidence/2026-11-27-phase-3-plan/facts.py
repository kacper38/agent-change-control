#!/usr/bin/env python3
"""Read-only facts for the Phase 3 plan (docs/PLAN-2026-11-phase-3.md, item #114).

  python3 evidence/2026-11-27-phase-3-plan/facts.py <checkout> > facts-<date>.txt

Standard library only. It writes nothing into the checkout: no bytecode, the guard's telemetry and Claude folder
are pointed at a temporary folder, and the working directory is that folder. Every environment name that starts
with KZ_, CLAUDE_, GH_ or GITHUB_ is cleared first, for the guard loaded here and for every program it times; the
names cleared are printed, their values never. It prints, for the checkout given:
  0. its own sha256, the head, the last commit of each folder the figures read and whether that folder is clean;
  1. Python lines per tool, tests apart;
  2. which test files start the command line and which load a module in-process (a text search, not a parse);
  3. the fixture corpus by harness and verdict;
  4. every pattern the guard compiles, at import and while each rule judges each fixture event, and what each
     pattern uses that the Rust `regex` crate lacks or reads differently; each exception a rule raises on a
     fixture event is counted by rule and type, since a rule that stops early may leave patterns uncompiled;
  5. the hook's time against interpreter start (medians of 30 runs), with the machine and its load; it stops
     when a timed program does not give its expected answer.
Gate G0 of the plan runs it again after Phase 2 and compares (2026-12-03).
"""
import ast
import collections
import hashlib
import importlib.util
import json
import os
import pathlib
import platform
import re
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True  # the guard is loaded from the checkout: no __pycache__ there

try:  # Python 3.11 and later
    import re._parser as sre_parse
except ImportError:  # Python 3.9 and 3.10
    import sre_parse

W = pathlib.Path(sys.argv[1]).resolve()
G = W / "tools" / "guard"
FIX = G / "tests" / "fixtures"


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], capture_output=True, text=True, check=True).stdout.strip()


print("python", sys.version.split()[0], sys.executable.replace(os.path.expanduser("~"), "~", 1))
print("facts.py sha256", hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest())
print("head", git("rev-parse", "HEAD"))
print("guard.py last changed in", git("log", "-1", "--format=%H", "--", "tools/guard/guard.py"))
for folder in ("tools", "tools/guard"):
    dirty = git("status", "--porcelain", "--untracked-files=all", "--", folder)
    print(f"folder {folder}: last commit {git('log', '-1', '--format=%H', '--', folder)},",
          "clean" if not dirty else f"NOT CLEAN, {len(dirty.splitlines())} paths")


def lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return sum(1 for _ in fh)
    except OSError:
        return 0


# ---- 1. sizes
per_tool = collections.Counter()
tests = collections.Counter()
test_files = []
for p in sorted((W / "tools").rglob("*.py")):
    parts = p.relative_to(W).parts
    tool = parts[1] if len(parts) > 2 else "(top)"
    if "tests" in parts:
        tests[tool] += lines(p)
        if p.name.startswith("test_"):
            test_files.append(p)
    else:
        per_tool[tool] += lines(p)
print("\n== non-test python lines per tool:", dict(per_tool), "total", sum(per_tool.values()))
print("== test python lines per tool:", dict(tests), "total", sum(tests.values()))

# ---- 2. test files: who starts the command line, who loads in-process (a text search)
IN_PROCESS = re.compile(r"spec_from_file_location|importlib|\bguard\b\s*[,)]")
kinds = collections.Counter()
guard_kinds = collections.Counter()
for p in test_files:
    text = p.read_text(encoding="utf-8", errors="replace")
    spawns, loads = "subprocess" in text, bool(IN_PROCESS.search(text))
    kind = "both" if spawns and loads else "spawn" if spawns else "in-process" if loads else "neither"
    kinds[kind] += 1
    if "guard" in p.parts:
        guard_kinds[kind] += 1
print(f"\n== test files: {len(test_files)};", dict(kinds))
print("== guard test files:", dict(guard_kinds), "of", sum(guard_kinds.values()))

# ---- 3. fixtures
n = collections.Counter()
keys = collections.Counter()
for p in FIX.rglob("*"):
    if not p.is_file():
        continue
    rel = p.relative_to(FIX).parts
    n["files"] += 1
    if rel[0].startswith("_"):
        n[rel[0]] += 1
    elif len(rel) == 4:
        n[f"case:{rel[1]}:{rel[2]}"] += 1
        n["cases"] += 1
    else:
        n["other"] += 1
    if p.suffix == ".json":
        try:
            raw = json.loads(p.read_text())
        except ValueError:
            continue
        if isinstance(raw, dict) and isinstance(raw.get("_fixture"), dict):
            for key in raw["_fixture"]:
                keys["_fixture." + key] += 1
print("\n== fixtures:", dict(sorted(n.items())))
print("== rule folders:", len([d for d in FIX.iterdir() if d.is_dir() and not d.name.startswith("_")]))
print("== _fixture keys:", dict(keys))

# ---- 4. every pattern the guard compiles: at import, then with each rule run on each fixture event
seen = {}  # the guard's own patterns: compiled by a call that stands in guard.py
others = {}  # compiled by the standard library on the guard's behalf (shlex, pathlib's globbing, ...)
_compile = re._compile
GUARD_FILE = str(G / "guard.py")
# `re` is a package from Python 3.11 on and one module file before: skip its own frames, no other module's
RE_DIR = os.path.dirname(re.__file__) + os.sep if hasattr(re, "__path__") else None


def _in_re(filename):
    return filename.startswith(RE_DIR) if RE_DIR else filename == re.__file__


def _recording(pattern, flags):
    if isinstance(pattern, str):
        frame = sys._getframe(1)
        while frame is not None and _in_re(frame.f_code.co_filename):  # re.compile, re.search, ...
            frame = frame.f_back
        by_guard = frame is not None and frame.f_code.co_filename == GUARD_FILE
        (seen if by_guard else others)[(pattern, int(flags))] = True
    return _compile(pattern, flags)


re._compile = _recording
tmp = tempfile.mkdtemp(prefix="facts-")
cleared = sorted(name for name in os.environ if name.startswith(("KZ_", "CLAUDE_", "GH_", "GITHUB_")))
for name in cleared:
    del os.environ[name]
print("\n== environment names cleared (values not read):", cleared)
os.environ["KZ_TELEMETRY_DIR"] = os.path.join(tmp, "telemetry")
os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(tmp, "claude-config")
os.chdir(tmp)
spec = importlib.util.spec_from_file_location("guard", G / "guard.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
at_import = len(seen)
ran = unreadable = 0
raised = collections.Counter()  # (rule, exception type) -> fixture events on which the rule stopped
for rule_dir in sorted(d for d in FIX.iterdir() if d.is_dir() and not d.name.startswith("_")):
    for p in sorted(rule_dir.rglob("*.json")):
        try:
            raw = json.loads(p.read_text())
            ev = guard.Event(raw)
            cfg = {**guard.load_config(os.getcwd()), **raw.get("_fixture", {}).get("config", {})}
        except Exception:  # counted and printed: an event this script cannot build
            unreadable += 1
            continue
        for name, rule in guard.RULES.items():  # every rule on every event reaches more patterns than the rule named
            try:
                rule(ev, cfg)
            except Exception as exc:  # counted and printed: a pattern after the point it stopped may be missed
                raised[(name, type(exc).__name__)] += 1
        ran += 1
re._compile = _compile
print(f"\n== the guard's own patterns: {at_import} compiled at import, {len(seen)} after {ran} fixture events",
      f"({unreadable} unreadable); compiled by other modules meanwhile, not counted: {len(others)}")
print(f"== rule calls that raised: {sum(raised.values())} of {ran * len(guard.RULES)}",
      "(the pattern count is a floor while this is not 0)")
for (name, kind), count in sorted(raised.items()):
    print(f"    {name}: {kind} on {count} events")
for pattern, flags in sorted(others):
    print("    not counted | flags", flags, "|", pattern[:110].replace("\n", "\\n"))


def walk(tree, found):
    for op, av in tree:
        name = str(op)
        if name in ("ASSERT", "ASSERT_NOT"):
            direction, sub = av
            found["look" + ("ahead" if direction > 0 else "behind") + ("" if name == "ASSERT" else "_neg")] += 1
            walk(sub, found)
        elif name == "GROUPREF":
            found["backref"] += 1
        elif name == "GROUPREF_EXISTS":
            found["conditional"] += 1
            for sub in av[1:]:
                if sub is not None:
                    walk(sub, found)
        elif name == "AT":
            found["at:" + str(av)] += 1
        elif name == "CATEGORY":
            found["cat:" + str(av)] += 1
        elif name == "IN":
            for op2, av2 in av:
                if str(op2) == "CATEGORY":
                    found["cat:" + str(av2)] += 1
        elif name == "ATOMIC_GROUP":
            found["atomic_group"] += 1
            walk(av, found)
        elif name == "SUBPATTERN":
            walk(av[3], found)
        elif name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            if name != "MAX_REPEAT":
                found["lazy" if name == "MIN_REPEAT" else "possessive"] += 1
            walk(av[2], found)
        elif name == "BRANCH":
            for sub in av[1]:
                walk(sub, found)


HARD = ("lookahead", "lookahead_neg", "lookbehind", "lookbehind_neg", "backref", "conditional")
uses = collections.Counter()
flag_count = collections.Counter()
hard = []
for pattern, flags in seen:
    tree = sre_parse.parse(pattern, flags)
    found = collections.Counter()
    walk(tree, found)
    for key in found:
        uses[key] += 1  # patterns that use it, not occurrences
    for flag in ("IGNORECASE", "MULTILINE", "DOTALL", "VERBOSE", "ASCII"):
        if (flags | tree.state.flags) & getattr(re, flag):
            flag_count[flag] += 1
    if any(key in found for key in HARD):
        hard.append((pattern, flags, {key: found[key] for key in HARD if key in found}))
print("== patterns that use a feature:", dict(sorted(uses.items())))
print("== patterns per flag:", dict(flag_count))
print(f"== patterns with lookaround, a backreference or a conditional: {len(hard)}")
for pattern, flags, found in sorted(hard):
    print("   ", found, "| flags", flags, "|", pattern[:150].replace("\n", "\\n"))

source = (G / "guard.py").read_text()
parsed = ast.parse(source)
functions = sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(parsed))
classes = sum(isinstance(node, ast.ClassDef) for node in ast.walk(parsed))
print(f"\n== guard.py: {lines(G / 'guard.py')} lines, {functions} functions, {classes} classes,",
      f"{len(guard.RULES)} rules: {list(guard.RULES)}")
print("== version:", guard.VERSION, "| subprocess.run calls:", len(re.findall(r"subprocess\.run\(", source)),
      "| environment names read:", sorted(set(re.findall(r"environ(?:\.get)?[\[(]\s*\"([A-Z_0-9]+)\"", source))))

# ---- 5. the hook's time on one Bash event, against interpreter start (machine-dependent)
case = sorted((FIX / "git-guard" / "claude" / "allow").glob("*.json"))[0]
event = case.read_bytes()


def bench(argv, stdin, expected, runs=30):
    """Median, fastest and slowest of `runs` calls; stops when a call's (exit, stdout) is not `expected`."""
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        r = subprocess.run(argv, input=stdin, capture_output=True)
        times.append((time.perf_counter() - start) * 1000)
        if (r.returncode, r.stdout) != expected:
            sys.exit(f"facts.py: {argv[1:]} answered {(r.returncode, r.stdout[:200])}, expected {expected}")
    times.sort()
    return f"{times[len(times) // 2]:.1f} {times[0]:.1f} {times[-1]:.1f}"


py = sys.executable
print("\n== timing conditions:", platform.platform(), "|", os.cpu_count(), "cores | load average before",
      [round(x, 2) for x in os.getloadavg()], "| working directory and telemetry: a temporary folder |",
      "the environment names above cleared | the timed calls run as the hooks run them, without -I")
print("== timing in ms (median, fastest, slowest) over 30 runs; event", case.name,
      "(every call answered as expected: exit 0, and the version or nothing on standard output)")
print("   python3 -c pass          :", bench([py, "-c", "pass"], b"", (0, b"")))
print("   guard.py version         :", bench([py, str(G / "guard.py"), "version"], b"",
                                            (0, guard.VERSION.encode() + b"\n")))
print("   guard.py hook pre claude :", bench([py, str(G / "guard.py"), "hook", "pre", "--wrapper", "claude"], event,
                                            (0, b"")))
print("   /bin/sh -c :             :", bench(["/bin/sh", "-c", ":"], b"", (0, b"")))
print("== load average after:", [round(x, 2) for x in os.getloadavg()])
