#!/usr/bin/env python3
"""Vectors for the Rust twins of what the guard uses from Python (tracker item #140, Phase 3 plan step 3.3).

  twin_vectors.py write   writes twins/vectors.jsonl from Python's own functions
  twin_vectors.py check   exit 1 when the file is not what write gives now

One JSON object a line, keys sorted, ASCII only, in the order of the tables below. The first line: the schema, the
count, the count per fn and every setting guard.py's _hi_lex gives its lexer (check names one that changed). A
row: fn, args, and out, or raises (the class; for shlex its message too). A sweep: fn, fixed (the arguments after
the swept texts), alphabet, max_len, texts (1, or 2 for every pair, the first varying slowest), count and sha256
over one line per call, json.dumps of the answer (a raise, or a call that needs the password database, as an
object); every text over the alphabet from the empty one to max_len, shorter first, then in the alphabet's order. A
set: the code points a text function treats as white space or a line break. A digest: of json.dumps of the text
that holds every scalar value. Every answer is Python's own function's; the working folder and HOME are set for a
call (a null home: HOME unset) and restored. Rows are few and plain; the sweeps carry the weight. Exit 0 good, 1
the file differs, 2 usage. Standard library, Python 3.9+; posixpath and POSIX shlex (plan section 5).
"""
import argparse
import ast
import functools
import hashlib
import io
import itertools
import json
import os
import pathlib
import posixpath
import shlex
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent
GUARD = HERE.parents[1] / "guard.py"
VECTORS = HERE / "twins" / "vectors.jsonl"
WRITE = "python3 tools/guard/tests/conformance/twin_vectors.py write"


class _Pwd(Exception):
    """expanduser asked the password database: an answer no vector can fix across machines."""


def _ask(*_args):
    raise _Pwd


def _at(cwd, home, f, *args):
    """f(*args) with the working folder set (None: left) and HOME set (None: unset, as the Rust twin reads a null
    home), both restored."""
    saved_cwd, saved_home, saved_pwd = os.getcwd(), os.environ.get("HOME"), sys.modules.get("pwd")
    sys.modules["pwd"] = types.SimpleNamespace(getpwnam=_ask, getpwuid=_ask)
    try:
        if cwd is not None:
            os.chdir(cwd)
        if home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = home
        return f(*args)
    finally:
        os.chdir(saved_cwd)
        if saved_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = saved_home
        if saved_pwd is None:
            sys.modules.pop("pwd", None)
        else:
            sys.modules["pwd"] = saved_pwd


def _value(v):
    """A JSON value as the file holds it, a dictionary as {"d": [[key, value], ...]} so its order survives."""
    if isinstance(v, dict):
        return {k: _value(x) for k, x in v["d"]}
    return [_value(x) for x in v] if isinstance(v, list) else v


def _dump(v):
    fh = io.StringIO()
    json.dump(_value(v), fh, indent=2, sort_keys=True)
    return fh.getvalue()


def _lex(text, whitespace, punctuation):
    """A lexer with every setting of guard.py _hi_lex's (white space and punctuation the vector's): its tokens."""
    called, assigned = _hi_lex_config()
    lex = shlex.shlex(text, **dict(called, punctuation_chars=punctuation))
    for name, value in dict(assigned, whitespace=whitespace).items():
        setattr(lex, name, value)
    return list(lex)


FNS = {
    "json.dumps": lambda v: json.dumps(_value(v)),
    "json.dumps_sorted": lambda v: json.dumps(_value(v), sort_keys=True),
    "json.dump_indent2_sorted": _dump,
    "str.split": lambda s, *a: s.split(*a),
    "str.rsplit": lambda s, *a: s.rsplit(*a),
    "str.strip": lambda s, *a: s.strip(*a),
    "str.lstrip": lambda s, *a: s.lstrip(*a),
    "str.rstrip": lambda s, *a: s.rstrip(*a),
    "str.splitlines": lambda s: s.splitlines(),
    "path.basename": posixpath.basename,
    "path.dirname": posixpath.dirname,
    "path.isabs": posixpath.isabs,
    "path.join": posixpath.join,
    "path.normpath": posixpath.normpath,
    "path.abspath": lambda p, cwd: _at(cwd, None, posixpath.abspath, p),
    "path.relpath": lambda p, start, cwd: _at(cwd, None, posixpath.relpath, p, start),
    "path.commonpath": lambda a, b: posixpath.commonpath([a, b]),
    "path.expanduser": lambda p, home: _at(None, home, posixpath.expanduser, p),
    "shlex.split": lambda s: shlex.split(s, posix=True),
    "shlex.lex": _lex,
    "shlex.quote": shlex.quote,
}


def answer(fn, args):
    try:
        return FNS[fn](*args)
    except ValueError as exc:  # the one error the twins copy
        return {"message": str(exc), "raises": "ValueError"} if fn.startswith("shlex.") else {"raises": "ValueError"}
    except _Pwd:
        return {"needs": "pwd"}


@functools.cache
def _hi_lex_config():
    """Every setting guard.py's _hi_lex gives its lexer, read from its syntax tree: (the keywords of its one
    shlex.shlex call, the attributes then set on the lexer), each a literal or a module-level name bound to one.
    An allow list: in _hi_lex the lexer's name may stand only as the target of that one call's assignment, as
    `lexer.attr = literal` (one target, each attribute once), and as the iterable of a `for` (`for tok in lexer:`);
    anywhere else it exits naming the line. A place: the assignment and every setting are direct statements of
    _hi_lex's body (in no if, try, loop, with, match, nested function or class), each setting after the assignment
    and before the first statement that holds a `for ... in lexer`; that `for` may stand anywhere in _hi_lex."""
    text = GUARD.read_text(encoding="utf-8")
    tree, source_lines = ast.parse(text), text.splitlines()
    names = {t.id: s.value for s in tree.body if isinstance(s, ast.Assign) for t in s.targets
             if isinstance(t, ast.Name)}

    def literal(node):
        return ast.literal_eval(names.get(node.id, node) if isinstance(node, ast.Name) else node)

    func = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "_hi_lex"]
    nodes = list(ast.walk(func[0])) if func else []
    parent = {c: p for p in nodes for c in ast.iter_child_nodes(p)}
    try:  # a ValueError: not one lexer, the lexer in a form not allowed, a value that is no literal, a setting twice
        (made,) = [n for n in nodes if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                   and ast.unparse(n.value.func) == "shlex.shlex"]
        (var,) = [t.id for t in made.targets if isinstance(t, ast.Name)] if len(made.targets) == 1 else []
        called = {kw.arg: literal(kw.value) for kw in made.value.keywords}
        body = func[0].body
        place = {id(s): i for i, s in enumerate(body)}
        reads = [i for i, s in enumerate(body) if any(isinstance(f, ast.For) and isinstance(f.iter, ast.Name)
                                                      and f.iter.id == var for f in ast.walk(s))]
        first_read = min(reads, default=len(body))

        def stands_where_it_runs(stmt, lo, hi):
            if not lo < place.get(id(stmt), -1) < hi:
                raise ValueError(f"line {stmt.lineno}: {var} where it does not always run before the lexer is "
                                 f"read: {source_lines[stmt.lineno - 1].strip()}")

        stands_where_it_runs(made, -1, len(body))
        assigned = {}
        for n in nodes:
            if not isinstance(n, ast.Name) or n.id != var or n in made.targets:
                continue
            up = parent[n]
            if isinstance(up, ast.For) and up.iter is n:
                continue
            at = parent.get(up)
            if not (isinstance(up, ast.Attribute) and isinstance(at, ast.Assign) and at.targets == [up]):
                raise ValueError(f"line {n.lineno}: {var} in a form the reader does not read: "
                                 f"{source_lines[n.lineno - 1].strip()}")
            stands_where_it_runs(at, place[id(made)], first_read)
            if up.attr in assigned:
                raise ValueError(f"line {n.lineno}: {var}.{up.attr} is set twice")
            assigned[up.attr] = literal(at.value)
        if (len(made.value.args) != 1 or None in called or set(called) & set(assigned)
                or "punctuation_chars" not in called or "whitespace" not in assigned):  # the vectors' arguments
            raise ValueError
    except ValueError as exc:
        why = f": {exc}" if str(exc) else ""
        raise SystemExit(f"twin_vectors: guard.py's _hi_lex configuration cannot be read{why}") from None
    return called, assigned


def hi_lex_settings():
    called, assigned = _hi_lex_config()
    return dict(called, **assigned)


def _texts(alphabet, max_len):
    return ["".join(t) for n in range(max_len + 1) for t in itertools.product(alphabet, repeat=n)]


def sweep(fn, fixed, alphabet, max_len, texts=1):
    calls = itertools.product(*[_texts(alphabet, max_len)] * texts)
    lines = [json.dumps(answer(fn, [*swept, *fixed])) + "\n" for swept in calls]
    return {"fn": fn, "fixed": fixed, "alphabet": alphabet, "max_len": max_len, "texts": texts, "count": len(lines),
            "sha256": hashlib.sha256("".join(lines).encode("ascii")).hexdigest()}


def row(fn, *args):
    out = answer(fn, list(args))
    return dict({"fn": fn, "args": list(args)}, **(out if isinstance(out, dict) else {"out": out}))


def json_vectors():
    edges = "a\"\\/\b\f\n\r\t\x00\x1f\x7f\x80\xe9" + chr(0x2028) + chr(0xFFFF) + "\U0001f600\U0010ffff"
    values = [None, True, False, 0, -1, 2 ** 63 - 1, -2 ** 63, "", edges, [], {"d": []},
              [1, [None, ["x"]], {"d": [["k", []]]}],
              {"d": [["b", 1], ["a", [True, {"d": [["z", None], ["y", "\n"]]}]], ["", {"d": []}]]},
              {"d": [["\U0001f600", 1], [chr(0xFF00), 2], ["\xe9", 3], ["Z", 4], ["a", 5]]}]
    every = "".join(chr(c) for c in range(0x110000) if not 0xD800 <= c <= 0xDFFF)
    return [row(fn, v) for fn in ("json.dumps", "json.dumps_sorted", "json.dump_indent2_sorted") for v in values] + [
        {"fn": "json.dumps", "scalars": "U+0000 to U+10FFFF, the surrogates left out",
         "sha256": hashlib.sha256(json.dumps(every).encode("ascii")).hexdigest()}]


def text_vectors():
    alphabet = ["a", ",", " ", "\t", "\x1c", "\xa0", chr(0x2028), chr(0x200B)]  # U+200B is no white space
    every = range(0x110000)
    sets = [{"fn": "str.split", "set": "white space: str.isspace", "codepoints": [
                c for c in every if chr(c).isspace()]},
            {"fn": "str.splitlines", "set": "line breaks: one break between two letters", "codepoints": [
                c for c in every if len(("a" + chr(c) + "b").splitlines()) == 2]}]
    rows = [("str.split", ""), ("str.split", " \x1c a\x1fb "),("str.split", "a,,b", ","),
            ("str.split", "a, b, c", ", "), ("str.split", "a,b,c", ",", 1), ("str.split", "a,b", ",", 0),
            ("str.split", "a", ""), ("str.rsplit", "a", "", 1),  # empty separator: ValueError
            ("str.rsplit", "a,b,c", ",", 1), ("str.rsplit", "a,,,b", ",,", 1), ("str.strip", ""),
            ("str.strip", " \x1c a " + chr(0x2028)), ("str.strip", "'a'", "'\""), ("str.lstrip", " a "),
            ("str.lstrip", "--a-", "-"), ("str.rstrip", "a/ /", "/ "), ("str.splitlines", ""),
            ("str.splitlines", "\n"), ("str.splitlines", "a\r\nb\r\r\n"),
            ("str.splitlines", "a\x0bb\x85c" + chr(0x2029) + "d\n")]
    forms = [("str.split", []), ("str.split", [","]), ("str.split", [",", 1]), ("str.rsplit", [",", 1]),
             ("str.strip", []), ("str.strip", [", \x1c"]), ("str.lstrip", []), ("str.lstrip", [", \x1c"]),
             ("str.rstrip", [", \x1c"]), ("str.splitlines", [])]
    return sets + [row(*r) for r in rows] + [sweep(fn, fixed, alphabet, 5) for fn, fixed in forms]


def path_vectors():
    abc, home, cwd = ["a", ".", "/"], "/home/u", "/usr/bin"  # cwd: a folder every POSIX host holds
    rows = [("path.basename", ""), ("path.basename", "/a/b/"), ("path.dirname", "//"), ("path.dirname", "a//b//c"),
            ("path.isabs", ""), ("path.join", "", "a"), ("path.join", "/a", "/b"), ("path.join", "a", "", "b/"),
            ("path.normpath", ""), ("path.normpath", "//a/../b"), ("path.normpath", "///a/./b/"),
            ("path.abspath", "", "/"), ("path.abspath", "a/..", cwd), ("path.relpath", "", "/", "/"),
            ("path.relpath", "/a/b", "/a/c", "/"), ("path.relpath", "a", "/", cwd), ("path.commonpath", "/a", "a"),
            ("path.commonpath", "", ""), ("path.commonpath", "/a/b", "/a//c"), ("path.expanduser", "~", home),
            ("path.expanduser", "~/a", "/"), ("path.expanduser", "~", ""), ("path.expanduser", "a~", home),
            ("path.expanduser", "~", None)]
    one = [sweep(fn, [], abc, 6) for fn in ("path.basename", "path.dirname", "path.isabs", "path.normpath")]
    one += [sweep("path.abspath", [cwd], abc, 6), sweep("path.expanduser", [home], abc + ["~"], 5)]
    two = [sweep(fn, fixed, abc, 4, 2) for fn, fixed in (("path.join", []), ("path.relpath", [cwd]),
                                                          ("path.commonpath", []))]
    return [row(*r) for r in rows] + one + two


def shlex_vectors():
    ws, punct = hi_lex_settings()["whitespace"], hi_lex_settings()["punctuation_chars"]  # in each shlex.lex vector
    alphabet = ["a", " ", "\n", "'", '"', "\\", ";", "|", "#"]
    rows = [("shlex.split", ""), ("shlex.split", "a 'b c' \"d\\\"e\" f\\ g"), ("shlex.split", "'a"),
            ("shlex.split", "a\\"), ("shlex.split", "\"a\\b\\\\\""), ("shlex.split", "'' \"\" a''b"),
            ("shlex.lex", "a|b;;c\n&& (d)", ws, punct), ("shlex.lex", "a\tb\rc\n", ws, punct),
            ("shlex.lex", "\"a", ws, punct), ("shlex.quote", ""), ("shlex.quote", "a-b_c.d/e:f@g%h+i=j,k"),
            ("shlex.quote", "it's"), ("shlex.quote", "\xe9"), ("shlex.quote", "\U0001f600")]
    return [row(*r) for r in rows] + [sweep("shlex.split", [], alphabet, 5),
                                      sweep("shlex.lex", [ws, punct], alphabet, 5),
                                      sweep("shlex.quote", [], [chr(c) for c in range(0x80)], 1)]


TABLES = [json_vectors, text_vectors, path_vectors, shlex_vectors]


def vectors_text():
    body = [v for table in TABLES for v in table()]
    per_fn = {}
    for v in body:
        per_fn[v["fn"]] = per_fn.get(v["fn"], 0) + 1
    header = {"schema": "guard-twins/1", "count": len(body), "per_fn": per_fn, "hi_lex": hi_lex_settings()}
    return "".join(json.dumps(v, sort_keys=True) + "\n" for v in [header] + body)


def _settings_differ(was):
    """A line for each setting of _hi_lex that differs from the one the file's first line was written with."""
    now = hi_lex_settings()
    return [f"_hi_lex's setting {k} is {now.get(k)!r} in guard.py, the vectors were written with {was.get(k)!r}"
            for k in sorted(set(now) | set(was)) if now.get(k) != was.get(k)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("verb", choices=("write", "check"))
    args = ap.parse_args(argv)
    text = vectors_text()
    if args.verb == "write":
        VECTORS.parent.mkdir(exist_ok=True)
        with open(VECTORS, "w", encoding="ascii", newline="\n") as fh:  # Path.write_text takes newline from 3.10
            fh.write(text)
        print(f"written {VECTORS.name}: {text.count(chr(10)) - 1} vectors, {len(text)} bytes")
        return 0
    try:  # ValueError: not ASCII, a first line that is not JSON, or no hi_lex object on it
        old = VECTORS.read_text(encoding="ascii")
        was = json.loads(old.split("\n")[0])
        was = was.get("hi_lex") if isinstance(was, dict) else None
        if not isinstance(was, dict):
            raise ValueError("its first line holds no hi_lex object")
    except (OSError, ValueError) as exc:
        print(f"{VECTORS} cannot be read: {exc}", file=sys.stderr)
        return 1
    if old != text:
        for line in _settings_differ(was):
            print(line, file=sys.stderr)
        new_lines, old_lines = text.splitlines(), old.splitlines()
        for i in range(max(len(new_lines), len(old_lines))):
            a, b = (new_lines[i:i + 1] or [""])[0], (old_lines[i:i + 1] or [""])[0]
            if a != b:
                print(f"line {i + 1}: the file holds {b[:160]!r}, Python gives {a[:160]!r}", file=sys.stderr)
        print(f"the vectors are not what this Python gives: {WRITE}", file=sys.stderr)
        return 1
    print(f"check: {text.count(chr(10)) - 1} vectors, the file is what Python {sys.version.split()[0]} gives")
    return 0


if __name__ == "__main__":
    sys.exit(main())
