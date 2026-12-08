"""The dump of the guard's patterns (tracker item #140): it is what pattern_dump.py writes from guard.py now, and its
check names what a changed guard adds, moves or changes. The tool runs as a program; no guard is loaded here."""
import json
import pathlib
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
TOOL = HERE / "pattern_dump.py"
DUMP = HERE / "patterns" / "patterns.jsonl"
GUARD = HERE.parent.parent / "guard.py"
WRITE = "python3 tools/guard/tests/conformance/pattern_dump.py write"
HARD = {"lookahead", "lookahead_neg", "lookbehind", "lookbehind_neg", "backref", "conditional"}
# what an end position changes (item #130): a lookahead, `$`, `\Z`, `\b` and `\B`, by the names the dump writes
ENDS = {"lookahead", "lookahead_neg", "at:AT_END", "at:AT_END_STRING", "at:AT_BOUNDARY", "at:AT_NON_BOUNDARY"}


def _tool(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, timeout=300)


def _records():
    return [json.loads(line) for line in DUMP.read_text(encoding="ascii").splitlines()[1:]]


def _copy(tmp_path, old, new):
    text = GUARD.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"must stand exactly once: {old!r}"
    copy = tmp_path / "guard.py"
    copy.write_text(text.replace(old, new), encoding="utf-8")
    return copy


def _check_copy(tmp_path, old, new):
    return _tool("check", "--guard", str(_copy(tmp_path, old, new)))


# the records build() gives for a file, in a process of their own (it loads the file)
_BUILD = ("import json, pathlib, sys; sys.path.insert(0, sys.argv[1]); import pattern_dump; "
          "print(json.dumps(pattern_dump.build(pathlib.Path(sys.argv[2]))[1]))")


def test_the_committed_dump_is_what_the_tool_writes_now():
    r = _tool("check")
    assert r.returncode == 0, f"the dump is stale or a check fails; run `{WRITE}`\n{r.stderr}"


def test_one_more_pattern_with_a_look_around_is_named(tmp_path):
    tail = GUARD.read_text(encoding="utf-8").splitlines(keepends=True)[-1]
    r = _check_copy(tmp_path, tail, tail + '_PLANTED_RE = re.compile(r"x(?=y)")\n')
    assert r.returncode == 1
    assert "_PLANTED_RE: in the guard, not in the dump" in r.stderr
    assert "_PLANTED_RE: a look-around, a backreference or a conditional, and no way" in r.stderr


def test_one_more_site_of_a_hand_pattern_is_named(tmp_path):
    tail = GUARD.read_text(encoding="utf-8").splitlines(keepends=True)[-1]
    r = _check_copy(tmp_path, tail, tail + "\n\ndef _planted(s):\n    return _CASE_RE.search(s)\n")
    assert r.returncode == 1
    assert "_CASE_RE: the site _planted:search:1" in r.stderr and "has no reads" in r.stderr


def test_one_changed_flag_is_named(tmp_path):
    r = _check_copy(tmp_path, r'(r"/approve(?![\w-])", re.IGNORECASE)', r'(r"/approve(?![\w-])")')
    assert r.returncode == 1
    assert "_APPROVE_START_RE: changed" in r.stderr


def test_one_inserted_line_is_reported_as_lines_only(tmp_path):
    r = _check_copy(tmp_path, "\nimport re\n", "\nimport re\n# planted\n")
    assert r.returncode == 1
    assert "only lines moved" in r.stderr
    assert ": changed" not in r.stderr


def test_the_hand_patterns_are_exactly_those_with_a_look_around_a_backreference_or_a_conditional():
    hand = {r["id"] for r in _records() if r["way"] != "direct"}
    hard = {r["id"] for r in _records() if HARD & set(r["features"])}
    assert hand == hard


def test_every_record_has_a_site():
    assert [r["id"] for r in _records() if not r["sites"]] == []


_TAIL = "\n\ndef _planted(s, rx, words):\n    return "
# (what is changed, its replacement or None to append, exit code, what standard error names); each a rule of check
PLANTED = {
    "an assertion moved inside": ('(r"/approve(?![\\w-])"', '(r"/appr(?![\\w-])ove"', 1,
                                  "_APPROVE_START_RE: way A, a condition fails and no finding says so"),
    "a call of no pattern": (None, _TAIL + "rx.search(s)\n", 1, "`rx.search` belongs to no pattern"),
    "a built call, no recipe": (None, _TAIL + 're.search("x" + re.escape(s), s)\n', 1,
                                "a pattern built at run time has no recipe (_planted)"),
    "a hand pattern, its assertion gone": ('(r"/approve(?![\\w-])"', '(r"/approve"', 1,
                                           "_APPROVE_START_RE: way A but nothing a hand translation is for"),
    "a pattern with no site": (None, '\n_PLANTED_RE = re.compile(r"x")\n', 1, "_PLANTED_RE: no site"),
    "a pattern in a list in a function": (None, _TAIL + "[_CASE_RE]\n", 1,
                                          "_CASE_RE is reached through a value the tool does not follow"),
    "a bound method handed on": (None, _TAIL + "list(map(_CASE_RE.match, words))\n", 1,
                                 "_CASE_RE is reached through a value the tool does not follow"),
    "re.search in a module-level lambda": (None, '\n_PLANTED = lambda s: re.search(r"x", s)\n', 1,
                                           "re.search outside every def is a call the tool does not follow"),
    "re.compile in a module-level lambda": (None, '\n_PLANTED = lambda: re.compile(r"x")\n', 1,
                                            "re.compile outside every def is a call the tool does not follow"),
    "two compile calls for one name": (None, '\n_PLANTED_RE = re.compile(r"x") if VERSION else re.compile(r"y")\n',
                                       2, "_PLANTED_RE: the tool cannot tell which compile call in the file made it"),
    "one more protected branch in DEFAULTS": ('"protected_branches": ["main"],', '"protected_branches": ["main", '
                                              '"planted"],', 1, "the built patterns' values are"),
}


@pytest.mark.parametrize("name", sorted(PLANTED))
def test_a_planted_change_fails_check_by_name(tmp_path, name):
    old, new, code, needle = PLANTED[name]
    if old is None:
        old = GUARD.read_text(encoding="utf-8").splitlines(keepends=True)[-1]
        new = old + new
    r = _check_copy(tmp_path, old, new)
    assert (r.returncode, needle in r.stderr, "Traceback" in r.stderr) == (code, True, False), r.stderr[-2000:]


def test_a_groups_inline_flag_is_a_feature():
    assert [r["id"] for r in _records() if "inline:IGNORECASE" in r["features"]] == ["_GLOBAL_CONFIG_RE"]


def test_the_white_space_forms_count_as_no_argument(tmp_path):
    text = GUARD.read_text(encoding="utf-8")
    first = text.count("\n") + 4  # two blank lines and the def before it
    copy = tmp_path / "guard.py"
    copy.write_text(text + "\n\ndef _planted(s):\n    a = s.split(None, 1)\n    b = s.strip(None)\n"
                    "    return s.split(sep=None), a, b\n", encoding="utf-8")
    r = _tool("inventory", "--guard", str(copy))
    assert r.returncode == 0, r.stderr
    rows = {int(n): row.split(" | ")[1] for row in r.stdout.splitlines() if row.startswith("text |")
            for n in row.split(" | lines ")[1].split(", ")}
    assert [rows[n] for n in range(first, first + 3)] == [
        ".split no argument maxsplit", ".strip no argument", ".split no argument"]


def test_a_position_is_read_at_a_patterns_method_only():
    assert [r["id"] for r in _records() if ":re." in r["id"] and any(s["pos"] for s in r["sites"])] == []
    with_pos = {r["id"] for r in _records() if any(s["pos"] for s in r["sites"])}
    # item #130: _BRACE_SEQ_RE.fullmatch(word, lo, hi), a pattern with no look-around, anchor or word boundary
    assert with_pos == {"_BOX_SHELL_RE", "_BRACE_SEQ_RE", "_CASE_RE", "_ESAC_RE", "_GRAPHQL_TOKEN_RE", "_HEREDOC_RE"}
    # with an end position the text ends there for a lookahead, `$`, `\Z`, `\b` and `\B`, and way A checks only
    # the lookahead: each pattern read with one is named here, and none of them may hold any of the five
    with_endpos = [r for r in _records() if any(s.get("endpos") for s in r["sites"])]
    assert {r["id"] for r in with_endpos} == {"_BRACE_SEQ_RE"}
    assert [r["id"] for r in with_endpos if ENDS & set(r["features"])] == []


def test_a_leading_lookbehind_searched_from_a_position_fails_way_a(tmp_path):
    r = _check_copy(tmp_path, "if DELETE_RE.search(ev.command) or (", "if DELETE_RE.search(ev.command, 1) or (")
    assert r.returncode == 1
    assert "DELETE_RE: way A, a condition fails and no finding says so" in r.stderr
    assert "searches from a position and a lookbehind leads" in r.stdout


def test_an_endpos_before_an_ending_lookahead_fails_way_a(tmp_path):
    r = _check_copy(tmp_path, "_APPROVE_START_RE.match(line.strip())", "_APPROVE_START_RE.match(line.strip(), 0, 5)")
    assert r.returncode == 1
    assert "_APPROVE_START_RE: way A, a condition fails and no finding says so" in r.stderr
    assert "has an endpos and a lookahead ends the pattern" in r.stdout


def test_a_global_inline_flag_is_a_feature_and_the_implicit_unicode_is_not(tmp_path):
    tail = GUARD.read_text(encoding="utf-8").splitlines(keepends=True)[-1]
    planted = '\n_PLANTED_I_RE = re.compile(r"(?i)x")\n_PLANTED_A_RE = re.compile(r"(?a)x")\n'
    copy = _copy(tmp_path, tail, tail + planted)
    r = subprocess.run([sys.executable, "-c", _BUILD, str(HERE), str(copy)], capture_output=True, text=True,
                       timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    features = {rec["id"]: [f for f in rec["features"] if f.startswith("inline:")] for rec in json.loads(r.stdout)}
    assert (features["_PLANTED_I_RE"], features["_PLANTED_A_RE"]) == (["inline:IGNORECASE"], ["inline:ASCII"])


def test_the_names_of_what_an_end_position_changes_are_the_dumps(tmp_path):
    tail = GUARD.read_text(encoding="utf-8").splitlines(keepends=True)[-1]
    planted = "\n" + r'_PLANTED_END_RE = re.compile(r"(?=a)(?!b)\b\B$\Z")' + "\n"
    copy = _copy(tmp_path, tail, tail + planted)
    r = subprocess.run([sys.executable, "-c", _BUILD, str(HERE), str(copy)], capture_output=True, text=True,
                       timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    assert {rec["id"]: set(rec["features"]) for rec in json.loads(r.stdout)}["_PLANTED_END_RE"] == ENDS


@pytest.mark.parametrize("text", [None, b"def (\n", b"x = '\xff'\n"])
def test_inventory_of_a_missing_or_unparsable_file_is_one_line_and_exit_2(tmp_path, text):
    copy = tmp_path / "guard.py"
    if text is not None:
        copy.write_bytes(text)
    r = _tool("inventory", "--guard", str(copy))
    assert (r.returncode, len(r.stderr.splitlines()), "Traceback" in r.stderr) == (2, 1, False), r.stderr[-2000:]


@pytest.mark.parametrize("text", [None, b"def (\n", b"x = '\xff'\n"])
def test_check_of_a_missing_or_unparsable_file_is_one_line_and_exit_2(tmp_path, text):
    copy = tmp_path / "guard.py"
    if text is not None:
        copy.write_bytes(text)
    r = _tool("check", "--guard", str(copy))
    assert (r.returncode, len(r.stderr.splitlines()), "Traceback" in r.stderr) == (2, 1, False), r.stderr[-2000:]
    assert "cannot be read" in r.stderr, r.stderr[-2000:]


# inventory's own logic raising, in a process of its own: its ValueError reaches the caller, not Fail
_INVENTORY_RAISES = ("import pathlib, sys; sys.path.insert(0, sys.argv[1]); import pattern_dump as p\n"
                     "def planted(_source): raise ValueError('planted in inventory')\n"
                     "p.inventory = planted\n"
                     "try:\n    p.inventory_rows(p.GUARD)\n"
                     "except ValueError as exc:\n    print(type(exc).__name__, exc)\n"
                     "except p.Fail as exc:\n    print('Fail', exc)\n")


def test_a_value_error_of_inventory_itself_is_not_turned_into_exit_2():
    r = subprocess.run([sys.executable, "-c", _INVENTORY_RAISES, str(HERE)], capture_output=True, text=True,
                       timeout=300)
    assert (r.returncode, r.stdout) == (0, "ValueError planted in inventory\n"), r.stdout + r.stderr[-2000:]


# write in a process of its own, into the folder argv[2] instead of the clone's dump
_WRITE_INTO = ("import pathlib, sys; sys.path.insert(0, sys.argv[1]); import pattern_dump as p; "
               "p.ROOT = pathlib.Path(sys.argv[2]); p.DUMP = p.ROOT / 'patterns.jsonl'; sys.exit(p.main(['write']))")


def test_write_on_this_python_gives_the_committed_bytes(tmp_path):
    r = subprocess.run([sys.executable, "-c", _WRITE_INTO, str(HERE), str(tmp_path)], capture_output=True, text=True,
                       timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    assert (tmp_path / "patterns.jsonl").read_bytes() == DUMP.read_bytes()
