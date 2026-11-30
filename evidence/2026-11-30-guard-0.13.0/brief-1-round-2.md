# Brief: the rows of guard 0.13.0, round 2 (tracker item #109, packet M, part 1)

The brief `brief-m1-rows.md` holds in full except where this file changes it. Base: your commit `7742ffe` on
`feat/guard-0.13.0`. Add ONE new commit on top (do not amend), test file only, `Refs #109`, the subject names round 2
of the rows.

## Changes the orchestrator decided (not to reopen)

1. **M1 is `logged`, not `silent`.** Plan section 6, line 8 says the merge "runs with no ask and is logged"; the
   brief's "logged as today's silent calls are" was the orchestrator's error (on the host a silent call writes no
   line). Every M1 row: expected `logged`, rule `tracker-guard`, so `hook pre` gives no answer and the last
   decision line's rules are `{"tracker-guard": "logged"}` (the check `test_the_merge_row` already makes for
   `logged`). Audit trail: each merge that runs unasked leaves a line.
2. **One M1 row and one M2 row in the client boundary** (the merge's answer does not depend on the boundary).
3. **New rows, each with today's verdict found by a probe of 0.12.3 in your scratch folder** (`kept` if today's
   verdict is already the one below, `new` otherwise):
   - silent neighbours of the identity rows: `GIT_AUTHOR_DATE=<date> git commit -m x`, `GIT_COMMITTER_DATE=<date>
     git rebase main`, `export GIT_COMMITTER_DATE=<date>` (no identity: silent)
   - `git config --worktree user.name x`, `git config include.path <file>`, `git config
     includeIf.gitdir:/x/.path <file>`, also with `--global`: deny (they change the clone's identity indirectly)
   - `export GIT_AUTHOR_NAME=x && git commit-tree <tree> -m m`: deny (the `export` alone is a deny; the stricter
     verdict wins)
   - `HOME=<dir>` and `XDG_CONFIG_HOME=<dir>` as a prefix or through `env` on a `gh` or `git` command: deny (the
     same as `GH_CONFIG_DIR=`: another config, another login or identity); neighbours silent: `HOME=<dir> python3
     -m pytest`, `XDG_CONFIG_HOME=<dir> ruff check tools`
   - writes of `main`: `git checkout -B main <commit>`, `git switch -C main <commit>`, `git branch -M feat/x main`,
     `git branch -m feat/x main`, `git update-ref --stdin` with `update refs/heads/main <sha>` on the line: deny
     (criterion 3's "write `main`"); neighbours keep today's verdict: `git checkout -B feat/x`, `git switch -c
     feat/y`, `git branch -m feat/x feat/y`
   - `gh auth status -t`: deny (kept if today denies it)
4. **Left out, by decision** (name them in the report's named limits, write no row): `echo $GH_TOKEN` and
   `printenv GH_TOKEN`; `GIT_CONFIG_NOSYSTEM`; a harness `create_or_update_file` into the four new places (a
   remote write, not the working tree's copy that `guard-config` guards).
5. **Kept as you wrote them:** `git replace` stays a deny (criterion 2's "asks" would be weaker; never weaker
   wins); a new deny in a box is the rule's own deny with no box prefix; `.git/config` writes go to `secret-write`
   and `secret-shell`.

## Done evidence

As in `brief-m1-rows.md`, with evidence 5 corrected: run it with the worktree as the working directory
(`sh <scratch>/in-worktree.sh W ...`) and `--deselect tools/guard/tests/test_guard_0130.py` (the rootdir-relative
node id). Add evidence 5 on Python 3.9 too. Update `W/result.json` for the new head; the report (at most 25 lines)
names the commit, the new rows per item above with today's verdict for each, and any departure.

## Size limit

One commit; at most 150 more lines in the test file; stop and report at 60 tool calls.
