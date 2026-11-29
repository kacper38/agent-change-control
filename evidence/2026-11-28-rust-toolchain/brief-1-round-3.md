# Round 3 for part 1 of item #119: `build.sh` must be silent for the guard, so its lock deletes nothing

Asked of the first worker again, after part 2 (the guard's Rust rows, another worker's four commits) landed on the
branch; the tip is `b85e8ce`. Paths and rules are those of `brief-1-toolchain.md`; what is not named here does not
change, and `tools/guard/` stays forbidden.

## What the orchestrator found

The item says `tools/rs/build.sh` is the one way to build that needs no answer. A probe of the guard with the
event's folder at the repository root says otherwise:

- `sh tools/rs/build.sh build` and `bash tools/rs/build.sh build` ask. The rule `delete-guard` reads a script that
  is named behind an interpreter and asks when its text holds a delete pattern (`DELETE_RE` in
  `tools/guard/guard.py`: `rm`, `rmdir`, `unlink`, `trash`, `shred` or `truncate` at a command position,
  `find ... -delete`, `xargs rm`, and more). `build.sh` holds `rm -f` and `rmdir`, both for its lock.
- `tools/rs/build.sh build` is silent, but the file is committed without the executable bit (`100644`), so that
  form does not start in a fresh checkout.

On this machine the owner's private override hides the first ask, which is why no call of yours met it.

## What changes

1. **The lock deletes nothing.** One way that needs only renames: a token file under `target/` that exists while
   the lock is free; taking the lock renames it to a name that carries the taker's pid; giving it back renames it
   to the token's name. A held name whose pid is gone is taken over by renaming it to one's own name, so one
   rename decides who wins, and the race of the old take-over (named in round 2) is gone with it. The first call
   in a tree makes the token so that two first calls cannot both make it. You may build it another way if these
   hold: no two calls hold the lock at once, also at a take-over; a killed build's lock is taken over by the next
   call; the lock is given back on EXIT, HUP, INT and TERM as now; and the script holds no delete of any kind,
   which the test of point 3 decides. The header comment follows.
2. **Both scripts are executable in git** (`100755`): `build.sh` and `vendor.sh`. A test reads the modes from
   `git ls-files -s`.
3. **A test that the guard of this checkout is silent on the scripts** (`tools/rs/tests/test_build_sh.py`). It
   starts `python3 tools/guard/guard.py hook pre` as a process with a `PreToolUse` event of the tool `Bash` whose
   `cwd` is the repository's root, in an environment built from nothing (`PATH`, a `HOME` and a
   `KZ_TELEMETRY_DIR` under the test's temporary folder, `KZ_HOST_INSTALL=ask`; nothing inherited, so CI's
   variables do not reach it), and expects no output and exit code 0 for: each of the four verbs in the forms
   `sh tools/rs/build.sh <verb>`, `bash tools/rs/build.sh <verb>`, `tools/rs/build.sh <verb>`,
   `./tools/rs/build.sh <verb>` and the absolute path with and without `sh`; and `sh tools/rs/vendor.sh check`.
   One control in the same test file: a script in the temporary folder that holds `rm -f x`, called as
   `sh <that script>`, asks. Without the control a guard that is switched off would pass the test.
4. The lock's tests follow (two calls at once, the take-over of a lock left by a gone process), and one is new:
   after a build that was killed, and after one that failed, the next call runs.

## Done evidence

The nine lines of the brief again, all with exit code 0, with two changes: line 2 is the whole suite as it now
stands with part 2 (10,077 passed and 9 skipped before your change), and line 9 reads
`git -C W diff --name-only b85e8ce..HEAD`. `result.json` for the new head.

## Report

At most 15 lines: the commits; how the lock works, in three sentences; the test counts; what the guard answers
for each form (from the new test); anything done otherwise and why.

## Size limit

At most 2 commits, 60 changed lines in `build.sh` and 90 new lines of tests; nothing rewritten, nothing pushed,
no change under `vendor/`, to `Cargo.lock`, `vendor.sha256` or `tools/guard/`. Stop and report at 80 tool calls.
