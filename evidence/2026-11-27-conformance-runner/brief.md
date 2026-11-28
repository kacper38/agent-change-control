# Brief: the conformance runner for the guard (tracker item #116)

Worktree (all paths below are relative to it): `<worktree>`,
called `W` here. Branch `feat/guard-conformance`, cut from `main` `f64c875`. Your shell starts in another checkout:
never `cd`; use absolute paths and `git -C W`.

## Goal

A tool that feeds recorded cases to any executable through the guard's command line and compares what comes back,
byte for byte, with recorded answers of the Python guard (`tools/guard/guard.py`, version 0.12.2). It is the yardstick
for a port of the guard to Rust: the Rust program is done when it passes this run. So the runner must be proven to
notice a wrong guard, and its answers must not depend on the machine it runs on.

## Decisions not to reopen

- Standard library only, Python 3.9 and later. The runner lists and runs cases under a plain `python3`; `pytest` is
  needed only by the test files. No change to the guard: if the guard seems wrong, report it, do not fix it.
- The guard is driven only through its command line (`guard.py hook <target> [--wrapper claude|github]`, `version`,
  `rules`, `help`), as a subprocess, with the event on standard input. Nothing is imported from `guard.py` by the runner.
- Compared for every call of a case: exit code, standard output and standard error as bytes. Compared after the case:
  every file under the case's telemetry folder, by relative name and content. The only things taken out before
  comparing: the case folder's absolute path (replaced by `<CASE>`), the fields `ts` and `build` of a JSON log line,
  and the time stamp in the name of a capture file. Nothing else is relaxed in this packet, not even the text of a
  Python exception in an exit-1 answer; a later step decides that.
- The recorded answers are a committed golden file of full answers (not digests), one JSON line per case, sorted by
  case id, written only by an explicit `record` command and never by a test. Bytes that are not UTF-8 must survive.
- Every case runs in a fresh folder outside any git repository (the runner refuses to start when a folder above its
  root holds `.git`), laid out as `repo/` (the event's `cwd`), `home/` (`HOME`), `telemetry/` (`KZ_TELEMETRY_DIR`)
  and `claude-config/` (`CLAUDE_CONFIG_DIR`). `repo/.claude/guard.json` is always written: the case's `config`, or
  `{}`. A fixture event records `cwd` as `/work/repo`; every occurrence of that string in the event is replaced by
  the case's `repo/` path, because the guard loads its configuration from the event's `cwd` (`guard.py:6348`, `:208`).
- The environment of a call is built from nothing: `PATH`, the four folders above, `KZ_HOST_INSTALL=ask`, what git
  needs to see no repository or configuration above the case (`GIT_CEILING_DIRECTORIES`, `GIT_CONFIG_NOSYSTEM`,
  `GIT_CONFIG_GLOBAL`), what byte-identical output on macOS and Linux needs, and what the case itself sets. Nothing
  is inherited: on CI `GITHUB_ACTIONS` is set, and `host_install: auto` reads it and `/.dockerenv`
  (`disposable_environment`, `guard.py:3984`), so `auto` is machine-dependent and is left out by name.
- Planted breaks are made in a temporary copy of `guard.py` placed at the same depth (`<tmp>/tools/guard/guard.py`),
  each by a replacement that must match exactly once. The unpatched copy at that place must pass every case: that is
  the control, and it shows the answers do not depend on where the guard file lies.
- Prose is not yours: no edit of `DECISIONS.md`, `README.md` or `docs/`. Return the facts; the orchestrator writes them up.

## Scope

1. `tools/guard/tests/conformance/conformance_runner.py` (and a second module for the cases if it reads better): a
   command line with `run --guard "<command line>"` (the case's arguments are appended; exit 0 only when every case
   matches; a compact list of the differing cases, the first of them in full), `record --guard "<command line>"`
   (writes the golden file), `--reference "<command line>"` in place of the golden file (compare two programs live),
   `--only <id prefix>` and `--jobs N` (calls run in parallel; default from the CPU count, at most 8).
2. The cases, built at run time from the files on disk, with stable ids:
   - every fixture `tools/guard/tests/fixtures/<rule>/<harness>/<allow|ask|deny>/*.json` (1,573) as
     `hook <rule> --wrapper <claude, or github for copilot>`, with `_fixture.config` as the case's configuration and
     `_fixture.files` written where `test_fixtures.py` writes them; a `scratch-md` case needs `repo/` to be a
     repository root, as that test arranges by a patch;
   - the 28 files under `fixtures/_shapes/` and the 3 under `fixtures/_crash/` as `hook pre`;
   - every row of the text tables that `test_never_weaker.py:167` (`_table_inputs`) reads from `test_table_forms.py`,
     `test_bypass_forms.py` and `test_deploy_ask.py` (about 3,600 rows), as `hook pre --wrapper claude` on the event
     that `_event` (`:215`) builds, with `repo/` a git repository on the row's branch (`current_branch`,
     `guard.py:2233`, asks git) and the row's boundary in the configuration. Read the table constants with `ast`:
     those modules import `pytest`;
   - command-line cases: `version`, `rules`, `help`, no arguments, an unknown rule, `hook capture`, `hook post` after
     an asked call, `hook fan-out` with the earlier spawns it counts (a case may hold several calls in order in one
     folder), a Copilot event through `--wrapper claude`;
   - at least 20 knob cases on a few events each: `KZ_RULES_OFF`, `KZ_BOUNDARY=client`, `KZ_HOST_INSTALL=off`,
     `KZ_PROTECTED_BRANCHES`, `KZ_SCRATCH_MD`, `CLAUDE_CODE_REMOTE=1` (the cloud profile), `guard.local.json`.
3. `tools/guard/tests/conformance/golden/`: the recorded answers of the Python guard.
4. `tools/guard/tests/conformance/test_conformance.py`: the golden file is exactly what the Python guard answers now
   (same ids, same answers); the counts are asserted (1,573 fixtures, 28 shapes, 3 crash inputs, the table rows), so
   an empty run cannot pass; two false programs fail the run (one always silent, one that always denies) and the
   test says how many cases each fails; the answers are the same from two different case roots.
5. Faithfulness, in the same test file: for each fixture the verdict of its answer equals its folder's (`allow` =
   silent); for each table row the `hook pre` verdict is at least as strict as the row's own expected word. Every
   difference stands in a committed list with its reason; an unlisted difference fails, and so does a listed one
   that no longer happens (the pattern of `CHANGES` in `test_never_weaker.py`).
6. `tools/guard/tests/conformance/test_conformance_breaks.py`: at least ten planted breaks, each caught (the run
   fails and names at least one case), run on the subset of cases that can see the break to keep the time down.
   Among them: a rule that stays silent, an ask turned into a deny, a changed reason text, a wrong exit code on
   deny, a crash swallowed into exit 0, a field dropped from the decision log, a lost `stderr` line on deny, a
   changed key order or spacing in the JSON answer, a rule left out of `hook pre`, a `skipped` line no longer
   written. Plus the control named above.

## Writable paths

- `tools/guard/tests/conformance/` (new)
- `result.json` at the root of `W` (the worker result; not committed)
- scratch files: `<scratch>/`

## Forbidden paths

- `tools/guard/guard.py`, every existing file under `tools/guard/tests/` (tests, `conftest.py`, fixtures, baselines)
- `.github/`, `.claude/`, `pyproject.toml`, `kit.manifest`, `DECISIONS.md`, `README.md`, `docs/`, `evidence/`
- every other worktree and the main checkout

## Forbidden actions

- No push, no merge, no pull request, no comment on the tracker, no `git add .` or `git add -A` (stage by path).
- No install of any kind (`pip install`, `uv add`, `uv pip`, `brew`, `npx`, `curl | sh`); `uv run --offline` only.
- No `rm`; temporary folders go under the scratch folder or pytest's `tmp_path`.
- No skip marker and no `xfail` in the new tests; no `--no-verify`.
- No change of a commit that is not yours; no rewrite of `main`.

## What to ignore

- The box profile: a guard copy a session can write is no judge and answers as on the host
  (`test_box_profile.py:195`), so no case for it.
- `host_install: auto`, for the reason above. The guard's own speed. Tidying of the existing tests.
- Untracked `evidence/2026-11-27-conformance-runner/brief.md` (this file): leave it unstaged.

## Done evidence

Each of these, run as written, with `W` replaced by the worktree path:

- `uv run --offline --no-project --with pytest --python 3.13 python -m pytest -o addopts= --rootdir W W/tools/guard/tests/conformance` exits 0;
- the same with `--python 3.9` exits 0 (if the offline cache has no pytest for 3.9, say so under `not_verified`);
- `uv run --offline --no-project --with pytest --python 3.13 python -m pytest -o addopts= --rootdir W W/tools/guard/tests` exits 0 with no test fewer than before your change;
- `ruff check W/tools` prints `All checks passed!`;
- `python3 W/tools/guard/tests/conformance/conformance_runner.py run --guard "python3 W/tools/guard/guard.py"` exits 0;
- `git -C W status --short tools/guard/guard.py tools/guard/tests/fixtures` prints nothing.

Commits: one topic each, in this order where it fits: the golden data in a commit of its own that holds nothing
else (a review of the code is run from that commit on, since the data is too large for it), the runner and cases,
the tests, the planted breaks. Each message passes `python3 W/tools/commit_msg.py <message file>`, ends its body
with `Refs #116`, and carries the co-author trailer of your own model, not anyone else's.

## Output format

One JSON object of the shape `worker-result/1` in `result.json` at the root of `W`:
`{"schema": "worker-result/1", "branch": "feat/guard-conformance", "head": "<40-hex commit>", "checks": [{"command": "<command>", "exit_code": 0}], "not_verified": ["<what was not checked>"]}`,
with one entry in `checks` per line of the done evidence. It is checked with
`python3 tools/orchestration/assert_run.py worker result.json --repo W`.

## Report fields

Your last message, at most 70 lines, no file dumps:

- the commits (short hash and subject);
- the counts of cases per kind, the size of the golden file in bytes, and the seconds of a full run and of the two
  test files on this machine, with the five slowest cases;
- the planted breaks as a table: what was changed, how many cases of how many caught it;
- how many cases each false program fails;
- every listed difference of scope item 5, grouped, with its reason;
- every machine fact the guard reads that you found (environment names, files outside the case folder, the clock,
  the guard's own path, tools looked up on `PATH`) and how each is pinned, or why it cannot be;
- everything you could not reproduce through the command line, and every departure from this brief, with reasons;
- anything in the guard that looks wrong to you (file and line), unfixed.

## Size limit

At most 9 committed files and 1,500 lines of Python in them; the golden data at most 6,000,000 bytes; the two test
files together at most 240 seconds on this machine. Stop and report when one of these does not hold, or when a
decision above cannot be kept.
