#!/usr/bin/env python3
"""The guard's regular expressions, dumped for the Rust port (tracker item #140, Phase 3 plan step 3.3).

  pattern_dump.py write                 writes patterns/patterns.jsonl from tools/guard/guard.py
  pattern_dump.py check [--guard FILE]  exit 1 when the dump is not what FILE gives or a rule below fails
  pattern_dump.py evidence DIR          the corpus run, the standard-library inventory and probe (e) into DIR
  pattern_dump.py inventory [--guard FILE]  prints the inventory's rows that evidence writes

A pattern is a (text, flags) pair a call standing in guard.py hands to `re`, from three sources: what loading the
file compiles (re._compile replaced before the load, re's own frames skipped, as evidence/2026-11-27-phase-3-plan/
facts.py records it); a call of a function of `re` inside a function whose pattern is a constant (syntax tree); a
call whose pattern is built from data, with a recipe below (BUILT). Read from the file and its tree, never from a
rule's run, so python3.9 and python3.13 write the same bytes. check fails, naming the id, when the dump differs
(only lines moved is said so), a pattern has no site, a pattern method's call belongs to no pattern, a pattern
is reached through a value the tool does not follow (a list, a bound method handed on), a function of re is called
outside every def other than in a compile call the load ran, a hand
pattern's site has no `reads`, a look-around, backreference or conditional has no way or a pattern without one has
a way other than `direct`, a built site has no recipe, or a way-A pattern fails plan section 4's conditions with
no finding. Exit 0 good, 1 a check failed, 2 usage or a guard that does not load. Standard library, Python 3.9+.
"""
import argparse
import ast
import collections
import hashlib
import importlib.util
import json
import os
import pathlib
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile

try:  # Python 3.11 and later
    import re._parser as sre_parse
except ImportError:  # Python 3.9 and 3.10
    import sre_parse

sys.dont_write_bytecode = True  # the guard is loaded from the checkout: no __pycache__ there
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
GUARD = ROOT / "tools" / "guard" / "guard.py"
DUMP = HERE / "patterns" / "patterns.jsonl"
WRITE = "python3 tools/guard/tests/conformance/pattern_dump.py write"
METHODS = ("search", "match", "fullmatch", "finditer", "findall", "sub", "subn")  # a call of one needs a pattern
APPLY = METHODS + ("split",)  # a site: the pattern applied
FLAG_ARG = {"compile": 1, "search": 2, "match": 2, "fullmatch": 2, "finditer": 2, "findall": 2, "split": 3,
            "sub": 4, "subn": 4}  # the place of `flags` in each function of re
FLAG_NAMES = ("ASCII", "DOTALL", "IGNORECASE", "LOCALE", "MULTILINE", "UNICODE", "VERBOSE")
HARD = ("lookahead", "lookahead_neg", "lookbehind", "lookbehind_neg", "backref", "conditional")
G0 = (99, 104)  # plan section 1, gate G0: at load, after every rule judged every fixture event
# G0's five beyond load, named by a rerun of facts.py's section 4 on this base
G0_BEYOND_LOAD = ("_gc_targets:re.match:1", "_git_local_remote:re.match:1", "_graphql_fields:re.search:1",
                  "_gh_graphql_path:re.sub:1", "rule_protected_branch:re.search[main]")
# a pattern reached through a collection: the function that applies it and its local name there
COLLECTION_SITES = {"_DEPLOY_RES": ("_deploy_text", "rx"), "_HI_COARSE": ("host_install_what", "rx"),
                    "_SECRET_RES": ("redact", "rx")}
# a pattern built at run time: (function, the escaped name) -> (its values in words, the function that gives them)
BUILT = {("rule_protected_branch", "p"): ("each protected branch name the corpus configures: DEFAULTS, the cases' "
                                          "guard.json and guard.local.json, their calls' KZ_PROTECTED_BRANCHES",
                                          lambda module: protected_branch_names(module)),
         ("_receipt_failed", "sha"): ("a commit name, forty lower-case hex digits (_FULL_SHA_RE): forty zeros",
                                      lambda _module: ["0" * 40])}
# plan section 4's table of 17 (the ref of a protected branch once, for every name)
PLAN = {"DELETE_RE": "A", "_SQL_CLIENT_RE": "A", "_HEREDOC_RE": "C", "_REDIRECT_RE": "B", "_EMPTY_TOKEN_RE": "A",
        "_LAST_ARG_RE": "A", "_CASE_WORD_RE": "A", "_USERINFO_URL_RE": "B", "_DEPLOY_RES[6]": "B",
        "rule_protected_branch:re.search[*]": "A", "_GC_REDIRECT_RE": "B", "_APPROVE_START_RE": "A",
        "_GRAPHQL_URL_RE": "A", "_HI_COARSE[0]": "B", "_CASE_RE": "A", "_ESAC_RE": "A", "_SECRET_RES[7]": "B"}
# the hand patterns from a reading of every site at the base: the way, what each site reads (key
# function:method:n, n counting that pattern's calls of that method in that function in source order), and a
# finding where the plan's row does not hold as written. fold_first: the inner assertion the plan names.
HAND = {
    "DELETE_RE": ("A", {"_delete_judge:search:1": "bool", "_delete_judge:search:2": "bool",
                        "_delete_judge:search:3": "bool"}),
    "_SQL_CLIENT_RE": ("A", {"_delete_judge:search:1": "bool", "_box_local_text:search:1": "bool"}),
    "_HEREDOC_RE": ("C", {"_truncate_in_the_open:finditer:1": "groups", "_box_local_text:finditer:1": "groups",
                          "strip_heredocs:sub:1": "sub", "_nc_take_heredocs:search:1": "span"},
                    "the plan names groups, a substitution and a search from a position; two sites read spans as "
                    "well (strip_heredocs's replacement m.start(4) - m.start(0); _nc_take_heredocs m.start(), "
                    "m.end(), m.end(3), m.start(4)), so the scanner of way C reports spans in code points"),
    "_REDIRECT_RE": ("B", {"_secret_shell:findall:1": "groups"}),
    "_EMPTY_TOKEN_RE": ("A", {"_secret_shell:search:1": "bool"}),
    "_LAST_ARG_RE": ("A", {"_quiet_reports:search:1": "bool", "_quiet_reports:search:2": "bool"}, "fold_first"),
    "_CASE_WORD_RE": ("A", {"_quiet_sub_end:search:1": "bool"}),
    "_USERINFO_URL_RE": ("B", {"_git_identity:match:1": "bool"}),
    "_DEPLOY_RES[6]": ("B", {"_deploy_text:search:1": "bool", "_deploy_text:search:2": "bool"}),
    "rule_protected_branch:re.search[*]": ("A", {"rule_protected_branch:search:1": "bool"}),
    "_GC_REDIRECT_RE": ("B", {"_guard_config_shell:findall:1": "groups"}),
    "_APPROVE_START_RE": ("A", {"_approves:match:1": "bool"}),
    "_GRAPHQL_URL_RE": ("A", {"_gh_graphql_path:search:1": "bool", "_tracker_seg:search:1": "bool"}),
    "_HI_COARSE[0]": ("B", {"host_install_what:search:1": "groups"}),
    "_CASE_RE": ("A", {"_case_word:match:1": "bool"}),
    "_ESAC_RE": ("A", {"_case_word:match:1": "bool"}),
    "_SECRET_RES[7]": ("B", {"redact:sub:1": "sub"}),
}


class Fail(Exception):
    """The guard cannot be read as this tool expects: exit 2."""


def _keyed(table, rid):
    """The entry of rid, or of its recipe (`name[*]`) for a built pattern."""
    return table.get(rid, table.get(rid.split("[")[0] + "[*]") if rid.endswith("]") and ":" in rid else None)


def load(guard: pathlib.Path):
    """(module, {(text, flags): compiled} by the guard's own frames, {(text, flags)} by other modules)."""
    seen, others, original, path = {}, set(), re._compile, str(guard)
    re_dir = os.path.dirname(re.__file__) + os.sep if hasattr(re, "__path__") else None  # a package from 3.11

    def recording(pattern, flags):
        compiled = original(pattern, flags)
        if isinstance(pattern, str):
            frame = sys._getframe(1)
            while frame is not None and (frame.f_code.co_filename.startswith(re_dir) if re_dir
                                         else frame.f_code.co_filename == re.__file__):
                frame = frame.f_back
            if frame is not None and frame.f_code.co_filename == path:
                seen[(pattern, int(flags))] = compiled
            else:
                others.add((pattern, int(flags)))
        return compiled

    saved_env, saved_cwd, tmp = dict(os.environ), os.getcwd(), tempfile.mkdtemp(prefix="pattern-dump-")
    for name in [n for n in os.environ if n.startswith(("KZ_", "CLAUDE_", "GH_", "GITHUB_"))]:
        del os.environ[name]
    os.environ.update(KZ_TELEMETRY_DIR=os.path.join(tmp, "telemetry"), CLAUDE_CONFIG_DIR=os.path.join(tmp, "cc"))
    re._compile = recording
    try:
        os.chdir(tmp)
        spec = importlib.util.spec_from_file_location("guard_under_dump", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as exc:  # a copy that does not load: named, exit 2
        raise Fail(f"{guard} does not load: {type(exc).__name__}: {exc}") from exc
    finally:
        re._compile = original
        os.chdir(saved_cwd)
        os.environ.clear()
        os.environ.update(saved_env)
        shutil.rmtree(tmp, ignore_errors=True)
    return module, seen, others


# ---- the syntax tree


def _parents(tree):
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _function(parents, node):
    while node in parents:
        node = parents[node]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return node.name
    return None


def _calls(tree):
    return sorted((n for n in ast.walk(tree) if isinstance(n, ast.Call)), key=lambda n: (n.lineno, n.col_offset))


def _is_re(node, attr=None):
    return (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "re"
            and attr in (None, node.attr))


def _flags(node) -> int:
    if _is_re(node) and node.attr in FLAG_NAMES:
        return int(getattr(re, node.attr))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _flags(node.left) | _flags(node.right)
    raise Fail(f"line {node.lineno}: flags the tool cannot read: {ast.dump(node)}")


def _call_flags(call) -> int:
    given = [kw.value for kw in call.keywords if kw.arg == "flags"] + call.args[FLAG_ARG[call.func.attr]:][:1]
    return _flags(given[0]) if given else 0


def flag_names(flags: int):
    names = [n for n in FLAG_NAMES if flags & int(getattr(re, n))]
    if sum(int(getattr(re, n)) for n in names) != flags:
        raise Fail(f"flags {flags}: a bit the tool does not name")
    return names


def _recipe(node):
    """(prefix, escaped name, suffix) of constant text around one re.escape(<name>), else None."""
    parts = []

    def flat(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            parts.append(n.value)
        elif isinstance(n, ast.JoinedStr):
            for v in n.values:
                flat(v)
        elif isinstance(n, ast.FormattedValue) and n.conversion == -1 and n.format_spec is None:
            flat(n.value)
        elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            flat(n.left)
            flat(n.right)
        elif isinstance(n, ast.Call) and _is_re(n.func, "escape") and [type(a) for a in n.args] == [ast.Name]:
            parts.append(n.args[0])
        else:
            raise ValueError
    try:
        flat(node)
    except ValueError:
        return None
    names = [i for i, p in enumerate(parts) if isinstance(p, ast.Name)]
    if len(names) != 1:
        return None
    k = names[0]
    return "".join(parts[:k]), parts[k].id, "".join(parts[k + 1:])


# ---- what the text holds


def walk(tree, found):
    """evidence/2026-11-27-phase-3-plan/facts.py's walk, and a group's inline flags (`inline:NAME` switched on,
    `inline:-NAME` off): the names of what a parse tree uses."""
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
            for sign, bits in (("", av[1]), ("-", av[2])):
                found.update(f"inline:{sign}{n}" for n in FLAG_NAMES if bits & int(getattr(re, n)))
            walk(av[3], found)
        elif name in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            if name != "MAX_REPEAT":
                found["lazy" if name == "MIN_REPEAT" else "possessive"] += 1
            walk(av[2], found)
        elif name == "BRANCH":
            for sub in av[1]:
                walk(sub, found)


def _scan(text):
    """(index, character, group depth, inside a class) of each unescaped character."""
    i, depth, in_class = 0, 0, False
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if in_class:
            in_class = c != "]"
            yield i, c, depth, in_class
        elif c == "[":
            yield i, c, depth, False
            in_class, j = True, i + 1 + (text[i + 1:i + 2] == "^")
            i = j + 1 if text[j:j + 1] == "]" else j  # a leading ] is a literal
            continue
        else:
            depth += (c == "(") - (c == ")")
            yield i, c, depth, False
        i += 1


def class_features(text):
    """class:bracket: an unescaped [ inside a class; class:double: &&, --, ~~ or || inside one. The regex crate
    reads them as a nested class or a set operation."""
    found, prev = set(), (-2, "")
    for i, c, _depth, in_class in _scan(text):
        if in_class:
            if c == "[":
                found.add("class:bracket")
            if prev == (i - 1, c) and c in "&-~|":
                found.add("class:double")
            prev = (i, c)
    return found


def top_alternatives(text):
    cuts = [i for i, c, depth, in_class in _scan(text) if c == "|" and depth == 0 and not in_class]
    return [text[a + 1:b] for a, b in zip([-1] + cuts, cuts + [len(text)])]


def assertions(text):
    """Each look-around as written."""
    out = []
    for i, c, _depth, in_class in _scan(text):
        if c == "(" and not in_class and re.match(r"\(\?(?:=|!|<=|<!)", text[i:]):
            out += [text[i:i + j + 1] for j, c2, d, k in _scan(text[i:]) if c2 == ")" and d == 0 and not k][:1]
    return out


def _one_char(items, ahead):
    """The assertion tests one character (a lookahead may also accept the end: `(?=\\s|$)`)."""
    if len(items) != 1:
        return False
    name, av = str(items[0][0]), items[0][1]
    if name == "SUBPATTERN":
        return _one_char(list(av[3]), ahead)
    if name == "BRANCH":
        return all(_one_char(list(alt), ahead) or (ahead and len(alt) == 1 and str(alt[0][0]) == "AT"
                                                    and str(alt[0][1]) in ("AT_END", "AT_END_STRING"))
                   for alt in av[1])
    return name in ("LITERAL", "NOT_LITERAL", "IN", "ANY", "CATEGORY")


def way_a_failures(rec):
    """Plan section 4's conditions of way A that do not hold, as sentences."""
    flags = sum(int(getattr(re, n)) for n in rec["flags"])
    found = collections.Counter()
    walk(sre_parse.parse(rec["text"], flags), found)
    total = sum(found[k] for k in HARD[:4])
    edge = wide = behind = 0
    for alt in top_alternatives(rec["text"]):
        items = list(sre_parse.parse(alt, flags))
        for k, (op, av) in enumerate(items):
            ahead = av[0] > 0 if str(op) in ("ASSERT", "ASSERT_NOT") else None
            if ahead is not None and k == (len(items) - 1 if ahead else 0):
                edge, wide, behind = edge + 1, wide + (not _one_char(list(av[1]), ahead)), behind + (not ahead)
    out = []
    if edge < total:
        out.append(f"{total - edge} of {total} assertions stand inside, not first (lookbehind) or last "
                   "(lookahead) in the pattern or a top-level alternative")
    if wide:
        out.append(f"{wide} assertion(s) test more than one character")
    for s in rec["sites"]:  # Python's lookbehind sees the character before pos; a rewrite's consumed one cannot
        if s["pos"] and behind:
            out.append(f"the site at line {s['line']} searches from a position and a lookbehind leads")
        if s.get("endpos") and edge > behind:
            out.append(f"the site at line {s['line']} has an endpos and a lookahead ends the pattern")
        if s.get("reads") != "bool":
            out.append(f"the site at line {s['line']} reads {s.get('reads')}, not yes or no")
        elif s["method"] == "match" and (behind or edge < total):
            out.append(f"the site at line {s['line']} is a match and an assertion does not end the pattern")
        elif s["method"] not in ("search", "match"):
            out.append(f"the site at line {s['line']} is a {s['method']}")
    return out


# ---- the records


def protected_branch_names(module):
    sys.path.insert(0, str(HERE))
    import conformance_cases  # noqa: E402 (standard library only; it imports nothing of the guard)
    names = {str(b) for b in module.DEFAULTS["protected_branches"]}
    for case in conformance_cases.all_cases():
        for cfg in (case.config, case.local):
            if isinstance(cfg, dict) and isinstance(cfg.get("protected_branches"), list):
                names.update(str(b) for b in cfg["protected_branches"])
        for call in case.calls:  # guard.py load_config splits the variable this way
            names.update(b.strip() for b in (call.env.get("KZ_PROTECTED_BRANCHES") or "").split(",") if b.strip())
    return sorted(names)


def _site(call, method, function, of_re=False):
    """At a pattern's method, `pos` is a second positional argument or the keyword, and `endpos` (a third or the
    keyword) is written only where given; a function of re takes no position."""
    kws, site = {kw.arg for kw in call.keywords}, {"function": function, "line": call.lineno, "method": method}
    site["pos"] = not of_re and method in METHODS[:5] and (len(call.args) >= 2 or "pos" in kws)
    if not of_re and method in METHODS[:5] and (len(call.args) >= 3 or "endpos" in kws):
        site["endpos"] = True
    return site


def build(guard: pathlib.Path):
    """(header, records, problems, report) of the file."""
    try:
        source = guard.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, SyntaxError, ValueError) as exc:  # ValueError: not UTF-8, or a NUL byte before 3.12
        raise Fail(f"{guard} cannot be read as Python: {type(exc).__name__}: {exc}") from exc
    module, seen, others = load(guard)  # a file that does not load: Fail inside load
    parents, calls = _parents(tree), _calls(tree)
    problems, records, bound, loaded = [], {}, set(), set()
    by_object = {id(obj): pair for pair, obj in seen.items()}

    def add(rid, pair, line, built=None, site=None):
        if rid in records:
            raise Fail(f"{rid}: two records of one id")
        records[rid] = {"id": rid, "text": pair[0], "flags": flag_names(pair[1]), "line": line, "built": built,
                        "sites": [site] if site else []}

    # 1. what loading compiles, by the module-level name it is bound to (a collection's member: NAME[i])
    for name, value in vars(module).items():
        rows = list(enumerate(value)) if isinstance(value, (list, tuple)) else [(None, value)]
        members = [(f"{name}[{i}]" if i is not None else name, x, i) for i, row in rows
                   for x in (row if isinstance(row, (list, tuple)) else [row]) if isinstance(x, re.Pattern)]
        if not members:
            continue
        stmt = [s for s in tree.body if isinstance(s, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in s.targets)]
        made = [n for n in _calls(stmt[0].value) if _is_re(n.func, "compile")] if len(stmt) == 1 else []
        for rid, obj, i in members:
            call = made[0] if len(made) == 1 else made[i] if i is not None and len(made) == len(rows) else None
            if call is None or id(obj) not in by_object:
                raise Fail(f"{rid}: the tool cannot tell which compile call in the file made it")
            add(rid, by_object[id(obj)], call.lineno)
            bound.add(by_object[id(obj)])
            loaded.add(call)
    for pair in sorted(set(seen) - bound):
        problems.append(f"a pattern compiled at load is bound to no module-level name: {pair[0][:80]!r}")

    # 2 and 3. a call of a function of `re` inside a function: a constant, or built by a recipe
    numbered, built_values = collections.Counter(), {}
    for call in calls:
        function = _function(parents, call)
        if not (_is_re(call.func) and call.func.attr in FLAG_ARG):
            continue
        if function is None:  # a compile call the load ran made a record above; any other is not followed
            if call not in loaded:
                problems.append(f"line {call.lineno}: re.{call.func.attr} outside every def is a call the tool "
                                "does not follow")
            continue
        method, arg = call.func.attr, call.args[0]
        pair, site = (None, _call_flags(call)), _site(call, method, function, of_re=True)
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            numbered[function] += 1
            add(f"{function}:re.{method}:{numbered[function]}", (arg.value, pair[1]), call.lineno, site=site)
            continue
        recipe = _recipe(arg)
        entry = BUILT.get((function, recipe[1])) if recipe else None
        if entry is None:
            problems.append(f"line {call.lineno}: a pattern built at run time has no recipe ({function})")
            continue
        (prefix, escaped, suffix), (values, give) = recipe, entry
        built_values[f"{function}:{escaped}"] = sorted(give(module))
        for value in give(module):
            add(f"{function}:re.{method}[{value}]", (prefix + re.escape(value) + suffix, pair[1]), call.lineno,
                {"escaped": escaped, "prefix": prefix, "suffix": suffix, "values": values}, dict(site))

    # sites of a pattern bound to a name, and of a collection's members through their local name
    names = {r for r in records if ":" not in r and "[" not in r}
    attributed = set()
    for call in calls:
        f = call.func
        if not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.attr in APPLY):
            continue
        receiver, function = f.value.id, _function(parents, call)
        targets = [receiver] if receiver in names else [r for r in records for coll, here in COLLECTION_SITES.items()
                                                       if here == (function, receiver) and r.startswith(coll + "[")]
        for rid in targets:
            records[rid]["sites"].append(_site(call, f.attr, function))
        if targets or receiver == "re":
            attributed.add(call)
    for call in calls:
        if isinstance(call.func, ast.Attribute) and call.func.attr in METHODS and call not in attributed:
            problems.append(f"line {call.lineno}: `{ast.get_source_segment(source, call.func)}` belongs to no "
                            "pattern")
    for node in ast.walk(tree):  # a name read other than as a site's receiver: a value the tool does not follow
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and (
                node.id in names or node.id in COLLECTION_SITES):
            parent = parents.get(node)  # a site is a call of NAME.method; a bound method handed on is not
            called = isinstance(parent, ast.Attribute) and parent.attr in APPLY and getattr(
                parents.get(parent), "func", None) is parent
            if not called and _function(parents, node) != COLLECTION_SITES.get(node.id, ("",))[0]:
                problems.append(f"line {node.lineno}: {node.id} is reached through a value the tool does not follow")

    # features, way, reads, way A's conditions, the plan's table
    report = []
    for rid, rec in sorted(records.items()):
        found, flags = collections.Counter(), sum(int(getattr(re, n)) for n in rec["flags"])
        parsed = sre_parse.parse(rec["text"], flags)
        walk(parsed, found)  # and a flag the text sets for the whole pattern
        found.update(f"inline:{n}" for n in FLAG_NAMES if parsed.state.flags & ~flags & int(getattr(re, n))
                     and n != "UNICODE")
        rec["features"] = sorted(set(found) | class_features(rec["text"]))
        hard, hand = any(k in found for k in HARD), _keyed(HAND, rid)
        rec["way"] = hand[0] if hand else None if hard else "direct"
        if hard != bool(hand):
            problems.append(f"{rid}: a look-around, a backreference or a conditional, and no way" if hard else
                            f"{rid}: way {hand[0]} but nothing a hand translation is for")
        sites = sorted(rec["sites"], key=lambda s: (s["line"], s["function"], s["method"]))
        count = collections.Counter()
        for s in sites:
            count[(s["function"], s["method"])] += 1
            key = f"{s['function']}:{s['method']}:{count[(s['function'], s['method'])]}"
            if hand:
                s["reads"] = hand[1].get(key)
                if s["reads"] is None:
                    problems.append(f"{rid}: the site {key} (line {s['line']}) has no reads")
        rec["sites"] = sites
        if not sites:
            problems.append(f"{rid}: no site")
        if hand:
            rec["looks_at"] = assertions(rec["text"])
            if len(hand) > 2 and hand[2] != "fold_first":
                rec["finding"] = hand[2]
        failed = way_a_failures(rec) if rec["way"] == "A" else []
        if failed:
            excused = "the plan's named exception: the inner assertion is folded first" if hand[2:] == (
                "fold_first",) else "finding recorded" if rec.get("finding") else None
            report.append(f"way A condition not met: {rid}: {'; '.join(failed)} [{excused or 'NO FINDING'}]")
            if not excused:
                problems.append(f"{rid}: way A, a condition fails and no finding says so")
        if hand and _keyed(PLAN, rid) is None:
            report.append(f"{rid}: a hand pattern the plan's table does not hold")
        elif hand and _keyed(PLAN, rid) != rec["way"]:
            report.append(f"{rid}: the plan says way {_keyed(PLAN, rid)}, the dump {rec['way']}")
    report += [f"plan row {k}: no such pattern at this guard" for k in PLAN if not any(
        _keyed(PLAN, r) and (r == k or r.split("[")[0] + "[*]" == k) for r in records)]

    ordered = [records[r] for r in sorted(records)]
    header = {"schema": "guard-patterns/1", "guard_version": module.VERSION, "count": len(ordered),
              "built_values": built_values,  # the corpus's branch names: data the guard's sha256 does not cover
              "guard_sha256": hashlib.sha256(guard.read_bytes()).hexdigest(), "semantic_sha256": semantic(ordered)}
    return header, ordered, problems, (report, seen, others)


def _line(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=True)


def _unlined(rec):
    return dict(rec, line=None, sites=[dict(s, line=None) for s in rec["sites"]])


def semantic(records) -> str:
    return hashlib.sha256("".join(_line(_unlined(r)) + "\n" for r in records).encode("ascii")).hexdigest()


def dump_text(header, records) -> str:
    return "".join(_line(x) + "\n" for x in [header] + records)


# ---- verbs


def _say(report, problems):
    print("\n".join(report))
    for p in problems:
        print("check:", p, file=sys.stderr)


def cmd_write(_args) -> int:
    header, records, problems, (report, _seen, _others) = build(GUARD)
    _say(report, problems)
    if problems:
        print("not written: the checks above fail", file=sys.stderr)
        return 1
    DUMP.parent.mkdir(exist_ok=True)
    with open(DUMP, "w", encoding="ascii", newline="\n") as fh:  # Path.write_text takes newline from 3.10
        fh.write(dump_text(header, records))
    print(f"written {DUMP.relative_to(ROOT)}: {len(records)} records")
    return 0


def cmd_check(args) -> int:
    guard = pathlib.Path(args.guard).resolve() if args.guard else GUARD
    header, records, problems, (report, _seen, _others) = build(guard)
    try:
        text = DUMP.read_text(encoding="ascii")
        old_header, old = json.loads(text.split("\n")[0]), {r["id"]: r for r in map(json.loads, text.split("\n")[1:-1])}
    except (OSError, ValueError, KeyError) as exc:
        text, old_header, old = None, {}, {}
        problems.append(f"{DUMP.relative_to(ROOT)} cannot be read: {exc}")
    if text is not None and dump_text(header, records) != text:
        new = {r["id"]: r for r in records}
        if old_header.get("semantic_sha256") == header["semantic_sha256"]:
            problems.append("only lines moved (the records' semantic_sha256 is unchanged)")
        for rid in sorted(set(old) | set(new)):
            if rid not in new or rid not in old:
                problems.append(f"{rid}: " + ("in the dump, no longer in the guard" if rid in old else
                                              "in the guard, not in the dump"))
            elif old[rid] != new[rid]:
                problems.append(f"{rid}: " + ("its lines moved" if _unlined(old[rid]) == _unlined(new[rid])
                                              else "changed"))
        if old_header.get("built_values") != header["built_values"]:
            problems.append(f"the built patterns' values are {header['built_values']}, the dump names "
                            f"{old_header.get('built_values')}: the corpus or DEFAULTS configures other names")
        if old_header.get("guard_sha256") != header["guard_sha256"]:
            problems.append(f"the guard's sha256 is {header['guard_sha256']}, the dump names "
                            f"{old_header.get('guard_sha256')}")
    _say(report, problems)
    if problems:
        print(f"the dump is not what the guard holds, or a check fails: {WRITE}", file=sys.stderr)
        return 1
    print(f"check: {len(records)} records, the dump is what {guard.name} holds")
    return 0


# ---- evidence

LAUNCHER = """import sys
SINK = sys.argv.pop(1)  # the sink's folder: the runner's call_env hands a call no variable of ours
import json, os, re
OWN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard.py")
RE_DIR = os.path.dirname(re.__file__) + os.sep if hasattr(re, "__path__") else None
_compile, PHASE, SEEN = re._compile, ["load"], {}


def _flush(keys):
    with open(os.path.join(SINK, "%d.jsonl" % os.getpid()), "a", encoding="utf-8") as fh:
        fh.write("".join(json.dumps([*key, SEEN[key]]) + "\\n" for key in keys))


def _recording(pattern, flags):
    if isinstance(pattern, str):
        frame = sys._getframe(1)
        while frame is not None and (frame.f_code.co_filename.startswith(RE_DIR) if RE_DIR
                                     else frame.f_code.co_filename == re.__file__):
            frame = frame.f_back
        key = (frame is not None and frame.f_code.co_filename == OWN, pattern, int(flags))
        if key not in SEEN:
            SEEN[key] = PHASE[0]
            if PHASE[0] == "run":  # at once: the parent kills the rules' forked child once it has answered
                _flush([key])
    return _compile(pattern, flags)


re._compile = _recording
import guard
_flush(list(SEEN))
PHASE[0] = "run"
sys.exit(guard.main(sys.argv[1:]))
"""


def corpus_run(records):
    """Every case of all_cases() through conformance_runner.run_cases, the program a launcher beside a copy of the
    guard (conftest.py's _copy, with the recorder): the lines of the evidence and the pairs the dump lacks."""
    sys.path.insert(0, str(HERE))
    import conformance_runner as cr  # noqa: E402
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="pattern-corpus-"))
    try:
        target = tmp / "copy" / "tools" / "guard" / "guard.py"
        target.parent.mkdir(parents=True)
        shutil.copyfile(GUARD, target)
        py_compile.compile(str(target), cfile=str(target.parent / "__pycache__" /
                                                  f"guard.{sys.implementation.cache_tag}.pyc"), doraise=True)
        (target.parent / "launch_guard.py").write_text(LAUNCHER, encoding="utf-8")
        (tmp / "sink").mkdir()
        cases = cr.cases_mod.all_cases()
        argv = [sys.executable, str(target.parent / "launch_guard.py"), str(tmp / "sink")]
        cr.run_cases(cases, argv, tmp / "root", cr.DEFAULT_JOBS)
        rows = [json.loads(line) for p in (tmp / "sink").iterdir() for line in p.read_text("utf-8").splitlines()]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    at_load = {(t, f) for own, t, f, phase in rows if own and phase == "load"}
    after = {(t, f) for own, t, f, _phase in rows if own}
    others = {(t, f) for own, t, f, _phase in rows if not own}
    dumped = collections.defaultdict(list)
    for r in records:
        dumped[(r["text"], sum(int(getattr(re, n)) for n in r["flags"]))].append(r["id"])
    beyond = sorted(" ".join(dumped.get(p, ["<NOT IN THE DUMP>"])) for p in after - at_load)
    missing = sorted(after - set(dumped))
    return [f"cases: {len(cases)} (conformance_cases.all_cases(), through conformance_runner.run_cases)",
            f"dump: {len(records)} records, {len(dumped)} distinct (text, flags) pairs",
            f"the guard's own patterns at load: {len(at_load)} (gate G0: {G0[0]})",
            f"after the corpus: {len(after)} (gate G0: {G0[1]})", "compiled while the corpus ran, beyond load:"] + [
        f"    {x}" for x in beyond] + [
        "gate G0's beyond load (facts.py: every rule on every fixture event, in-process), not compiled here:"] + [
        f"    {x}" for x in G0_BEYOND_LOAD if not any(x in b.split() for b in beyond)] + [
        f"seen by the run, not in the dump: {len(missing)}"] + [f"    flags {f} | {t[:120]!r}" for t, f in missing] + [
        "in the dump, never compiled by the run (a path no case reaches, or a value no case sends):"] + sorted(
        f"    {' '.join(ids)}" for p, ids in dumped.items() if p not in after) + [
        f"compiled by the standard library on the guard's behalf (not counted): {len(others)}"] + [
        f"    flags {f} | {t[:120]!r}" for t, f in sorted(others)], missing


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts, node = [node.attr] + parts, node.value
    return ".".join([node.id] + parts) if isinstance(node, ast.Name) else None


def inventory(source: str) -> list:
    """From the syntax tree alone: what the guard calls, the four families' forms apart."""
    tree = ast.parse(source)
    parents = _parents(tree)
    modules = {a.asname or a.name: (f"{s.module}." if isinstance(s, ast.ImportFrom) else "") + a.name
               for s in tree.body if isinstance(s, (ast.Import, ast.ImportFrom)) for a in s.names}
    patterns = {t.id for s in tree.body if isinstance(s, ast.Assign) and any(
        _is_re(n.func, "compile") for n in ast.walk(s.value) if isinstance(n, ast.Call))
        for t in s.targets if isinstance(t, ast.Name)}
    defined = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    table = collections.defaultdict(list, {k: [] for k in (  # asked for: printed when there are none too
        "repr | repr(", "repr | !r in an f-string", "repr | %r in a string", "case | .casefold")})
    json_calls, lexers = [], []
    for call in _calls(tree):
        f, dotted = call.func, _dotted(call.func)
        root = (dotted or "").split(".")[0]
        if root in modules:
            table["module function | " + modules[root] + dotted[len(root):]].append(call.lineno)
        elif isinstance(f, ast.Attribute):
            table[f"method | .{f.attr}"].append(call.lineno)
            receiver = f.value.id if isinstance(f.value, ast.Name) else None
            if f.attr in ("split", "rsplit", "strip", "lstrip", "rstrip", "splitlines") and receiver not in patterns:
                kws, none = [kw.arg for kw in call.keywords], lambda n: isinstance(n, ast.Constant) and n.value is None
                bare = all(map(none, call.args[:1])) and all(  # None is Python's white-space form
                    kw.arg == "maxsplit" or (kw.arg == "sep" and none(kw.value)) for kw in call.keywords)
                maxsplit = "maxsplit" in kws or (f.attr in ("split", "rsplit") and len(call.args) >= 2)
                table[f"text | .{f.attr} {'no argument' if bare else 'argument'}"
                      f"{' maxsplit' if maxsplit else ''}"].append(call.lineno)
            if f.attr in ("lower", "upper", "casefold"):
                table[f"case | .{f.attr}"].append(call.lineno)
        elif isinstance(f, ast.Name) and f.id not in defined:
            table[f"builtin or local name | {f.id}"].append(call.lineno)
        if dotted == "repr":
            table["repr | repr("].append(call.lineno)
        if dotted in ("json.dump", "json.dumps"):
            kws = sorted(f"{kw.arg}={ast.get_source_segment(source, kw.value)}" for kw in call.keywords)
            json_calls.append(f"{dotted} line {call.lineno}: {', '.join(kws) or '(none)'}")
        if dotted == "shlex.shlex":
            lexers.append(call)
    for node in ast.walk(tree):
        if isinstance(node, ast.FormattedValue) and node.conversion == ord("r"):
            table["repr | !r in an f-string"].append(node.lineno)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "%r" in node.value:
            table["repr | %r in a string"].append(node.lineno)
    out = [f"{k} | {len(v)} | lines {', '.join(map(str, sorted(v)))}" for k, v in sorted(table.items())]
    out += ["== json.dump and json.dumps with their keyword arguments"] + json_calls
    out.append("== shlex.shlex: the call and the attributes set on it")
    for call in lexers:
        parent, func = parents.get(call), _function(parents, call)
        var = _dotted(parent.targets[0]) if isinstance(parent, ast.Assign) else None
        sets = [f"{n.targets[0].attr}={ast.get_source_segment(source, n.value)}" for n in ast.walk(tree)
                if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Attribute) and var
                and _dotted(n.targets[0].value) == var and _function(parents, n) == func]
        out.append(f"line {call.lineno} in {func}: {ast.get_source_segment(source, call)} | set: "
                   f"{', '.join(sets) or '(none)'}")
    return out


def inventory_rows(guard: pathlib.Path) -> list:
    try:
        source = guard.read_text("utf-8")
        ast.parse(source)
    except (OSError, SyntaxError, ValueError) as exc:  # ValueError: not UTF-8, or a NUL byte before 3.12
        raise Fail(f"{guard} cannot be read as Python: {type(exc).__name__}: {exc}") from exc
    return ["== kind | name | count | lines"] + inventory(source)


def cmd_inventory(args) -> int:
    print("\n".join(inventory_rows(pathlib.Path(args.guard).resolve() if args.guard else GUARD)))
    return 0


def cmd_evidence(args) -> int:
    folder = pathlib.Path(args.dir).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    header, records, problems, (_report, _seen, others) = build(GUARD)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    version = ".".join(map(str, sys.version_info[:2]))
    command = f"python{version} tools/guard/tests/conformance/pattern_dump.py evidence {os.path.relpath(folder, ROOT)}"
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    first = f"command: {command} | interpreter: Python {sys.version.split()[0]} | head: {head}"
    run, missing = corpus_run(records)
    text = [first, f"guard {header['guard_version']} sha256 {header['guard_sha256']}"] + run + [
        f"compiled by the standard library while this tool loaded the guard: {len(others)}"] + [
        f"    flags {f} | {t[:120]!r}" for t, f in sorted(others)]
    (folder / f"corpus-run-python{version}.txt").write_text("\n".join(text) + "\n", encoding="utf-8")
    (folder / "stdlib-inventory.txt").write_text("\n".join([first] + inventory_rows(GUARD)) + "\n", "utf-8")
    probe = ROOT / "tools" / "rs" / "target" / "tmp" / "probe-e.jsonl"
    if probe.is_file():
        line = _line({"command": f"{command}, copied from tools/rs/target/tmp/probe-e.jsonl (written by "
                                 "sh tools/rs/build.sh test)", "head": head,
                      "interpreter": f"Python {sys.version.split()[0]}"})
        (folder / "probe-e.jsonl").write_text(line + "\n" + probe.read_text("utf-8"), "utf-8")
    else:
        print(f"no {probe}: run sh tools/rs/build.sh test first", file=sys.stderr)
    print("\n".join(run))
    return 1 if missing or not probe.is_file() else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="verb", required=True)
    sub.add_parser("write")
    sub.add_parser("check").add_argument("--guard")
    sub.add_parser("evidence").add_argument("dir")
    sub.add_parser("inventory").add_argument("--guard")
    args = ap.parse_args(argv)
    try:
        return {"write": cmd_write, "check": cmd_check, "evidence": cmd_evidence,
                "inventory": cmd_inventory}[args.verb](args)
    except Fail as exc:
        print(f"pattern_dump: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
