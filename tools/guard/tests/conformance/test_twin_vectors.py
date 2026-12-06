"""The vectors of the Rust twins (tracker item #140): they are what twin_vectors.py writes from this Python's own
functions, their first line counts them, and every function has a row and, outside the JSON writer, a sweep."""
import json
import os
import pathlib
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
TOOL = HERE / "twin_vectors.py"
VECTORS = HERE / "twins" / "vectors.jsonl"
WRITE = "python3 tools/guard/tests/conformance/twin_vectors.py write"


def _copy(tmp_path, old="", new=""):
    """The tool beside a copy of the guard (one change) and of the vectors, as it stands in the clone."""
    text = (HERE.parents[1] / "guard.py").read_text(encoding="utf-8")
    assert text.count(old) == 1 or not old, f"must stand exactly once: {old!r}"
    here = tmp_path / "guard" / "tests" / "conformance"
    (here / "twins").mkdir(parents=True)
    (tmp_path / "guard" / "guard.py").write_text(text.replace(old, new) if old else text, encoding="utf-8")
    (here / "twin_vectors.py").write_bytes(TOOL.read_bytes())
    (here / "twins" / "vectors.jsonl").write_bytes(VECTORS.read_bytes())
    return here


def _run(here, verb, home):
    env = dict(os.environ, HOME=str(home))
    return subprocess.run([sys.executable, str(here / "twin_vectors.py"), verb], capture_output=True, text=True,
                          timeout=120, env=env)


def _lines():
    lines = [json.loads(line) for line in VECTORS.read_text(encoding="ascii").splitlines()]
    return lines[0], lines[1:]


def test_the_vectors_are_what_this_python_writes():
    r = subprocess.run([sys.executable, str(TOOL), "check"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, f"the vectors are stale; run `{WRITE}`\n{r.stderr[-3000:]}"


def test_write_on_this_python_gives_the_committed_bytes(tmp_path):
    here = _copy(tmp_path)
    (here / "twins" / "vectors.jsonl").unlink()
    r = _run(here, "write", tmp_path / "writer-home")
    assert r.returncode == 0, r.stderr[-3000:]
    assert (here / "twins" / "vectors.jsonl").read_bytes() == VECTORS.read_bytes()


def test_a_null_home_is_no_home_and_the_writers_home_is_nowhere(tmp_path):
    home = tmp_path / "writer-home-planted"
    here = _copy(tmp_path)
    r = _run(here, "write", home)
    assert r.returncode == 0, r.stderr[-3000:]
    text = (here / "twins" / "vectors.jsonl").read_text(encoding="ascii")
    nulls = [v for v in map(json.loads, text.splitlines()[1:])
             if v["fn"] == "path.expanduser" and None in v.get("args", [])]
    assert nulls == [{"args": ["~", None], "fn": "path.expanduser", "needs": "pwd"}]  # the Rust twin's answer
    assert str(home) not in text and "writer-home" not in text


def test_a_changed_hi_lex_setting_fails_check_by_name(tmp_path):
    here = _copy(tmp_path, '    lex.commenters = ""\n', '    lex.commenters = "#"\n')
    r = _run(here, "check", tmp_path)
    assert r.returncode == 1
    assert "_hi_lex's setting commenters is '#'" in r.stderr, r.stderr[-3000:]


# the lexer in a form the reader does not read: (what is changed, its replacement, the line the exit names)
_C = '    lex.commenters = ""\n'
FORMS = {
    "a tuple assignment": ('    lex.whitespace_split = True\n' + _C,
                           '    lex.whitespace_split, lex.commenters = True, ""\n',
                           'lex.whitespace_split, lex.commenters = True, ""'),
    "an annotated assignment": (_C, '    lex.commenters: str = ""\n', 'lex.commenters: str = ""'),
    "setattr on the lexer": (_C, '    setattr(lex, "commenters", "")\n', 'setattr(lex, "commenters", "")'),
    "an augmented assignment": (_C, _C + '    lex.commenters += "#"\n', 'lex.commenters += "#"'),
    "del of an attribute": (_C, _C + "    del lex.commenters\n", "del lex.commenters"),
    "a for target": (_C, _C + '    for lex.commenters in ["#"]:\n        pass\n', 'for lex.commenters in ["#"]:'),
    "an alias then changed": (_C, _C + '    alias = lex\n    alias.commenters = "#"\n', "alias = lex"),
    "a method call": (_C, _C + '    lex.__setattr__("commenters", "#")\n', 'lex.__setattr__("commenters", "#")'),
    "passed to a helper": (_C, _C + "    _configure(lex)\n", "_configure(lex)"),
    "setattr with keywords only": (_C, '    setattr(**{"obj": lex, "name": "commenters", "value": ""})\n',
                                   'setattr(**{"obj": lex, "name": "commenters", "value": ""})'),
    "one attribute set twice": (_C, _C + '    lex.commenters = "#"\n', "lex.commenters is set twice"),
}


def _move(after, to):
    """(old, new) that moves _C, unchanged in value, to `to` placed after the first `after` that follows it."""
    text = (HERE.parents[1] / "guard.py").read_text(encoding="utf-8")
    start = text.index(_C)
    old = text[start:text.index(after, start) + len(after)]
    return old, old[len(_C):] + to


# a setting or the lexer's assignment where it does not always run before the lexer is read: (old, new, the line)
_L = "    lex = shlex.shlex(text, posix=True, punctuation_chars=_HI_PUNCT)\n"
_W = '    lex.whitespace = " \\t\\r"\n'
PLACES = {
    "a setting inside an if": (_C, '    if text:\n        lex.commenters = ""\n', 'lex.commenters = ""'),
    "a setting inside the try before the for": (*_move("    try:\n", '        lex.commenters = ""\n'),
                                                'lex.commenters = ""'),
    "a setting in a nested function with a parameter named like the lexer": (
        _C, '    def _later(lex):\n        lex.commenters = ""\n', 'lex.commenters = ""'),
    "a setting after the statement that holds the for": (*_move("        return None\n", _C), 'lex.commenters = ""'),
    "the lexer's assignment inside an if": (_L, "    if text:\n    " + _L, _L.strip()),
    "a setting before the lexer's assignment": (_L + _W, _W + _L, _W.strip()),
}


@pytest.mark.parametrize("name", sorted(PLACES))
def test_a_setting_that_does_not_always_run_before_the_lexer_is_read_exits_naming_it(tmp_path, name):
    old, new, line = PLACES[name]
    r = _run(_copy(tmp_path, old, new), "check", tmp_path)
    assert (r.returncode, "_hi_lex's setting" in r.stderr, "Traceback" in r.stderr) == (1, False, False), r.stderr
    assert "guard.py's _hi_lex configuration cannot be read" in r.stderr, r.stderr
    assert line in r.stderr, r.stderr


@pytest.mark.parametrize("name", sorted(FORMS))
def test_a_setting_in_a_form_the_reader_does_not_read_exits_naming_it(tmp_path, name):
    old, new, form = FORMS[name]
    r = _run(_copy(tmp_path, old, new), "check", tmp_path)
    assert (r.returncode, "_hi_lex's setting" in r.stderr, "Traceback" in r.stderr) == (1, False, False), r.stderr
    assert "guard.py's _hi_lex configuration cannot be read" in r.stderr, r.stderr
    assert form in r.stderr, r.stderr


# a vectors file check cannot read: (its text or None for no file, what the one line names)
UNREADABLE = {"missing": (None, "No such file"), "not JSON": (b"{\n", "Expecting"),
              "a hi_lex that is no object": (b'{"hi_lex": []}\n', "no hi_lex object"),
              "not ASCII": (b'{"hi_lex": {}}\n\xc3\xa9\n', "can't decode"),
              "a first line that is no object": (b"[]\n", "no hi_lex object")}


@pytest.mark.parametrize("name", sorted(UNREADABLE))
def test_check_of_a_vectors_file_it_cannot_read_is_one_line_and_exit_1(tmp_path, name):
    text, why = UNREADABLE[name]
    here = _copy(tmp_path)
    vectors = here / "twins" / "vectors.jsonl"
    if text is None:
        vectors.unlink()
    else:
        vectors.write_bytes(text)
    r = _run(here, "check", tmp_path)
    lines = r.stderr.splitlines()
    assert (r.returncode, len(lines), "Traceback" in r.stderr) == (1, 1, False), r.stderr[-3000:]
    assert "vectors.jsonl" in lines[0] and why in lines[0], lines[0]


def test_the_first_line_counts_the_file():
    header, body = _lines()
    per_fn = {}
    for v in body:
        per_fn[v["fn"]] = per_fn.get(v["fn"], 0) + 1
    assert (header["schema"], header["count"], header["per_fn"]) == ("guard-twins/1", len(body), per_fn)


def test_every_function_has_a_row_and_a_sweep_outside_the_json_writer():
    header, body = _lines()
    rows = {v["fn"] for v in body if "args" in v}
    swept = {v["fn"] for v in body if "alphabet" in v}
    assert sorted(set(header["per_fn"]) - rows) == []
    assert sorted(f for f in header["per_fn"] if not f.startswith("json.") and f not in swept) == []
