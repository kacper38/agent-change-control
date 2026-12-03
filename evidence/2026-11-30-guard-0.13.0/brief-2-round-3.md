# Brief: guard 0.13.0, round 3 (tracker item #109, packet M, part 2)

Worktree (all paths below are relative to it): `<worktree>`, called `W` here. Branch `feat/guard-0.13.0`, base: your
head `0f1eb21`. Scratch folder: `<scratch>`, your folder `<scratch>/m2/`. Never `cd`: use absolute paths, `git -C
W`, and `sh <scratch>/in-worktree.sh <folder> <command...>`. The brief `brief-m2-code.md` holds in full except where
this file changes it; this round adds rows and code on top, it amends nothing.

## Goal

Close three findings of the orchestrator's probe of `0f1eb21` (`<scratch>/m2/probe-gaps.py`, which runs each command
through `hook pre` of 0.12.3 and of your head): rows first in a commit of their own, then the code that makes them
pass, then the recorded answers again if any changed.

## Decisions not to reopen

1. **An `/approve` body the tracker would count is denied in every spelling the line shows.** The tracker
   (`tools/tracker/tracker.py` on `origin/main`, `counted_approval`) takes a comment's `body.strip()` (Python's
   `strip()` removes every Unicode white-space character) and counts it when it starts with `/approve`. Today the
   guard tests `^[ \t]*/approve` per line, so these are silent on `0f1eb21` and must deny (tracker-guard, the
   APPROVE_MSG reason): a body in `$'…'` (`--body $'/approve SHA'`, `--body $'\r/approve SHA'`), and a body whose
   line starts with CR, form feed, NBSP or EM SPACE before `/approve`. The test becomes: some line of the body (split
   by `str.splitlines()`), after `strip()`, starts with `/approve` not followed by a word character or `-`, any case.
   A body word the line does not show as plain text (it starts with `$`, or holds `$(` or a backtick) is denied when
   it holds `/approve` anywhere, any case (`--body "$(printf '/approve SHA')"` denies). Everywhere 0.13.0 reads a
   body: `gh pr comment`, `gh api` fields, GraphQL strings and values, the harness's GitHub tools.
   Neighbours that stay silent: a shown body that names `/approve` inside a line (`--body 'Ready for the owner:
   /approve SHA'`), `--body-file notes.md`, `-F notes.md`, `--body "$(cat notes.md)"` (named limits: a body in a
   file, a body built at run time without `/approve` on the line).
2. **Another credential source for git is the class of `GIT_ASKPASS=` (deny, git-guard, the GIT_SOURCE_MSG
   reason).** Deny for one call: `git -c core.askPass=…`, `git -c core.sshCommand=…`, `git -c http.extraHeader=…`
   and `git -c http.<url>.extraHeader=…` (any case, also through `--config-env`); `GIT_SSH_COMMAND=` and `GIT_SSH=`
   in front of a git call, through `env`, or exported on the line (as `GIT_ASKPASS` is). Deny for the clone: `git
   config` of those keys at any scope (a read stays silent). Neighbours that stay silent: `git -c core.pager=cat log`,
   `git -c color.ui=never status`, `git config --get core.sshCommand`, `GIT_SSH_COMMAND='ssh -v' ssh -T
   git@github.com` (no git call).
3. **A copy does not write its source.** `git branch -c|-C <old> <new>` writes only `<new>`; with one operand that
   operand is the new name. `-m|-M` keeps both (a rename removes the old name), `-f` the first. So `git branch -c main
   backup` and `git branch -C main backup` are silent (as on 0.12.3); `git branch -c main` and `git branch -c feat/x
   main` deny (protected-branch).
4. Rows go into `tools/guard/tests/test_guard_0130.py` in the form of its tables, ids in the groups A, T and R with
   `new` or `kept` by each row's verdict on 0.12.3 (probe it, as part 1 did); no existing row changes. This round
   may add rows to that file; it may change none.

## Scope

1. One commit with the new rows only (`test(guard): round 3 of the rows of guard 0.13.0`); before it, run the new
   rows on `0f1eb21`'s code and list the ids that fail: every row of findings 1 to 3 that `0f1eb21` answers wrong
   must be among them.
2. One commit per finding in `tools/guard/guard.py`, with the existing rows or fixtures any of them flips.
3. If the conformance run then differs, `conformance_runner.py record` again and commit `golden/guard-0.13.0.jsonl`
   alone, its message naming the command and the counts that changed.

## Writable paths

- `tools/guard/guard.py`
- `tools/guard/tests/` (rows added to `test_guard_0130.py`; existing rows and fixtures that flip; `golden/`)
- `W/result.json` (never committed) and anything under `<scratch>/m2/`

## Forbidden paths

- every other path of `brief-m2-code.md`'s forbidden list; `tools/rs/` entirely (its VERSION line is done)
- `DECISIONS.md`, `README.md`, `AGENTS.md`, `docs/`, `evidence/`, `.github/`, `.claude/`

## Forbidden actions

- As in `brief-m2-code.md`: no install, download, push, pull request, merge, tracker call or GitHub write; no `rm`,
  `git restore`, `git reset --hard`, `git checkout --`, `git clean`, `git stash`, `git add .` or `-A`; no amend of
  any commit; run none of the rows' commands; a call that asks or is denied: stop and report it.

## What to ignore

- As in `brief-m2-code.md`. The hook budget test is sensitive to load: run the suites one after the other.

## Done evidence

The eight of `brief-m2-code.md` (exit codes in the result, all 0, the pytest lines run from the worktree with `-o
addopts= --rootdir W`), plus: 9. the list of round-3 row ids that failed on `0f1eb21` (from scope 1), and
10. `python3 <scratch>/m2/probe-gaps.py <main checkout>/tools/guard/guard.py W/tools/guard/guard.py <scratch>/m2`
with its output saved to `<scratch>/m2/probe-gaps-r3.txt`.

## Output format

`W/result.json` replaced, shape `worker-result/1`: `{"schema": "worker-result/1", "branch": "feat/guard-0.13.0",
"head": "<40-hex>", "checks": [{"command": "<command>", "exit_code": 0}], "not_verified": ["<what>"]}`.

## Report fields

At most 25 lines: the commits; changed lines in `guard.py` this round and in total; the new rows with their 0.12.3
verdicts; the ids that failed on `0f1eb21`; any row or fixture that flipped (file, old, new); conformance cases that
changed; every departure with its reason.

## Size limit

At most 5 commits; at most 120 more changed lines in `guard.py` (540 in total); stop and report at 90 tool calls.
Commit messages as in `brief-m2-code.md`, each checked with `python3 W/tools/commit_msg.py <message file>`.
