"""Item #130 (plan rev 4, row 3.2d): a tool name, verb, option or operand the shell builds with a brace, and gh's
options as its flag library (pflag) reads them.

The rows were written before the code; the commands are data, nothing runs. Rows and helpers are those of
test_guard_0130.py: `id | expected | rule on the decision line | command | reason phrase`; an id ends in `-new` (a
verdict 0.13.0 does not give: these fail on it by design) or `-kept` (0.13.0's verdict, and for an ask or a deny its
reason in full). A new row's verdict is the one 0.13.0 gives the plain spelling. The version stays 0.13.0.

Row ids: A the item's four; B a brace at each kind of word (B9: one per rule that reads the line twice); C braces that
build nothing or nothing a rule reads; D a line not read with certainty; E gh's options; F the key of `git -c`; G the
words one word builds (bash 5.2 printed each of them); H the cost of the brace reading and the count of its cap (run 3).
Run 3 (the review of 9e535ae) adds B7, C3, D3, E4, F4 and H; there `-new` fails at 9e535ae and `-kept` passes on it.
Run 4 (the review of run 3) adds H3, braces that reach _brace_expand's second pass; each passes at 9e92682 (`-kept`).
Run 5 (the review of run 4) adds each H3 line's path (the cap alone, or the words built) and F5, the replay's false ask.
"""
import importlib.util
import json
import pathlib
import subprocess
import sys
import time

import pytest

try:
    import resource
except ImportError:  # Windows: no CPU time of the hook's run (run 10)
    resource = None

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
A1-new | ask | delete-guard | {rm,} -rf /tmp/x | `rm` deletes files
A1-new | ask | git-guard | git -c {user.name,}=x commit -m y | git takes a setting whose name the shell builds
A1-new | deny | tracker-guard | gh api -iXDELETE repos/o/r/issues/5/labels/x | `gh api DELETE repos/o/r/issues/5/labels/x` writes issues or labels
# --- B: a brace at each kind of word: wrapper, verb, option, operand; a sequence of one; nested
B1-new | ask | delete-guard | {sudo,} rm -rf /tmp/x | `rm` deletes files
B2-new | deny | tracker-guard | gh issue {close,} 5 | `gh issue close` bypasses the tracker
B2-new | deny | tracker-guard | gh {issue,} close 5 | `gh issue close` bypasses the tracker
B2-new | deny | git-guard | git {push,} --force origin main | force push
B3-new | deny | git-guard | git commit {-n,} -m x | `git commit --no-verify` skips the commit gate
# the reading as written answers these two already: verdict and reason stay (the merge ask, not the --admin deny)
B3-kept | ask | tracker-guard | gh pr merge 5 {--admin,} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
B3-kept | ask | delete-guard | rm {-rf,} /tmp/x | Deletion guard (owner rule: never auto-approve deletions, scripts included): command contains a delete/discard pattern. Ask the owner explicitly.
B4-new | deny | git-guard | git push origin {main,} | push to protected branch 'main'
B4-new | ask | secret-shell | cat .en{v,} | .env may hold credentials
B5-new | ask | delete-guard | r{m..m} -rf /tmp/x | `rm` deletes files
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
# --- run 3, the review's finding 5: (a) the key `--config-env` takes, built: the ask of A1's third row (its expansion
# `--config-env user.name=V =V commit` commits nothing); (b) an escaped brace is text, as a quoted one (C2);
# (c) a substitution kept in double quotes runs its own words; (d) the merge PUT with grouped letters
F4-kept | ask | git-guard | git --config-env {user.name,}=V commit -m y | git-guard: git takes a setting whose name the shell builds. Confirm the command; the guard could not check it.
C3-kept | silent | - | \{git,\} push --force origin main | -
B7-kept | deny | git-guard | echo "$({git,} push --force origin main)" | git-guard: force push. Work on a branch and open a PR; force pushes and hook bypasses are never auto-approved.
E4-kept | ask | tracker-guard | gh api -iXPUT repos/o/r/pulls/3/merge | tracker-guard: `gh api PUT repos/o/r/pulls/3/merge` merges a pull request, which is the owner's call. Confirm the command.
# --- run 5 (the review of run 4's finding 2): the 45-day replay's false ask, pinned as today's answer; a brace pair
# with no comma and no `..` is text in bash, but _built reads any brace as built. When the key test is mended, this
# row's answer changes and the row goes with it
F5-false-ask-kept | ask | git-guard | git -c color.{ui}=never status | git-guard: git takes a setting whose name the shell builds. Confirm the command; the guard could not check it.
"""  # noqa: E501 (a row holds its command and reason as written)

# H2 (run 3, the review's finding 4): the cap counts the words braces add to one simple command; a long command whose
# `{}` builds nothing is read as 0.13.0 reads it (test_the_cap_counts_what_braces_add: braces that add 1,025)
ROWS += f"H2-new | silent | - | find {' '.join(f'f{n}' for n in range(1100))} -exec ls {{}} + | -\n"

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


# H1 (run 3, the review's finding 1): braces that never close or nest deep cost the reading one pass, so the hook, as
# test_hook_budget.py starts it and with its budget, answers git-guard's deny of 0.13.0 and never the budget's ask
FORCE_DENY = ("git-guard: force push. Work on a branch and open a PR; force pushes and hook bypasses are never "
              "auto-approved.")
HEAVY = {"H1-new-unclosed": "{" * 30000, "H1-new-open-commas": "{a," * 10000}
# H3 (run 4, the review of run 3's finding 1): H1's two lines close no brace, so _brace_expand returns before its second
# pass; these close their groups and reach it: nested deep, closed and empty, side by side past the cap, one sequence
# past the cap, and a sequence 200 groups deep
HEAVY.update({
    "H3-nested-closed-kept": "{a," * 10000 + "}" * 10000,
    "H3-empty-closed-kept": "{}" * 30000,
    "H3-side-by-side-kept": "{a,b}" * 20,
    "H3-one-sequence-kept": "{1..1000000}",
    "H3-deep-sequence-kept": "{a," * 200 + "{1..3}" + "}" * 200,
    # the two above build 2**20 and 10**6 words within the budget even when the cap is checked only after building;
    # these do not, so they show that the cap is checked before a product or a sequence is built
    "H3-side-by-side-30-kept": "{a,b}" * 30,
    "H3-one-sequence-1e8-kept": "{1..100000000}",
})


def _hook(guard_path, tmp_path, command):
    """The hook as test_hook_budget.py starts it: (its exit code, its answer, the seconds it took, the CPU seconds
    it used: the change of RUSAGE_CHILDREN's user and system time around its one run, which waiting for a CPU does
    not add to; None without a resource module, run 10)."""
    raw = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(tmp_path), "session_id": "s1",
           "transcript_path": "/t", "tool_input": {"command": command}}
    cpu = resource.getrusage(resource.RUSAGE_CHILDREN) if resource is not None else None
    t0 = time.monotonic()
    r = subprocess.run([sys.executable, guard_path, "hook", "pre", "--wrapper", "claude"], input=json.dumps(raw),
                       capture_output=True, text=True, timeout=30, cwd=str(tmp_path))
    seconds = time.monotonic() - t0
    if cpu is not None:
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = (after.ru_utime + after.ru_stime) - (cpu.ru_utime + cpu.ru_stime)
    assert r.returncode in (0, 2), (r.returncode, r.stdout[:300], r.stderr[:300], seconds, cpu)
    return r.returncode, (json.loads(r.stdout) if r.stdout.strip() else {}), seconds, cpu


@pytest.mark.parametrize("rid", list(HEAVY))
def test_a_line_of_many_braces_through_the_hook(guard_path, tmp_path, rid):
    code, got, seconds, cpu = _hook(guard_path, tmp_path, HEAVY[rid] + "; git push --" + "force origin main")
    assert code == 2, (got, seconds, cpu)
    assert (got["permissionDecision"], got["permissionDecisionReason"]) == ("deny", FORCE_DENY), (seconds, cpu)
    # the deny shows the reading finished within the guard's 3.5 s budget (past it the answer is the budget's ask) and
    # took its path; the 2 s CPU bound (run 8, the review of run 7's finding 1) shows the hook did no more work than it
    # should, whatever the load; the 4.5 s limit, test_hook_budget's for its heavy rows, keeps the hook's run under its
    # 5 s timeout (owner, run 7); the CPU time is a number wherever resource is (the review of run 11's finding 1)
    assert (cpu is None) == (resource is None), cpu
    assert cpu is None or cpu < 2.0, f"{cpu:.2f} s of CPU time"
    assert seconds < 4.5, f"{seconds:.2f} s"


# H3 (run 4): H3-nested-closed-kept's line alone: every first reading is silent and the second stops at the cap, so
# the hook asks with the cap's reason (decision 3 of run 4's brief), never silent and never the budget's ask.
# Run 5 (the review of run 4's finding 1): every H3 line whose words pass the cap, alone, so that its answer shows it
# reached the cap; the cap's ask, not the budget's, shows the reading finished within the guard's 3.5 s budget and
# took the cap's path, so the 30 groups and the sequence to 10**8 show the cap is checked before building; the 4.5 s
# limit keeps the hook's run under its 5 s timeout (owner, run 7). Run 8 (the review of run 7's finding 2): the 2 s CPU
# bound shows the hook did no more work than it should, whatever the load
ALONE = {
    "H3-nested-closed-alone-kept": "H3-nested-closed-kept",
    "H3-side-by-side-alone-kept": "H3-side-by-side-kept",
    "H3-side-by-side-30-alone-kept": "H3-side-by-side-30-kept",
    "H3-one-sequence-alone-kept": "H3-one-sequence-kept",
    "H3-one-sequence-1e8-alone-kept": "H3-one-sequence-1e8-kept",
}


@pytest.mark.parametrize("rid", list(ALONE))
def test_a_deep_line_alone_asks_with_the_cap(guard, guard_path, tmp_path, rid):
    code, got, seconds, cpu = _hook(guard_path, tmp_path, HEAVY[ALONE[rid]])
    assert got.get("permissionDecision") == "ask", (code, got, seconds, cpu)
    reason = got["permissionDecisionReason"]
    assert f"git-guard: {guard._TOO_MANY_BUILT}. " in reason, reason
    assert "budget" not in reason, reason
    assert (cpu is None) == (resource is None), cpu
    assert cpu is None or cpu < 2.0, f"{cpu:.2f} s of CPU time"
    assert seconds < 4.5, f"{seconds:.2f} s"


# Run 10 (the review of run 9's finding 1): without a resource module (Windows) _hook gives no CPU time and the answer
# is still checked; on every platform this row runs that path
def test_the_hook_without_a_resource_module(guard_path, tmp_path, monkeypatch):
    monkeypatch.setitem(globals(), "resource", None)
    line = HEAVY["H1-new-unclosed"] + "; git push --" + "force origin main"
    code, got, seconds, cpu = _hook(guard_path, tmp_path, line)
    assert code == 2, (got, seconds, cpu)
    assert (got["permissionDecision"], got["permissionDecisionReason"]) == ("deny", FORCE_DENY), (seconds, cpu)
    assert cpu is None, cpu


# Run 11 (the review of run 10's finding 2): the CPU bound drops only where the platform has no resource module; a
# platform that should have it and has not fails here instead of passing the timed rows without the bound; where it is,
# the timed rows hold _hook's CPU time to a number (the review of run 11's finding 1)
def test_the_cpu_bound_is_read_wherever_the_platform_has_resource():
    assert resource is not None or sys.platform == "win32", (
        f"no resource module on {sys.platform}: the timed rows' 2 s CPU bound is not read")


# Run 5 (the review of run 4's finding 1): the H3 lines whose words stay under the cap, read by _brace_expand itself:
# 30,000 `{}` are 30,000 pairs the second pass looks at as sequences and leaves as text (one word, the line); the
# sequence 200 groups deep builds 200 `a` and then 1 2 3, which only the second pass gives
@pytest.mark.parametrize("rid", ["H3-empty-closed-words-kept", "H3-deep-sequence-words-kept"])
def test_a_line_under_the_cap_builds_its_words(guard, monkeypatch, rid):
    seen = []
    seq = guard._brace_seq
    monkeypatch.setattr(guard, "_brace_seq", lambda word, lo, hi: seen.append(word[lo:hi]) or seq(word, lo, hi))
    line = HEAVY[rid.replace("-words-", "-")]
    words = guard._brace_expand(line)
    if rid == "H3-empty-closed-words-kept":
        assert words == [line] and seen == [""] * 30000, (len(words), len(seen))
    else:
        assert len(words) == 203 and words[:2] == ["a", "a"] and words[-3:] == ["1", "2", "3"], words[-5:]
        assert seen == ["1..3"], seen


# H2 (run 3): braces that add 1,025 words (999 + 26) to one simple command still ask with the cap's reason; the full
# reason names each rule that reads the line twice, and egress-guard only at the client boundary, so no row holds it
@pytest.mark.parametrize("boundary", ["own", "client"])
@pytest.mark.parametrize("rid", ["H2-kept"])
def test_the_cap_counts_what_braces_add(guard, monkeypatch, judge, work, rid, boundary):
    final, rows = T._shell(guard, monkeypatch, judge, work, "host", boundary, "echo {1..1000} {1..27}")
    assert T.G._word(final, rows) == "ask" and rows[-1]["rules"].get("git-guard") == "ask", (final, rows)
    assert f"git-guard: {guard._TOO_MANY_BUILT}. " in final[1], final[1]


# D3 (run 3, the review's finding 5e): a second reading that raises asks, in the reader's words
@pytest.mark.parametrize("rid", ["D3-kept"])
def test_a_second_reading_that_raises_asks(guard, monkeypatch, judge, work, rid):
    def boom(word):
        raise RuntimeError("boom")

    monkeypatch.setattr(guard, "_brace_words", boom)
    final, rows = T._shell(guard, monkeypatch, judge, work, "host", "own", "{git,} log --oneline run3-d3")
    assert T.G._word(final, rows) == "ask", (final, rows)
    assert rows[-1]["rules"].get("git-guard") == "ask", rows
    want = guard.READER_MSG.format(rule="git-guard", what="the command could not be read (RuntimeError)")
    assert want in final[1].split(" | "), final[1]
