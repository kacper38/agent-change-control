"""secret-scan: secrets in the lines a range of commits adds, for the job `guards` (item #146, plan rev 4, row 4.6).

No line of this file holds a token-shaped value: each one is built from parts when the test runs, and the canary
gets fresh hexadecimal digits each time."""
import importlib.util
import io
import json
import os
import pathlib
import re
import secrets
import stat
import subprocess

import pytest

HERE = pathlib.Path(__file__).resolve().parent
EGRESS_TESTS = HERE.parents[1] / "egress" / "tests" / "test_egress_screen.py"
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1")


def _load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def ss():
    return _load("secret_scan", HERE.parent / "secret_scan.py")


@pytest.fixture(scope="module")
def egress():
    return _load("egress_screen", HERE.parents[1] / "egress" / "egress_screen.py")


@pytest.fixture(autouse=True)
def _git_env(monkeypatch):
    for k in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(k)
    for k, v in ENV.items():
        if k.startswith("GIT_"):
            monkeypatch.setenv(k, v)


def canary() -> str:
    return "acc-" + "canary-" + secrets.token_hex(16)


def shape(value: str) -> str:
    return "".join("a" if c.islower() else "A" if c.isupper() else "0" if c.isdigit() else c for c in value)


# (pattern, line, the text the pattern matches); every value is put together here, at run time
FOUND = [
    ("private-key", "-----BEGIN " + "RSA PRIVATE KEY-----", "-----BEGIN " + "RSA PRIVATE KEY-----"),
    ("github-token", "token = " + "gh" + "p_" + "A1b2" * 9, "gh" + "p_" + "A1b2" * 9),
    ("azure-devops-pat", "AZURE_DEVOPS_EXT_PAT=" + "Ab3x" * 19 + "AZ" + "DO" + "Q7rT",
     "Ab3x" * 19 + "AZ" + "DO" + "Q7rT"),
    ("basic-auth-header", "Authorization: " + "Basic " + "QmFz" * 12, "Basic " + "QmFz" * 12),
    ("aws-key", "aws_access_key_id = " + "AK" + "IA" + "Q7R2" * 4, "AK" + "IA" + "Q7R2" * 4),
    ("openai-anthropic-key", "key: " + "sk" + "-ant-" + "a1B2" * 6, "sk" + "-ant-" + "a1B2" * 6),
    ("slack-token", "SLACK=" + "xo" + "xb-" + "1234567890-abcdef", "xo" + "xb-" + "1234567890-abcdef"),
    ("huggingface-token", "HF=" + "hf" + "_" + "Ab1" * 11, "hf" + "_" + "Ab1" * 11),
    ("npm-token", "NPM_TOKEN=" + "np" + "m_" + "a1B2" * 9, "np" + "m_" + "a1B2" * 9),
    ("gitlab-token", "GL=" + "gl" + "pat-" + "a1B2" * 5, "gl" + "pat-" + "a1B2" * 5),
    ("google-api-key", "key=" + "AI" + "za" + "Sy" + "Ab3" * 11, "AI" + "za" + "Sy" + "Ab3" * 11),
    ("age-secret-key", "AGE-SECRET" + "-KEY-1" + "QPZRY9X8" * 3, "AGE-SECRET" + "-KEY-1" + "QPZRY9X8" * 3),
    ("jwt", "Bearer " + "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiIxMjM0NTY3ODkwIn0" + "."
     + "d0zjgNryP4J3jVmNHl0w5N",
     "eyJ" + "hbGciOiJIUzI1NiJ9" + ".eyJ" + "zdWIiOiIxMjM0NTY3ODkwIn0" + "." + "d0zjgNryP4J3jVmNHl0w5N"),
    ("azure-account-key", "DefaultEndpointsProtocol=https;" + "Account" + "Key=" + "B1c2" * 11 + ";",
     "Account" + "Key=" + "B1c2" * 11),
    ("connection-string", "DATABASE_URL=" + "postgres" + "://app:s3cr3t@" + "db.internal/app",
     "postgres" + "://app:s3cr3t@"),
    ("assignment", "api_key = '" + "Zx9kQ2" * 4 + "'", "api_key = '" + "Zx9kQ2" * 4),
]
CANARY = canary()
FOUND.append(("canary", "planted: " + CANARY, CANARY))
IDS = [row[0] for row in FOUND]


# a. found
def test_every_pattern_of_the_table_has_a_row(ss, egress):
    assert IDS == [name for name, _ in egress.SECRET_RES] + ["canary"]
    assert [name for name, _ in ss.PATTERNS] == IDS


@pytest.mark.parametrize("name, line, value", FOUND, ids=IDS)
def test_found(ss, name, line, value):
    assert (name, value) in ss.hits(line)


# b. not found
CLEAN = [
    "API_KEY=${API_KEY}", "password: <redacted>", "token = $TOKEN", "the api key is stored in the vault",
    "git diff --stat", "AKIAI is a prefix mentioned in docs", "PRIVATE KEY material never enters the repo",
    "commit 2a485d36f1b73f1de026be16d72ab26b1ff2f49a",
    "image: ghcr.io/o/app@sha256:" + "0123456789abcdef" * 4,
    "      - uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6",
    "id: 123e4567-e89b-12d3-a456-426614174000",
    "acc-canary-", "the canary matches acc-canary-[0-9a-f]{32}",
    "risk-" + "assessment-of-the-box-toolchain", "handover-task-" + "page-and-dashboard-2026-11-21",
]


@pytest.mark.parametrize("text", CLEAN)
def test_not_found(ss, text):
    assert ss.hits(text) == []


def test_the_egress_tests_lines_that_build_a_value_are_plain_text(ss):
    lines = EGRESS_TESTS.read_text(encoding="utf-8").splitlines()
    assert any('" + "' in ln for ln in lines)
    assert [(n, ss.hits(ln)) for n, ln in enumerate(lines, 1) if ss.hits(ln)] == []


# Calibration (from the clone's oldest commit to 2a485d3): the shapes of the eight findings in which the table,
# un-narrowed, took `sk-` inside a word for a key (in tools/rs/vendor/memchr-2.8.3/src/vector.rs, two files of
# evidence/2026-11-28-rust-toolchain/ and DECISIONS.md). Each row is a letter before `sk` and then that shape.
CALIBRATION = [
    "aa-aaaaaaaaaaaaa-aa-aaa-aaaa", "aa-000-aaaaaaa-aaaaa-aaa-aaaa-aa", "aa-000-aaaaa-0-000-0-aaaaa",
    "aa-000-aaaaaa-aaaaa-aaaaa", "aa-000-aaaaa-aaa-aaaaa-aaaaa", "aa-Aaaaa-aaa-aaaaa-aaaaaa",
    "aa-Aaaa-aaa-aaaaa-aaaaaa", "aa-aaaaaa-0000-00-00-aaaaaa-aaa",
]


@pytest.mark.parametrize("found", CALIBRATION)
def test_a_name_with_sk_inside_a_word_is_no_key(ss, egress, found):
    text = "see the ta" + "sk" + found[2:].replace("a", "x").replace("A", "X").replace("0", "1") + " file"
    assert dict(egress.SECRET_RES)["openai-anthropic-key"].search(text), "the un-narrowed table finds it"
    assert ss.hits(text) == []


# The narrowing is the calibration's, for one pattern only. Before a value: a letter, an escape written as two
# characters (backslash and n) and a percent code (a one-line PEM bundle, `Bearer%20...`, `key%3D...`).
ESCAPE_N = "\\" + "n"
BEFORE = {"letter": "x", "escape": ESCAPE_N, "percent-20": "%20", "percent-3D": "%3D"}
# These four bound their match in the table itself (tools/egress/egress_screen.py): the scan takes them as they are.
SELF_BOUNDED = {"azure-devops-pat", "basic-auth-header", "connection-string", "assignment"}
UNNARROWED = [row for row in FOUND if row[0] not in SELF_BOUNDED | {"openai-anthropic-key"}]


def test_only_the_calibrated_pattern_is_narrowed(ss, egress):
    table = dict(egress.SECRET_RES)
    changed = [name for name, rx in ss.PATTERNS if name in table and rx.pattern != table[name].pattern]
    assert changed == ["openai-anthropic-key"]


@pytest.mark.parametrize("before", BEFORE.values(), ids=BEFORE.keys())
@pytest.mark.parametrize("name, line, value", UNNARROWED, ids=[row[0] for row in UNNARROWED])
def test_a_value_directly_after_a_letter_an_escape_or_a_percent_code_is_found(ss, name, line, value, before):
    assert (name, value) in ss.hits("text" + before + value + " more")


KEY = FOUND[5][2]  # the openai-anthropic-key row's value
KEY_BEFORE = {"escape-n": ESCAPE_N, "escape-r": "\\" + "r", "escape-t": "\\" + "t", "percent-20": "%20",
              "percent-3D": "%3D", "space": "key ", "quote": "'", "double-quote": '"',
              # a double quote as a JSON or C escape, written as text: a backslash, then u0022 or x22 (.NET's default)
              "escape-u0022": "\\" + "u" + "0022", "escape-x22": "\\" + "x" + "22",
              # forms that end in a letter, in both cases: the narrowing must not read them as a word
              "percent-3d": "%" + "3d", "escape-u003D": "\\" + "u" + "003D", "escape-u003d": "\\" + "u" + "003d",
              "escape-x3D": "\\" + "x" + "3D", "escape-x3d": "\\" + "x" + "3d"}


@pytest.mark.parametrize("before", KEY_BEFORE.values(), ids=KEY_BEFORE.keys())
def test_a_key_after_an_escape_a_percent_code_a_space_or_a_quote_is_found(ss, before):
    assert ("openai-anthropic-key", KEY) in ss.hits("text" + before + KEY)


def test_a_key_directly_after_a_letter_is_still_no_finding(ss):
    assert ss.hits("ta" + KEY) == []


# Today's answer, pinned: the four self-bounded patterns miss a value right after a letter, an escape or a percent
# code. Item #154 changes their boundaries in the table; when it does, these rows fail and ask for an update.
SELF_BOUNDED_ROWS = [row for row in FOUND if row[0] in SELF_BOUNDED]
GAP_BEFORE = {k: BEFORE[k] for k in ("letter", "escape", "percent-20")}


@pytest.mark.parametrize("before", GAP_BEFORE.values(), ids=GAP_BEFORE.keys())
@pytest.mark.parametrize("name, line, value", SELF_BOUNDED_ROWS, ids=[row[0] for row in SELF_BOUNDED_ROWS])
def test_item_154_a_self_bounded_value_after_a_letter_an_escape_or_a_percent_code_is_not_found(
        ss, name, line, value, before):
    found = [n for n, _ in ss.hits("text" + before + value + " more")]
    assert name not in found, "item #154 changed the table's boundaries: update this row and DECISIONS.md"


def test_item_154_the_pin_holds_the_four_self_bounded_patterns():
    # an empty parametrize list would skip the pin above, not fail it
    names = [row[0] for row in SELF_BOUNDED_ROWS]
    assert names == ["azure-devops-pat", "basic-auth-header", "connection-string", "assignment"]


# c. a range, in a repository of the test's own
def git(repo: pathlib.Path, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env=ENV)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def make_repo(path: pathlib.Path) -> pathlib.Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "t")
    git(path, "config", "commit.gpgsign", "false")
    return path


def commit(repo: pathlib.Path, files: dict, message: str = "change") -> str:
    """Write (str or bytes) or delete (None) the files, commit everything; the new commit's name."""
    for name, body in files.items():
        p = repo / name
        if body is None:
            p.unlink()
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(body, bytes):
            p.write_bytes(body)
        else:
            p.write_text(body, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    r = make_repo(tmp_path / "repo")
    monkeypatch.chdir(r)
    return r


def run(ss, *argv: str, env=None):
    out, err = io.StringIO(), io.StringIO()
    code = ss.main(list(argv), out=out, err=err, env=env)
    return code, out.getvalue(), err.getvalue()


SECRET = FOUND[1][1]  # the github-token row's line
SECRET_SHAPE = shape(FOUND[1][2])


def test_a_line_added_and_taken_out_again_is_found_under_the_first_commit(ss, repo):
    base = commit(repo, {"README": "x\n"})
    first = commit(repo, {"f.txt": "a\n" + SECRET + "\n"})
    last = commit(repo, {"f.txt": "a\n"})
    code, out, _ = run(ss, "range", f"{base}..{last}")
    assert code == 1
    assert out.splitlines() == [f"{first} f.txt:2: github-token: {SECRET_SHAPE}"]


def test_a_value_in_a_commit_message_is_found(ss, repo):
    base = commit(repo, {"README": "x\n"})
    c = commit(repo, {"f.txt": "a\n"}, "add a\n\nthe deploy used " + SECRET + "\n")
    code, out, _ = run(ss, "range", f"{base}..{c}")
    assert code == 1 and out.splitlines() == [f"{c} (message):3: github-token: {SECRET_SHAPE}"]


def test_a_deleted_files_lines_are_no_finding(ss, repo):
    base = commit(repo, {"f.txt": SECRET + "\n", "README": "x\n"})
    c = commit(repo, {"f.txt": None})
    assert run(ss, "range", f"{base}..{c}")[:2] == (0, "")


def test_a_file_renamed_without_a_change_is_no_finding(ss, repo):
    base = commit(repo, {"f.txt": SECRET + "\nand some more text to make the rename plain\n"})
    git(repo, "mv", "f.txt", "g.txt")
    c = commit(repo, {})
    assert run(ss, "range", f"{base}..{c}")[:2] == (0, "")


def test_a_binary_file_is_skipped_and_counted(ss, repo):
    base = commit(repo, {"README": "x\n"})
    c = commit(repo, {"blob.bin": b"\x00\x01\x02\n" + SECRET.encode() + b"\n"})
    code, out, err = run(ss, "range", f"{base}..{c}")
    assert (code, out) == (0, "") and "2 binary file(s) skipped" in err  # once per commit, once in the range


def test_a_path_with_a_space_and_a_non_ascii_letter_is_readable(ss, repo):
    base = commit(repo, {"README": "x\n"})
    c = commit(repo, {"dir with space/zażółć.txt": SECRET + "\n"})
    code, out, _ = run(ss, "range", f"{base}..{c}")
    assert code == 1 and out.splitlines() == [f"{c} dir with space/zażółć.txt:1: github-token: {SECRET_SHAPE}"]


def test_a_path_git_quotes_is_decoded_and_its_control_characters_shown_as_a_question_mark(ss, repo):
    base = commit(repo, {"README": "x\n"})
    value = canary()
    c = commit(repo, {'tab\there "quoted".txt': value + "\n"})
    code, out, err = run(ss, "range", f"{base}..{c}")
    assert code == 1 and out.splitlines() == [f'{c} tab?here "quoted".txt:1: canary: {shape(value)}']
    assert value not in out + err


def test_a_line_a_merge_commit_adds_is_found(ss, repo):
    base = commit(repo, {"a.txt": "a\n", "b.txt": "b\n"})
    git(repo, "switch", "-q", "-c", "feat")
    commit(repo, {"a.txt": "a2\n"})
    git(repo, "switch", "-q", "main")
    commit(repo, {"b.txt": "b2\n"})
    git(repo, "merge", "-q", "--no-ff", "--no-commit", "feat")
    merge = commit(repo, {"c.txt": SECRET + "\n"}, "merge feat")
    assert len(git(repo, "rev-list", "--parents", "-n", "1", merge).split()) == 3
    code, out, _ = run(ss, "range", f"{base}..{merge}")
    assert code == 1 and out.splitlines() == [f"{merge} c.txt:1: github-token: {SECRET_SHAPE}"]


def test_a_line_the_base_holds_is_not_found_when_a_merge_brings_it_in(ss, repo):
    commit(repo, {"a.txt": "a\n"})
    git(repo, "switch", "-q", "-c", "feat")
    commit(repo, {"f.txt": "feature\n"})
    git(repo, "switch", "-q", "main")
    base = commit(repo, {"s.txt": SECRET + "\n"})
    git(repo, "switch", "-q", "feat")
    git(repo, "merge", "-q", "--no-ff", "--no-edit", "main")
    head = git(repo, "rev-parse", "HEAD")
    code, out, err = run(ss, "range", f"{base}..{head}")
    assert (code, out) == (0, ""), err


def test_the_line_number_is_the_new_files(ss, repo):
    base = commit(repo, {"f.txt": "".join(f"line {i}\n" for i in range(1, 11))})
    lines = [f"line {i}\n" for i in range(4, 7)] + [SECRET + "\n"] + [f"line {i}\n" for i in range(7, 11)]
    c = commit(repo, {"f.txt": "".join(lines)})
    code, out, _ = run(ss, "range", f"{base}..{c}")
    assert code == 1 and out.splitlines() == [f"{c} f.txt:4: github-token: {SECRET_SHAPE}"]


def conflicted_merge(repo: pathlib.Path) -> str:
    """main and feat each change a.txt; `git merge feat` on main stops at the conflict. The base's name."""
    base = commit(repo, {"a.txt": "a\n"})
    git(repo, "switch", "-q", "-c", "feat")
    commit(repo, {"a.txt": "feat\n"})
    git(repo, "switch", "-q", "main")
    commit(repo, {"a.txt": "main\n"})
    r = subprocess.run(["git", "merge", "-q", "feat"], cwd=repo, capture_output=True, text=True, env=ENV)
    assert r.returncode == 1 and "CONFLICT" in r.stdout + r.stderr
    return base


def test_a_line_a_merge_resolution_adds_and_a_later_commit_removes_is_found_under_the_merge(ss, repo):
    base = conflicted_merge(repo)
    merge = commit(repo, {"a.txt": "feat\n" + SECRET + "\n"}, "merge feat")
    last = commit(repo, {"a.txt": "feat\n"})
    assert len(git(repo, "rev-list", "--parents", "-n", "1", merge).split()) == 3
    code, out, err = run(ss, "range", f"{base}..{last}")
    assert code == 1 and out.splitlines() == [f"{merge} a.txt:2: github-token: {SECRET_SHAPE}"], err


def test_a_value_in_a_merge_commits_message_is_found(ss, repo):
    base = conflicted_merge(repo)
    merge = commit(repo, {"a.txt": "feat\n"}, "merge feat\n\nresolved with " + SECRET + "\n")
    code, out, err = run(ss, "range", f"{base}..{merge}")
    assert code == 1 and out.splitlines() == [f"{merge} (message):3: github-token: {SECRET_SHAPE}"], err


def test_a_clean_merge_adds_no_finding_of_its_own_and_no_line_twice(ss, repo):
    base = commit(repo, {"README": "x\n"})
    git(repo, "switch", "-q", "-c", "feat")
    on_feat = commit(repo, {"f.txt": SECRET + "\n"})
    git(repo, "switch", "-q", "main")
    on_main = commit(repo, {"g.txt": "a\n" + SECRET + "\n"})
    git(repo, "merge", "-q", "--no-ff", "--no-edit", "feat")
    merge = git(repo, "rev-parse", "HEAD")
    code, out, err = run(ss, "range", f"{base}..{merge}")
    assert code == 1 and sorted(out.splitlines()) == sorted([f"{on_feat} f.txt:1: github-token: {SECRET_SHAPE}",
                                                             f"{on_main} g.txt:2: github-token: {SECRET_SHAPE}"])
    assert "3 commit(s)" in err  # the merge is read too


def test_an_octopus_merge_is_a_range_not_read(ss, repo):
    base = commit(repo, {"README": "x\n"})
    for name in ("one", "two"):
        git(repo, "switch", "-q", "-c", name, base)
        commit(repo, {name + ".txt": name + "\n"})
    git(repo, "switch", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "--no-edit", "one", "two")
    head = git(repo, "rev-parse", "HEAD")
    assert len(git(repo, "rev-list", "--parents", "-n", "1", head).split()) == 4
    code, out, err = run(ss, "range", f"{base}..{head}")
    assert code == 2 and out.splitlines() == [f"{head} (octopus merge, 3 parents): its own lines were not read"]
    assert_octopus_err(err, [head], found=False)


def assert_octopus_err(err: str, octopi: list, found: bool) -> None:
    """The stderr line names the octopus merges, says only their own lines were not read, and ends on the findings."""
    lines = [ln for ln in err.splitlines() if "octopus" in ln]
    assert len(lines) == 1 and all(c in lines[0] for c in octopi), err
    assert "their own lines were not read" in lines[0] and "the range was not read" not in err, err
    ending = "exit 2, the findings above stand" if found else "exit 2, no finding in the lines read"
    assert lines[0].endswith(ending), err


def test_an_octopus_merge_does_not_hide_the_ranges_other_findings(ss, repo):
    base = commit(repo, {"README": "x\n"})
    first = commit(repo, {"f.txt": SECRET + "\n"})
    for name in ("one", "two"):
        git(repo, "switch", "-q", "-c", name, first)
        commit(repo, {name + ".txt": name + "\n"})
    git(repo, "switch", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "--no-edit", "one", "two")
    octopus = git(repo, "rev-parse", "HEAD")
    later_line, later_value = FOUND[4][1], FOUND[4][2]  # the aws-key row
    last = commit(repo, {"g.txt": later_line + "\n"})
    code, out, err = run(ss, "range", f"{base}..{last}")
    assert code == 2 and out.splitlines() == [
        f"{first} f.txt:1: github-token: {SECRET_SHAPE}",
        f"{last} g.txt:1: aws-key: {shape(later_value)}",
        f"{octopus} (octopus merge, 3 parents): its own lines were not read"], err
    assert "revoke it first" in err
    assert_octopus_err(err, [octopus], found=True)


def test_one_value_on_two_lines_of_one_commit_is_two_findings(ss, repo):
    base = commit(repo, {"README": "x\n"})
    c = commit(repo, {"f.txt": SECRET + "\nbetween\n" + SECRET + "\n"})
    code, out, _ = run(ss, "range", f"{base}..{c}")
    assert code == 1 and out.splitlines() == [f"{c} f.txt:1: github-token: {SECRET_SHAPE}",
                                              f"{c} f.txt:3: github-token: {SECRET_SHAPE}"]


def test_the_same_value_again_in_a_later_commit_is_found_under_that_commit(ss, repo):
    base = commit(repo, {"README": "x\n"})
    first = commit(repo, {"f.txt": SECRET + "\n"})
    again = commit(repo, {"f.txt": SECRET + "\n" + SECRET + "\n"})
    code, out, _ = run(ss, "range", f"{base}..{again}")
    assert code == 1 and out.splitlines() == [f"{first} f.txt:1: github-token: {SECRET_SHAPE}",
                                              f"{again} f.txt:2: github-token: {SECRET_SHAPE}"]


def test_the_whole_range_pass_adds_nothing_a_commit_read_found(ss, repo):
    base = commit(repo, {"README": "x\n"})
    first = commit(repo, {"f.txt": SECRET + "\n"})
    moved = commit(repo, {"f.txt": "a line above\n" + SECRET + "\n"})  # the value now stands on line 2
    code, out, _ = run(ss, "range", f"{base}..{moved}")
    assert code == 1 and out.splitlines() == [f"{first} f.txt:1: github-token: {SECRET_SHAPE}"]


# d. verbs and exit codes
def test_range_exit_codes(ss, repo):
    base = commit(repo, {"README": "x\n"})
    clean = commit(repo, {"f.txt": "nothing to see\n"})
    dirty = commit(repo, {"g.txt": SECRET + "\n"})
    code, out, err = run(ss, "range", f"{base}..{clean}")
    assert (code, out) == (0, "") and "0 finding(s)" in err
    assert run(ss, "range", f"{base}..{dirty}")[0] == 1
    for bad in ("nosuch..HEAD", f"{base}..{'1' * 40}", base, f"{base}...{clean}"):
        code, out, err = run(ss, "range", bad)
        assert (code, out) == (2, "") and err, bad
    assert run(ss, "range")[0] == 2


def ci_env(**kw) -> dict:
    return {k: v for k, v in kw.items() if v is not None}


def test_ci_reads_the_range_of_its_event(ss, repo):
    base = commit(repo, {"README": "x\n"})
    clean = commit(repo, {"f.txt": "nothing to see\n"})
    dirty = commit(repo, {"g.txt": SECRET + "\n"})
    assert run(ss, "ci", env=ci_env(EVENT="pull_request", PR_BASE=base, PR_HEAD=dirty))[0] == 1
    assert run(ss, "ci", env=ci_env(EVENT="pull_request", PR_BASE=base, PR_HEAD=clean))[0] == 0
    assert run(ss, "ci", env=ci_env(EVENT="push", PUSH_BEFORE=base, PUSH_AFTER=dirty))[0] == 1
    code, _, err = run(ss, "ci", env=ci_env(EVENT="push", PUSH_BEFORE=clean, PUSH_AFTER=clean,
                                            PR_BASE=base, PR_HEAD=dirty))
    assert code == 0, err  # push reads the pushed range and nothing else


def test_ci_an_octopus_merge_in_the_events_range_exits_2_after_the_findings(ss, repo):
    base = commit(repo, {"README": "x\n"})
    for name in ("one", "two"):
        git(repo, "switch", "-q", "-c", name, base)
        commit(repo, {name + ".txt": name + "\n"})
    git(repo, "switch", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "--no-edit", "one", "two")
    octopus = git(repo, "rev-parse", "HEAD")
    last = commit(repo, {"g.txt": SECRET + "\n"})
    code, out, err = run(ss, "ci", env=ci_env(EVENT="pull_request", PR_BASE=base, PR_HEAD=last))
    assert code == 2 and out.splitlines() == [
        f"{last} g.txt:1: github-token: {SECRET_SHAPE}",
        f"{octopus} (octopus merge, 3 parents): its own lines were not read"], err
    assert_octopus_err(err, [octopus], found=True)


@pytest.mark.parametrize("env, says", [
    ({}, "EVENT"),
    ({"EVENT": "pull_request", "PR_HEAD": "b" * 40}, "PR_BASE"),
    ({"EVENT": "pull_request", "PR_BASE": "a" * 40}, "PR_HEAD"),
    ({"EVENT": "push", "PUSH_AFTER": "b" * 40}, "PUSH_BEFORE"),
    ({"EVENT": "push", "PUSH_BEFORE": "a" * 40, "PUSH_AFTER": ""}, "PUSH_AFTER"),
    ({"EVENT": "push", "PUSH_BEFORE": "a" * 39, "PUSH_AFTER": "b" * 40}, "PUSH_BEFORE"),
    ({"EVENT": "push", "PUSH_BEFORE": "a" * 40, "PUSH_AFTER": "main"}, "PUSH_AFTER"),
    ({"EVENT": "pull_request", "PR_BASE": "g" * 40, "PR_HEAD": "b" * 40}, "PR_BASE"),
    ({"EVENT": "push", "PUSH_BEFORE": "0" * 40, "PUSH_AFTER": "b" * 40}, "PUSH_BEFORE"),
    ({"EVENT": "workflow_dispatch", "PUSH_BEFORE": "a" * 40, "PUSH_AFTER": "b" * 40}, "workflow_dispatch"),
])
def test_ci_refuses_what_it_cannot_read(ss, repo, env, says):
    code, out, err = run(ss, "ci", env=env)
    assert (code, out) == (2, "") and says in err


def test_ci_never_passes_a_range_it_did_not_read(ss, repo):
    base = commit(repo, {"README": "x\n"})
    code, out, err = run(ss, "ci", env=ci_env(EVENT="pull_request", PR_BASE=base, PR_HEAD="c" * 40))
    assert (code, out) == (2, "") and err


# e. no value in the output
@pytest.fixture(scope="module")
def all_found(ss, tmp_path_factory):
    repo = make_repo(tmp_path_factory.mktemp("found") / "repo")
    base = commit(repo, {"README": "x\n"})
    head = commit(repo, {"f.txt": "".join(line + "\n" for _, line, _ in FOUND)})
    mp = pytest.MonkeyPatch()
    try:
        mp.chdir(repo)
        for k in [k for k in os.environ if k.startswith("GIT_")]:
            mp.delenv(k)
        for k, v in ENV.items():
            if k.startswith("GIT_"):
                mp.setenv(k, v)
        code, out, err = run(ss, "range", f"{base}..{head}")
    finally:
        mp.undo()
    return code, out, err, head


@pytest.mark.parametrize("name, line, value", FOUND, ids=IDS)
def test_a_finding_shows_the_shape_and_never_the_value(all_found, name, line, value):
    code, out, err, head = all_found
    n = IDS.index(name) + 1
    assert code == 1
    assert f"{head} f.txt:{n}: {name}: {shape(value)}" in out.splitlines()
    for text in (value, value[:8], value[-8:]):
        assert text not in out and text not in err


# f. plant
def test_plant_writes_a_fresh_canary_and_refuses_an_existing_path(ss, tmp_path):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    code, out, err = run(ss, "plant", str(a))
    assert code == 0
    lines = a.read_text(encoding="utf-8").splitlines()
    rx = re.compile("acc-" + "canary-" + "[0-9a-f]{32}")
    assert len(lines) == 1 and len(rx.findall(lines[0])) == 1
    value = rx.findall(lines[0])[0]
    assert value not in out + err
    assert run(ss, "plant", str(a))[0] == 2 and a.read_text(encoding="utf-8").splitlines() == lines
    assert run(ss, "plant", str(b))[0] == 0
    assert rx.findall(b.read_text(encoding="utf-8")) != [value]
    assert run(ss, "plant")[0] == 2


def test_a_planted_canary_is_found(ss, repo):
    base = commit(repo, {"README": "x\n"})
    assert run(ss, "plant", str(repo / "planted.txt"))[0] == 0
    c = commit(repo, {})
    code, out, _ = run(ss, "range", f"{base}..{c}")
    assert code == 1 and len(out.splitlines()) == 1
    assert out.startswith(f"{c} planted.txt:1: canary: ")


# g. forge, from an answer written here in the shape of `gh api repos/{owner}/{repo}`
@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    """A `gh` first on PATH that records its arguments and prints the file `answer`, or exits as `code` says."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    gh = bindir / "gh"
    gh.write_text('#!/bin/sh\necho "$@" > "$FAKE_GH/args"\n'
                  'if [ -f "$FAKE_GH/code" ]; then exit "$(cat "$FAKE_GH/code")"; fi\ncat "$FAKE_GH/answer"\n')
    gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setenv("FAKE_GH", str(tmp_path))
    return tmp_path


def answer(scanning="enabled", push="enabled", visible=True) -> str:
    sa = {}
    if scanning is not None:
        sa["secret_scanning"] = {"status": scanning}
    if push is not None:
        sa["secret_scanning_push_protection"] = {"status": push}
    body = {"full_name": "o/r", "private": False}
    if visible:
        body["security_and_analysis"] = sa
    return json.dumps(body)


def test_forge_both_enabled_exit_0(ss, fake_gh):
    (fake_gh / "answer").write_text(answer())
    code, out, _ = run(ss, "forge")
    assert code == 0 and (fake_gh / "args").read_text().split() == ["api", "repos/{owner}/{repo}"]
    assert len(out.splitlines()) == 2 and all(ln.startswith("OK ") for ln in out.splitlines())


@pytest.mark.parametrize("kw, key", [
    ({"push": "disabled"}, "secret_scanning_push_protection"),
    ({"scanning": "disabled"}, "secret_scanning"),
    ({"push": None}, "secret_scanning_push_protection"),
    ({"scanning": None}, "secret_scanning"),
])
def test_forge_one_off_or_missing_is_a_fail(ss, fake_gh, kw, key):
    (fake_gh / "answer").write_text(answer(**kw))
    code, out, _ = run(ss, "forge")
    fails = [ln for ln in out.splitlines() if ln.startswith("FAIL ")]
    assert code == 1 and len(fails) == 1 and fails[0].startswith(f"FAIL {key}:")


def test_forge_without_security_and_analysis_is_a_gap(ss, fake_gh):
    (fake_gh / "answer").write_text(answer(visible=False))
    code, out, _ = run(ss, "forge")
    assert code == 1 and len(out.splitlines()) == 1 and out.startswith("GAP ")
    assert "cannot see" in out and "owner's login" in out


@pytest.mark.parametrize("what", ["not json", "exit 1", "null"])
def test_forge_no_answer_is_a_gap(ss, fake_gh, what):
    if what == "exit 1":
        (fake_gh / "code").write_text("1")
    else:
        (fake_gh / "answer").write_text("<html>not json</html>" if what == "not json" else "null")
    code, out, _ = run(ss, "forge")
    assert code == 1 and len(out.splitlines()) == 1 and out.startswith("GAP ")
