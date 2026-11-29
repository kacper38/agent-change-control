# Round 4 for part 1 of item #119: two ways the new lock can wait for ever

Asked of the first worker after its third result (head `ecf3fd0`). The rename lock is accepted as built; the
orchestrator read it and found two cases in which a call never ends. Paths and rules are those of
`brief-1-toolchain.md`; what is not named here does not change.

## The two cases

A token `held.<pid>` counts as held while `kill -0 <pid>` succeeds. That goes wrong when the number is alive but
is not a build:

1. **The token carries the caller's own pid.** In a container every run starts at the same low numbers, so a
   build that was killed leaves `held.7`, and the next run's `build.sh` is pid 7 again. It cannot take `free`,
   finds `held.7`, sees that pid 7 is alive (itself) and waits for ever, and so does everybody else.
2. **The number belongs to another live process**: the container's first process, or any process after the
   numbers have wrapped on a host. Every call waits for ever.

## What changes in `build.sh`

1. A token named with the caller's own pid is the caller's: it was left by an earlier process of that number,
   since this call has not taken the lock yet. The call goes on as the holder and says so.
2. The wait has an end. After 300 seconds without the lock the call refuses, names the token it waited for, and
   says that no build may be running and how to free the lock by hand (the one `mv` of that token to `free`). The
   number is a constant in the script, no option and no environment variable; a test shortens it by replacing it
   in its copy of the script, a replacement that must match exactly once.
3. The header comment names both.

## Tests

- A token with the caller's own pid: start the script through `sh -c '...; exec sh <script> build'`, so the token
  planted by the first shell carries the pid the script then runs with; the build goes on.
- A token of a live process that is no build (the test's own pid): with the wait shortened in the copy, the call
  refuses, exits non-zero, names the token and leaves it in place.

## Done evidence

The nine lines of the brief again, all with exit code 0 (line 2: 10,105 passed and 9 skipped before your change;
line 9: `git -C W diff --name-only ecf3fd0..HEAD`), and `result.json` for the new head.

## Report

At most 10 lines: the commit, the test counts, anything done otherwise and why.

## Size limit

One commit, at most 20 changed lines in `build.sh` and 45 new lines of tests; nothing rewritten, nothing pushed.
Stop and report at 50 tool calls.
