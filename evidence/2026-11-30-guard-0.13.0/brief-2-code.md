# Brief: the code of guard 0.13.0 (tracker item #109, packet M, part 2 of 2)

Worktree (all paths below are relative to it): `<worktree>`, called `W` here. Branch `feat/guard-0.13.0`; part 1 (the
rows, commits `7742ffe` and `8a16d0a`) is on it and you build on its head. Scratch folder: `<scratch>`, your own
folder in it `<scratch>/m2/`. Never `cd`: use absolute paths, `git -C W`, and `sh <scratch>/in-worktree.sh <folder>
<command...>` when a command needs a working directory. The spawn message says what `<worktree>` and `<scratch>`
stand for.

## Goal

Guard 0.13.0: the code that makes every row of `tools/guard/tests/test_guard_0130.py` pass, with every earlier row
and fixture keeping its verdict or getting a stricter one, except the one merge the item names. The recorded answers
of the conformance run follow the new version in the same pull request.

## Decisions not to reopen

- The rows are the specification. The rule, verdict and reason phrase of each row are settled (part 1, two rounds,
  rerun by the orchestrator). Change no row of `test_guard_0130.py`. If a row cannot pass without a weaker verdict
  somewhere else, or seems wrong, stop and report it with the row id; do not edit it.
- The new reason texts are yours to write. Each contains the row's phrase, starts with its rule's name as the other
  reasons of that rule do, says in one clause why (another identity, the session's token, the App's key, an
  approval is the owner's, a write of `main` or of a remote-tracking ref), and names what to do instead where there
  is one (`python3 tools/identity/app_token.py setup` for the clone's identity; the owner's `/approve` for an
  approval).
- The merge (plan section 6, line 8): only the exact-head form that the rows' M1 name is affected, and only on the
  host. The guard reads `.claude/guard.json` at `refs/remotes/origin/main` with one `git show` (or `git cat-file`)
  call in the event's repository, with a timeout, never the network, and only when the command already is that form
  (no git call for any other command). Any failure of that read (no repository, no ref, no file, no JSON, timeout)
  keeps the ask. The answer is no answer plus a decision line whose rules are `{"tracker-guard": "logged"}`, as the
  box writes `logged` today. The box and cloud profiles do not change.
- No new rule name; no new knob; standard library only; Python 3.9 syntax.
- `VERSION = "0.13.0"` in `guard.py`; the constant `VERSION` in `tools/rs/guard/src/main.rs` follows (one line;
  `tools/rs/tests/test_vendor.py` compares the two).
- Existing rows and fixtures that expect the old, weaker answer for an input whose verdict 0.13.0 makes stricter are
  changed to the new answer, each listed in the report with its file. `test_never_weaker.py` gets the merge of M1
  as its one allowed move toward silence, with the plan's line as its decision, in the form that module lists its
  other changes. No test function or file is removed; no skip, xfail or focus marker.
- The recorded answers: `tools/guard/tests/conformance/golden/guard-0.12.3.jsonl` is moved with `git mv` to
  `guard-0.13.0.jsonl` and written again by `conformance_runner.py record` with the new guard in place. That rename
  and its new content are ONE commit that holds nothing else; its message names the command and the counts. The
  constant `GOLDEN` in `conformance_runner.py` and the floors and comments in `test_conformance.py` change in the
  commit before it (floors only rise); the conformance tests are red between those two commits, and that commit's
  message says so.
- Prose is not yours: no edit of `DECISIONS.md`, `README.md`, `docs/`, `agents/`, `evidence/`. Return the facts.

## Scope

1. `tools/guard/guard.py`, one commit per group, in this order: identity, plumbing and the clone's config (rows I, P,
   C); the session's token and the App's key (T, K); approval by shell and by the harness's GitHub tools (A, H);
   refs (R); guard-config (G); the merge (M); the version (V) with the Rust constant.
2. The existing rows and fixtures that flip, in the commit of the group that flips them.
3. `test_never_weaker.py` for the merge, in the merge's commit.
4. `GOLDEN`, floors and comments; then the recorded answers in their own commit.
5. Planted breaks, each tried in a copy of the guard in `<scratch>/m2/` and each failing at least one test of the
   suite; say which test caught it: the merge reads the working tree's `guard.json` instead of the ref; `approval`
   compared without case; the `export` form of an identity override let through; a `GH_TOKEN=` prefix let through;
   an `/approve` comment let through; `tools/identity/` left out of guard-config; `git checkout -B main` let through;
   the merge's `logged` line not written; the ref read on every `gh` command (the hook budget, `test_hook_budget.py`).

## Writable paths

- `tools/guard/guard.py`
- `tools/guard/tests/` (existing rows and fixtures that flip, `test_never_weaker.py`, and under `conformance/` only
  `conformance_runner.py` for `GOLDEN`, `test_conformance.py` for floors and comments, and `golden/`), but NOT
  `tools/guard/tests/test_guard_0130.py`
- the one line of the constant `VERSION` in `tools/rs/guard/src/main.rs`
- `W/result.json` (never committed) and anything under `<scratch>/m2/`

## Forbidden paths

- `tools/guard/tests/test_guard_0130.py`
- everything else under `tools/rs/`, and `tools/box/`, `tools/tracker/`, `tools/tests/`, every other folder under
  `tools/`
- `.github/`, `.claude/`, `agents/`, `kit.manifest`, `install.sh`, `pyproject.toml`
- `DECISIONS.md`, `README.md`, `AGENTS.md`, `docs/`, `evidence/`
- everything outside `W` and `<scratch>`

## Forbidden actions

- No install and no download; no `cargo`, `rustup` or `rustc` call of your own: the Rust program is built only with
  `sh W/tools/rs/build.sh build` and `test`.
- No push, no pull request, no merge, no tracker call, no comment on GitHub, no `gh` call that writes.
- No `rm`, `git restore`, `git reset --hard`, `git checkout --`, `git clean`, `git stash`; no `git add .` or `-A`:
  stage by path. No amend of part 1's commits.
- Run none of the rows' commands. A call that asks for permission or is denied: stop and report it.

## What to ignore

- `ruff check W/evidence` reports old files of other items; the gate is `ruff check W/tools`.
- The conformance tests take five to ten minutes; the 3.9 suite about eight.
- The session that runs you is judged by the main checkout's guard (0.12.3), not by the one you change.
- The 45-day replay: the orchestrator runs it after you.

## Done evidence

Give each command's exit code in the result; all must be 0. `PY` is `uv run --offline --no-project --with pytest
--python`; run every pytest line from the worktree (`sh <scratch>/in-worktree.sh W ...`) with `-o addopts=
--rootdir W`.

1. `ruff check W/tools`
2. `PY 3.13 python -m pytest tools` (the whole suite; it loses no test)
3. `PY 3.9 python -m pytest tools/guard/tests`
4. `python3 W/tools/guard/guard.py version` prints `0.13.0`
5. `python3 W/tools/guard/tests/conformance/conformance_runner.py run --guard "python3 W/tools/guard/guard.py"`:
   every case matches (give the count)
6. `sh W/tools/rs/build.sh build`, then `sh W/tools/rs/build.sh test`, then the runner with
   `--guard "W/tools/rs/bin/guard" --only cli:version`: no case differs
7. `python3 W/tools/commit_msg.py --range f214685..HEAD` rejects none
8. `git -C W status --porcelain` shows only `?? result.json`, and `git -C W diff --name-only 8a16d0a..HEAD` names
   only writable paths

## Output format

One JSON object of the shape `worker-result/1` in `W/result.json` (it replaces part 1's file):
`{"schema": "worker-result/1", "branch": "feat/guard-0.13.0", "head": "<40-hex commit>", "checks": [{"command":
"<command>", "exit_code": 0}], "not_verified": ["<what was not checked>"]}`. The orchestrator checks it with
`python3 tools/orchestration/assert_run.py worker` and runs the done evidence again.

## Report fields

A report of at most 40 lines beside the result: the commits; changed lines in `guard.py`; every existing row or
fixture that flipped, with its file and old and new answer; the reason text of each new kind in full; the hook's
time for a plain command and for the merge form before and after (the figures `test_hook_budget.py` prints or a
timing of your own, named); the planted breaks with the test that caught each; every departure from this brief with
its reason; open risks.

## Size limit

At most 10 commits; at most 500 changed lines in `guard.py`; stop and report at 200 tool calls. Commits: subject in
the imperative with a scope, at most 72 characters, the body says why, `Refs #109`, the trailer line the spawn
message gives; each message checked with `python3 W/tools/commit_msg.py <message file>`.
