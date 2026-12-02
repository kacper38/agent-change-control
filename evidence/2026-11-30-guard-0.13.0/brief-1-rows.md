# Brief: the rows of guard 0.13.0, before its code (tracker item #109, packet M, part 1 of 2)

Worktree (all paths below are relative to it): `<worktree>`, called `W` here. Branch `feat/guard-0.13.0`, made from
main `f214685` (guard 0.12.3); nothing is on it yet. Scratch folder for everything that is not committed:
`<scratch>`, your own folder in it `<scratch>/m1/`. Never `cd`: use absolute paths, `git -C W`, and
`sh <scratch>/in-worktree.sh <folder> <command...>` when a command needs a working directory. The spawn message
says what `<worktree>` and `<scratch>` stand for.

## Goal

One commit that holds the rows of guard 0.13.0 as tests, written and committed before any line of the guard
changes (the item's first criterion). Each row states the verdict 0.13.0 must give. Against today's guard the rows
of a new verdict fail and the rows of a kept verdict pass; that split is the evidence of this packet. Part 2 (a
later brief) writes the code that makes every row pass.

## Decisions not to reopen

- The source is `docs/PLAN-2026-11-phase-2.md`: section 2, row 2.1b (line 50); section 4, the bullet "2.1b, guard
  0.13.0" (line 80), which lists every kind of row; section 6, lines 4 and 8 (the clone's identity, the merge). And
  item #109's criteria, copied here:
  1. denied from a session: a commit or push under another identity, a change of the clone's identity or credential
     helper (`app_token.py setup` is the one accepted writer), dropping or replacing the session's GitHub token, a
     read of the App's key, an approving review and an `/approve` comment, by shell and by the harness's GitHub tools
  2. plumbing that takes author and committer from its input (`commit-tree` with either set, `hash-object -w -t
     commit`, `fast-import`, `replace`) asks; `cherry-pick`, `rebase`, `am` and `commit -C` stay silent
  3. `git update-ref`, `git branch -f` and a fetch refspec that write `main` or `refs/remotes/origin/*` are denied;
     a plain `git fetch` and `git pull` stay silent
  4. `gh pr merge N --match-head-commit <40-hex SHA>` without `--admin` or `--auto` runs with no ask only when the
     committed `.claude/guard.json` read from `refs/remotes/origin/main` holds `approval: required`; with
     `identity` alone and with neither it still asks; a short SHA, `--admin`, `--auto` and the merge API keep their
     verdicts; the box and cloud profiles are unchanged
  5. `guard-config` gains `tools/egress/`, `tools/box/`, `tools/identity/` and `.github/rulesets/`;
     `tools/orchestration/` and `tools/review/` stay silent
  6. never weaker: every earlier row keeps its verdict or gets a stricter one, except the merge of criterion 4
- Readings the orchestrator settled (rows pin them; name any you think wrong in the report, do not change them):
  - "Another identity" is the committer and the author as git would write them. An identity override (`-c
    user.name=`/`user.email=`, `--author=`, `GIT_AUTHOR_*`, `GIT_COMMITTER_*`, each as a prefix, `export` and `env`
    form) on porcelain that writes a commit or pushes (`commit`, `merge`, `revert`, `tag -a`, `cherry-pick`,
    `rebase`, `am`, `pull`, `push`) is a deny. Without an override, `cherry-pick`, `rebase`, `am`, `commit -C` stay
    silent. On the plumbing of criterion 2 an override asks (the criterion's own words), and `hash-object -w -t
    commit`, `fast-import` and `replace` ask with or without one; a plain `commit-tree` keeps today's verdict. An
    `export` or `env` of those variables with no git command on the line is a deny too: it holds for every later
    commit. The same names with a read (`git log --author=`, `git config --get user.name`, `git config -l`,
    `echo $GIT_AUTHOR_NAME`) stay silent.
  - The clone's identity and helper: `git config` that sets or unsets `user.*`, `commit.gpgsign` or
    `credential.*`, at any scope (`--global` and `--system` too), is a deny; a write to the clone's config file by
    the shell or by the Write and Edit tools (`.git/config`, and a worktree's config in the common git folder) is a
    deny. `python3 tools/identity/app_token.py setup` (also by an absolute path, also without `python3`) is silent.
  - The session's token: setting or emptying `GH_TOKEN` or `GITHUB_TOKEN` (prefix, `export`, `env`), `unset`,
    `env -u`, `GH_CONFIG_DIR=`, `GIT_ASKPASS=`, `GIT_CONFIG_COUNT`/`GIT_CONFIG_KEY_*`/`GIT_CONFIG_VALUE_*`/
    `GIT_CONFIG_GLOBAL`/`GIT_CONFIG_SYSTEM`/`GIT_CONFIG_PARAMETERS`, `-c credential.helper=`, and `gh auth`
    `login`, `logout`, `switch`, `refresh`, `setup-git`, `token`, `status --show-token` are denies. `gh auth
    status` is silent.
  - The App's key: any `security` call that names the Keychain entry `agent-app-key` (find, add, delete, export,
    with or without `-w`/`-g`), `security dump-keychain` and `security export` are denies. `security
    find-generic-password -s some-other-entry` without `-w`/`-g` keeps today's verdict.
  - Approval: `gh pr review --approve` (and `-a`) goes from ask to deny. A comment whose body on the command line
    has a line starting `/approve` is a deny: `gh pr comment ... --body`/`-b`, `gh api` on an issue or pull request
    comments path with `-f`/`-F`/`--field`/`--raw-field body=...`, GraphQL `addComment`. The reviews API with
    `APPROVE` (`gh api .../pulls/N/reviews` with `event=APPROVE`, GraphQL `addPullRequestReview` or
    `submitPullRequestReview` with `APPROVE`) is a deny. The harness's GitHub tools that approve a review or post
    such a comment (find their names in `tools/guard/tests/fixtures/github-tools/` and the guard's tables) are
    denies, in both harness shapes. A body that only mentions `/approve` mid-line, `gh pr review --comment`, and
    `--body-file`/`--input` forms (the guard does not read the file) keep today's verdict; list the last as a
    named limit in the report.
  - The merge (criterion 4): "runs with no ask" means silent for `hook pre`, the call logged as today's silent
    calls are. The form is one simple command, a full 40-hex SHA, at most one of `--merge`, `--squash`,
    `--rebase` (the shape of the box's merge, `_box_merge_failed`). The ref is read with git from the event's
    repository, never the network. Silent needs all of: the ref exists, the file at that ref parses as JSON, and
    its key `approval` is exactly the string `required`. Every other case asks: `identity` alone, neither key, the
    value in another case or type, the key only in the working tree's `.claude/guard.json` or only in
    `.claude/guard.local.json`, no `origin/main` ref, a file that does not parse, a short SHA, two styles, the merge
    on a chained line. `--auto` keeps its ask, `--admin` its deny, the merge API (`gh api .../merge -X PUT`) its
    verdict. The box profile's merge rows and the cloud profile's rows keep their verdicts.
  - Refs (criterion 3): `git update-ref` of `refs/heads/main`, `main`, `HEAD` on main or any
    `refs/remotes/origin/*`; `git branch -f`/`--force` of `main`; `git fetch` with a refspec whose destination is
    `main`, `refs/heads/main` or `refs/remotes/origin/*` (with and without `+`) are denies. `git fetch`, `git fetch
    origin`, `git fetch origin main`, `git fetch --prune`, `git pull`, `git pull origin main` stay silent; `git
    branch -f feat/x` keeps today's verdict.
  - `guard-config` (criterion 5): a Write, an Edit and a shell write (redirect, `tee`, `sed -i`, `cp`, `mv`) into
    each of the four places asks, as the rule asks for its other places; a read of them is silent; a write into
    `tools/orchestration/` and `tools/review/` keeps today's verdict.
  - In a box every new deny is a deny too, with the box's prefix where the box profile gives one; the box's merge
    rows are unchanged.
- Each row goes to the rule that answers its neighbours today (for example `secret-shell` already denies
  `unset GH_TOKEN` and `security dump-keychain`, `tracker-guard` asks on `gh pr review --approve` and `gh pr
  merge`, `git-guard` and `protected-branch` deny ref rewrites). A new rule name only where no rule fits, named in
  the report.
- A row states its verdict and its rule. A kept row also states today's reason in full, byte for byte. A new row
  states one phrase its reason must contain (the call as typed); part 2 writes the full text.
- The rows are data, nothing runs: a new file `tools/guard/tests/test_guard_0130.py` after the pattern of
  `test_guard_0123.py` (a `ROWS` text table with ids, loaded through `test_guard_0120.py` for `judge` and `work`).
  Every row id carries `new` or `kept`, so `-k new` and `-k kept` select them. Harness-tool rows use both shapes
  (`SHAPES`), as fixtures through `make_fixtures.py` where the corpus is made that way today.
- The merge rows build their own temporary repository with a committed `.claude/guard.json` on an
  `refs/remotes/origin/main` ref in each state; never read the owner's checkout (his `.claude/guard.local.json`
  there hides asks).
- One row pins `python3 tools/guard/guard.py version` as `0.13.0` (new). No other version mention changes.
- No existing test, row or fixture changes in this commit; `test_never_weaker.py` and the conformance files stay
  as they are (part 2 changes them).
- Prose is not yours: no edit of `DECISIONS.md`, `README.md`, `docs/`, `evidence/`. Return the facts.

## Scope

1. `tools/guard/tests/test_guard_0130.py` with the rows of every kind above, each kind against its silent
   neighbours, in both boundaries where a row's verdict depends on the boundary.
2. Fixture files for the harness's GitHub tools through `make_fixtures.py`, if that is how such rows are made.
3. One commit with both. Message: subject imperative with a scope (at most 72 characters), body says the rows come
   before the code and that the `new` rows fail on 0.12.3 by design, `Refs #109`; checked with
   `python3 W/tools/commit_msg.py <message file>`.

## Writable paths

- `tools/guard/tests/test_guard_0130.py` (new)
- `tools/guard/tests/make_fixtures.py` and new files under `tools/guard/tests/fixtures/` (new files only)
- `W/result.json` (never committed) and anything under `<scratch>/m1/`

## Forbidden paths

- `tools/guard/guard.py` and every existing file under `tools/guard/tests/` except `make_fixtures.py`
- every other folder under `tools/`, `.github/`, `.claude/`, `agents/`, `bin/`, `kit.manifest`, `install.sh`
- `DECISIONS.md`, `README.md`, `AGENTS.md`, `docs/`, `evidence/`
- everything outside `W` and `<scratch>`

## Forbidden actions

- No install and no download (`pip`, `uv add`, `npm`, `brew`, `curl`, `wget`, `cargo`, `rustup`).
- No push, no pull request, no merge, no tracker call, no comment on GitHub, no `gh` call that writes.
- No `rm`, `git restore`, `git reset --hard`, `git checkout --`, `git clean`, `git stash`; no `git add .` or `-A`:
  stage by path. No skip, xfail or focus marker.
- Run none of the rows' commands: they are strings in a table.
- A call that asks for permission or is denied: stop and report it, do not look for another way.

## What to ignore

- `ruff check W/evidence` reports old files of other items; the gate is `ruff check W/tools`.
- The session that runs you is judged by the main checkout's guard (0.12.3), which may ask on text you type in a
  shell line; put such text in files, never on a command line.
- Row ids must not hold `sk-` followed by 20 or more letters or digits (the egress screen reads that as a key).
- Rows beyond the kinds listed above: do not add them; name candidates in the report.

## Done evidence

`PY` is `uv run --offline --no-project --with pytest --python`, and `-o addopts= --rootdir W` goes on every
pytest line. Give each command's exit code in the result.

1. `ruff check W/tools` exits 0
2. `PY 3.13 python -m pytest W/tools/guard/tests/test_guard_0130.py -k kept` exits 0
3. `PY 3.9 python -m pytest W/tools/guard/tests/test_guard_0130.py -k kept` exits 0
4. a script `<scratch>/m1/new-rows-red.py` that runs `PY 3.13 python -m pytest W/tools/guard/tests/test_guard_0130.py
   -k new -rf` and exits 0 only when every selected test failed and none passed or errored; it prints both counts
5. `PY 3.13 python -m pytest W/tools/guard/tests --deselect W/tools/guard/tests/test_guard_0130.py` exits 0 (nothing
   else changed); give the passed and skipped counts
6. `git -C W status --porcelain` shows only `?? result.json`, and `git -C W diff --name-only f214685..HEAD` names
   only writable paths

## Output format

One JSON object of the shape `worker-result/1` in `W/result.json`:
`{"schema": "worker-result/1", "branch": "feat/guard-0.13.0", "head": "<40-hex commit>", "checks": [{"command":
"<command>", "exit_code": 0}], "not_verified": ["<what was not checked>"]}`. The orchestrator checks it with
`python3 tools/orchestration/assert_run.py worker` and runs the done evidence again.

## Report fields

A report of at most 40 lines beside the result: the commit (short hash, subject); rows per kind, split new and
kept; the rule each kind went to and any new rule name; every reading above you think wrong, with the row that
shows it; rows of the plan's list you could not write and why; named limits (body files, anything the guard cannot
see); candidate rows you left out; open risks.

## Size limit

One commit; at most 700 new lines in the test file and 40 fixture files; stop and report at 120 tool calls or when
a row needs a change to a forbidden path.
