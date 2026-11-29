# Round 2 for part 1 of item #119: the workspace, the vendored crates and the build wrapper

Asked of the same worker after its first result (head `f21488e`), which stopped at a stop condition of the brief:
two vendored crates carry a `rust-toolchain.toml`, so the test "no such file in the tracked tree" fails. The
orchestrator read `build.sh`, `vendor.sh` and the program before writing this. Paths and rules are those of
`brief-1-toolchain.md`; what is not named here does not change.

## The decision on the stop

`vendor/` stays exactly as cargo wrote it. The rule "no `rust-toolchain` file" holds for every tracked file outside
`tools/rs/vendor/`. Inside `vendor/` such a file may exist only when it names neither a `channel` nor a `path`: one
test for the first half, one for the second, the second reading every `rust-toolchain` and `rust-toolchain.toml`
under `vendor/`. The orchestrator records the exception with your probe's facts.

## What changes in `build.sh`

1. Cargo reads `config.toml` and `config` in its home folder, and `build.sh` sets that home to
   `tools/rs/.cargo-home/`, which git ignores and the source digest does not cover. Refuse when either file exists
   there, naming it, before cargo runs.
2. `find ... -type f` does not see a link. Cargo follows one, so a linked source file is compiled and not hashed.
   Refuse when anything under `vendor/` or under `guard/` is neither a regular file nor a folder, naming the first
   ones. The vendor refusal covers `build`, `test` and `clippy`; the one for `guard/` covers every verb.
3. The new program is written to one fixed name, `bin/.guard.new`. After a lock is taken over, two calls can hold
   it at once (one reads the dead holder's pid, the other takes the lock, the first then removes it), and both
   would write that one file. Give the temporary file a name of the process (`$$`), so the rename stays whole
   whatever the lock does. The take-over itself stays as it is; say in the header comment that the lock saves work
   and that the rename is what keeps a reader from a half-written file.
4. The refusal of a cargo configuration above `tools/rs` says it "lies outside the repository"; a file at the
   repository's root does not. Say "above tools/rs".

## What changes in the program

5. `#![forbid(unsafe_code)]` at the top of `main.rs`.

## Tests

One row or test for each of 1 and 2 (a planted `config.toml` and a planted `config` in the cargo home; a link
under `vendor/`; a link under `guard/`), and one for the lock: a lock folder left by a process that no longer
exists is taken over and the build goes on; your result named that path as not exercised.

## Done evidence

The nine lines of the brief again, all with exit code 0, and `result.json` for the new head. Line 5 (the container
without network) runs on an archive of the new head.

## Report

At most 15 lines: the commits, the test counts, anything of the above you did otherwise and why.

## Size limit

At most 2 commits, 60 changed lines in `build.sh` and 90 new lines of tests; nothing rewritten, nothing pushed,
no change under `vendor/`, to `Cargo.lock` or to `vendor.sha256`. Stop and report at 80 tool calls.
