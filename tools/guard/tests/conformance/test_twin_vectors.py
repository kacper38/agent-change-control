"""The vectors of the Rust twins (tracker item #140): they are what twin_vectors.py writes from this Python's own
functions, their first line counts them, and every function has a row and, outside the JSON writer, a sweep."""
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
TOOL = HERE / "twin_vectors.py"
VECTORS = HERE / "twins" / "vectors.jsonl"
WRITE = "python3 tools/guard/tests/conformance/twin_vectors.py write"


def _lines():
    lines = [json.loads(line) for line in VECTORS.read_text(encoding="ascii").splitlines()]
    return lines[0], lines[1:]


def test_the_vectors_are_what_this_python_writes():
    r = subprocess.run([sys.executable, str(TOOL), "check"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, f"the vectors are stale; run `{WRITE}`\n{r.stderr[-3000:]}"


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
