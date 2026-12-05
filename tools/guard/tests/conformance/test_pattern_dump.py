"""The dump of the guard's patterns (tracker item #140): it is what pattern_dump.py writes from guard.py now, and its
check names what a changed guard adds, moves or changes. The tool runs as a program; no guard is loaded here."""
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
TOOL = HERE / "pattern_dump.py"
DUMP = HERE / "patterns" / "patterns.jsonl"
GUARD = HERE.parent.parent / "guard.py"
WRITE = "python3 tools/guard/tests/conformance/pattern_dump.py write"
HARD = {"lookahead", "lookahead_neg", "lookbehind", "lookbehind_neg", "backref", "conditional"}


def _tool(*args):
    return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True, timeout=300)


def _records():
    return [json.loads(line) for line in DUMP.read_text(encoding="ascii").splitlines()[1:]]


def _check_copy(tmp_path, old, new):
    text = GUARD.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"must stand exactly once: {old!r}"
    copy = tmp_path / "guard.py"
    copy.write_text(text.replace(old, new), encoding="utf-8")
    return _tool("check", "--guard", str(copy))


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


def test_a_position_is_read_at_a_patterns_method_only():
    assert [r["id"] for r in _records() if ":re." in r["id"] and any(s["pos"] for s in r["sites"])] == []
    with_pos = {r["id"] for r in _records() if any(s["pos"] for s in r["sites"])}
    assert with_pos == {"_BOX_SHELL_RE", "_CASE_RE", "_ESAC_RE", "_GRAPHQL_TOKEN_RE", "_HEREDOC_RE"}


def test_a_leading_lookbehind_searched_from_a_position_fails_way_a(tmp_path):
    r = _check_copy(tmp_path, "if DELETE_RE.search(ev.command) or (", "if DELETE_RE.search(ev.command, 1) or (")
    assert r.returncode == 1
    assert "DELETE_RE: way A, a condition fails and no finding says so" in r.stderr
    assert "searches from a position and a lookbehind leads" in r.stdout
