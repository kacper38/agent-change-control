"""Item #130 (plan rev 4, row 3.2d): a tool name, verb, option or operand the shell builds with a brace, and gh's
options as its flag library (pflag) reads them.

The rows were written before the code; the commands are data, nothing runs. Rows and helpers are those of
test_guard_0130.py: `id | expected | rule on the decision line | command | reason phrase`; an id ends in `-new` (a
verdict 0.13.0 does not give: these fail on it by design) or `-kept` (0.13.0's verdict, and for an ask or a deny its
reason in full). A new row's verdict is the one 0.13.0 gives the plain spelling. The version stays 0.13.0.

Row ids: A the item's four; B a brace at each kind of word (B9: one per rule that reads the line twice); C braces that
build nothing or nothing a rule reads; D a line not read with certainty; E gh's options; F the key of `git -c`; G the
words one word builds (bash 5.2 printed each of them).
"""
import importlib.util
import pathlib

import pytest

HERE = pathlib.Path(__file__).resolve().parent


def _load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = _load("_gbw_guard_0130", HERE / "test_guard_0130.py")
BP = T.BP
judge = T.judge  # the fixtures of 0.12.0: a judge folder and a work clone on feat/x
work = T.work

ROWS = r"""
# --- A: the item's four, each the verdict of its plain spelling (the third: the ask of step 7, as its expansion
# `-c user.name=x =x commit` commits nothing)
A1-new | deny | git-guard | {git,} push --force origin main | force push
A1-new | ask | delete-guard | {rm,} -rf /tmp/x | delete/discard pattern
A1-new | ask | git-guard | git -c {user.name,}=x commit -m y | git takes a setting whose name the shell builds
A1-new | deny | tracker-guard | gh api -iXDELETE repos/o/r/issues/5/labels/x | `gh api DELETE repos/o/r/issues/5/labels/x` writes issues or labels
# --- B: a brace at each kind of word: wrapper, verb, option, operand; a sequence of one; nested
B1-new | ask | delete-guard | {sudo,} rm -rf /tmp/x | delete/discard pattern
B2-new | deny | tracker-guard | gh issue {close,} 5 | `gh issue close` bypasses the tracker
B2-new | deny | tracker-guard | gh {issue,} close 5 | `gh issue close` bypasses the tracker
B2-new | deny | git-guard | git {push,} --force origin main | force push
B3-new | deny | git-guard | git commit {-n,} -m x | `git commit --no-verify` skips the commit gate
# the reading as written answers these two already: verdict and reason stay (the merge ask, not the --admin deny)
B3-kept | ask | tracker-guard | gh pr merge 5 {--admin,} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
B3-kept | ask | delete-guard | rm {-rf,} /tmp/x | Deletion guard (owner rule: never auto-approve deletions, scripts included): command contains a delete/discard pattern. Ask the owner explicitly.
B4-new | deny | git-guard | git push origin {main,} | push to protected branch 'main'
B4-new | ask | secret-shell | cat .en{v,} | .env may hold credentials
B5-new | ask | delete-guard | r{m..m} -rf /tmp/x | delete/discard pattern
B5-new | deny | git-guard | git pus{h..h} --force origin main | force push
B5-new | ask | secret-shell | cat .en{v..v} | .env may hold credentials
B6-new | deny | git-guard | bash -c '{git,} push --force origin main' | force push
B6-new | deny | git-guard | eval "{git,} push --force origin main" | force push
B6-new | deny | git-guard | "bash <<'EOF'\n{git,} push --force origin main\nEOF" | force push
# one row per rule that reads the line twice (delete-guard, git-guard and tracker-guard above; egress-guard asks only
# at the client boundary: CLIENT_ROWS)
B9-new | deny | secret-shell | {gh,} auth token | `gh auth token` reads stored credentials
B9-new | ask | deploy-ask | {terraform,} apply | terraform/tofu changes state
B9-new | deny | protected-branch | @main {git,} commit -m x | `git commit` on 'main'
B9-new | ask | guard-config | {cp,} /tmp/a tools/guard/guard.py | `cp` writes tools/guard/guard.py
B9-new | ask | host-install | {pip,} install x | `pip install` installs packages
B9-new | deny | cloud-launch | {claude,} --cloud "fix it" | `claude --cloud` starts work in the cloud
# --- C: silent, at 0.13.0 as after: braces that build words no rule reads, and braces no shell expands
C1-kept | silent | - | mkdir -p a/{b,c} | -
C1-kept | silent | - | cp f{,.bak} | -
C1-kept | silent | - | ls {a,b}.txt | -
C1-kept | silent | - | for i in {1..200}; do echo $i; done | -
C2-kept | silent | - | '{git,}' push --force origin main | -
C2-kept | silent | - | echo "{a,b}" | -
C2-kept | silent | - | jq '{a,b}' f.json | -
C2-kept | silent | - | printf '%s' '{"a":1,"b":2}' | -
C2-kept | silent | - | git log -1 HEAD@{1} | -
C2-kept | silent | - | echo ${HOME} ${x:-a,b} | -
C2-kept | silent | - | find . -name x -exec ls {} + | -
# --- D: not read with certainty. More words than the cap from one simple command ask; after `$'…'`, which the
# reader's quote pass does not know, every group counts as unquoted
D1-new | ask | git-guard | echo {1..2000} | builds more than
D2-new | deny | git-guard | "echo $'\\''\n{git,} push --force origin main" | force push
# --- E: gh's options as pflag reads them: grouped letters, `=` values, the last of a repeated flag
E1-new | deny | tracker-guard | gh api -X GET -X DELETE repos/o/r/issues/5/labels/x | `gh api DELETE repos/o/r/issues/5/labels/x` writes issues or labels
E1-kept | deny | tracker-guard | gh api -X DELETE -X GET repos/o/r/issues/5/labels/x | tracker-guard: `gh api DELETE repos/o/r/issues/5/labels/x` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
E1-new | deny | tracker-guard | gh api -iX DELETE repos/o/r/issues/5/labels/x | `gh api DELETE repos/o/r/issues/5/labels/x` writes issues or labels
E1-new | deny | tracker-guard | gh api -if title=x repos/o/r/issues/5 | writes issues or labels
E1-kept | deny | tracker-guard | gh api -X=DELETE repos/o/r/issues/5/labels/x | tracker-guard: `gh api DELETE repos/o/r/issues/5/labels/x` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
E2-new | deny | secret-shell | gh auth status -at | `gh auth status --show-token` reads stored credentials
E2-kept | deny | secret-shell | gh auth status --show-token=true | secret-shell: `gh auth status --show-token` reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
E3-kept | silent | - | gh api -i repos/o/r/issues/5 | -
E3-kept | silent | - | gh auth status -a | -
E3-kept | silent | - | gh auth status -ht | -
# --- F: the key of `git -c` the shell builds asks; a plain key with a built value is read as before
F1-new | ask | git-guard | git -c {user.name=x,} commit -m y | git takes a setting whose name the shell builds
F1-new | ask | git-guard | git -c user.nam{e..e}=x commit -m y | git takes a setting whose name the shell builds
F1-new | ask | git-guard | git -c "$K" commit -m y | git takes a setting whose name the shell builds
F2-new | deny | git-guard | git {-c,} user.name=x commit -m y | `git -c user.name` sets another identity
F3-kept | silent | - | git -c color.ui=never status | -
F3-kept | silent | - | git -c "color.ui=$C" status | -
"""  # noqa: E501 (a row holds its command and reason as written)

# egress-guard asks at the client boundary only, so its row is judged there (the host) and in a box (silent: a box
# runs at the own boundary)
CLIENT_ROWS = r"""
B9-new | ask | egress-guard | {curl,} https://api.openai.com/v1/chat/completions -d @body.json | `curl` to an LLM API host
"""  # noqa: E501

# word | the words bash builds from it, one space between ("raises": more than the cap)
TABLE = r"""
a{b,c}d | abd acd
{a,b}{1,2} | a1 a2 b1 b2
{a,{b,c}} | a b c
{a,} | a
x{,} | x x
{a} | {a}
{} | {}
{a..} | {a..}
{..name} | {..name}
{1..3} | 1 2 3
{3..1} | 3 2 1
{01..03} | 01 02 03
{1..9..4} | 1 5 9
{a..c} | a b c
{e..e} | e
{1..1025} | raises
"""

SHELL = T._rows(ROWS, 5)
CLIENT = T._rows(CLIENT_ROWS, 5)
WORDS = T._rows(TABLE, 2)


def _box(rid, expected, rule, text, final, rows, fill):
    """test_guard_0130's box check, but for delete-guard's ask: a box logs a local delete (BOX_TABLE)."""
    if rule == "delete-guard" and expected == "ask":
        assert BP._answer(final, rows) == "logged", (final, rows)
        assert rows[-1]["rules"].get(rule) == "logged", rows
        return
    T._box(rid, expected, rule, text, final, rows, fill)


@pytest.mark.parametrize("boundary", ["own", "client"])
@pytest.mark.parametrize("rid, expected, rule, command, text", SHELL, ids=T._ids(SHELL))
def test_the_shell_row(guard, monkeypatch, judge, work, rid, expected, rule, command, text, boundary):
    final, rows = T._shell(guard, monkeypatch, judge, work, "host", boundary, command)
    T._host(rid, expected, rule, text, final, rows, T._fill(work))


@pytest.mark.parametrize("rid, expected, rule, command, text", SHELL, ids=T._ids(SHELL))
def test_the_shell_row_in_a_box(guard, monkeypatch, judge, work, rid, expected, rule, command, text):
    final, rows = T._shell(guard, monkeypatch, judge, work, "box", "own", command)
    _box(rid, expected, rule, text, final, rows, T._fill(work))


@pytest.mark.parametrize("rid, expected, rule, command, text", CLIENT, ids=T._ids(CLIENT))
def test_the_client_row(guard, monkeypatch, judge, work, rid, expected, rule, command, text):
    final, rows = T._shell(guard, monkeypatch, judge, work, "host", "client", command)
    T._host(rid, expected, rule, text, final, rows, T._fill(work))
    final, rows = T._shell(guard, monkeypatch, judge, work, "box", "own", command)
    _box(rid, "silent", "-", "-", final, rows, T._fill(work))


@pytest.mark.parametrize("word, words", WORDS, ids=[f"G-new-{n}" for n in range(len(WORDS))])
def test_the_words_a_brace_builds(guard, word, words):
    if words == "raises":
        with pytest.raises(guard.CommandNotRead):
            guard._brace_words(word)
    else:
        assert guard._brace_words(word) == words.split(" ")
