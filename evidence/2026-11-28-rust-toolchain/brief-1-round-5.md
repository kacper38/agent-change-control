# Round 5 for part 1 of item #119: three findings of the first review

Asked of the first worker after the first `fresh-review` round of pull request #120 (1 MAJOR and 5 MINOR; three of
the six are yours, two are the guard worker's, one is the orchestrator's record). The branch tip is `520f1f0`: your
`8f1b9d1` and three commits of prose on top. Paths and rules are those of `brief-1-toolchain.md`; what is not named
here does not change, and `tools/guard/` stays forbidden.

## 1. MAJOR: a cargo configuration without extension inside `tools/rs/.cargo/` is not refused

Step 2 of `build.sh` starts at the folder above `tools/rs`, so `tools/rs/.cargo/config` is never looked at. Cargo's
documentation says that where `config` and `config.toml` lie in one folder the file without the extension is used.
The source digest covers `.cargo/config.toml` only, so one untracked file could point `[source.crates-io]`
elsewhere or set `build.rustc-wrapper` or a linker, while the vendor check passes and the program carries the
commit's digest.

- First show what the pinned cargo does, in a container of the pinned image and with the compiler by its full path
  (no host cargo, no proxy): a copy of the committed workspace with a `tools/rs/.cargo/config` beside the committed
  `config.toml`, once with a setting that would show (another target folder, say) and once with a broken line. The
  script and its output go to your scratch folder; the report says in one sentence what cargo 1.100.0 did.
- Whatever it did, `build.sh` refuses before cargo starts when `tools/rs/.cargo/` holds anything but `config.toml`
  (a file, a folder or a link of any other name), and names the entry. The header comment's step 2 says so.
- A test beside `test_a_cargo_configuration_above_tools_rs_is_refused`: `config`, and one entry of another name.

## 2. MINOR: the guard test reads the local override of whichever checkout runs the suite

`guard_answer` puts the event's folder at the repository's root, and the guard loads its configuration from the
event's folder, the untracked `.claude/guard.local.json` included. In a checkout whose local file switches
`delete-guard` off (the owner's main checkout does), the control test fails and the silence cases pass for a reason
that has nothing to do with the scripts.

- The event's folder becomes a temporary repository made by the test: `git init`, a copy of the committed
  `.claude/guard.json` and copies of `tools/rs/build.sh` and `tools/rs/vendor.sh` at their paths, and no local
  file. The relative forms then read the copies; the two absolute forms keep naming the scripts of the checkout.
  The guard that answers stays the one of the checkout.
- Show that it holds, in your scratch folder and not in the suite: an archive of the head, `git init` in it, a
  `.claude/guard.local.json` that switches `delete-guard` off, and the two guard tests run there, before your
  change (the control fails) and after it (26 pass). The outputs go to your scratch folder.

## 3. MINOR: `vendor.sh` has no test

What it refuses before it starts docker can be tested without docker, in a copy of the script in a temporary
folder:

- a wrong call (an unknown word, two arguments): exit code 2 and the usage line;
- `inside` where no container is: refused. That test carries a `skipif` for a machine where `/.dockerenv`
  exists (the box runs the suite in a container); `skipif` is the one skip the test guard allows;
- a `toolchain` file with another version than the image's tag: refused, naming the pin, and a fake `docker` on
  the `PATH` was not started;
- no `docker` on the `PATH`: refused;
- the write mode where `vendor/` exists: refused with "deletes nothing", and the fake `docker` was not started.

## Done evidence

The whole suite is the orchestrator's to run this time. Yours, all with exit code 0: `ruff check W/tools`;
`PY 3.13` and `PY 3.9` on `W/tools/rs`; `sh W/tools/rs/build.sh` with each of the four verbs; `sh
W/tools/rs/vendor.sh check`; `git -C W status --porcelain` shows only `?? result.json` and the untracked evidence
folder; `git -C W diff --name-only 520f1f0..HEAD` names only `tools/rs/build.sh` and files under `tools/rs/tests/`.
`result.json` for the new head.

## Report

At most 12 lines: the commits; what cargo did with the second configuration file; the test counts; the two runs of
the demonstration of point 2; anything done otherwise and why.

## Size limit

At most 2 commits; at most 12 changed lines in `build.sh`, none in `vendor.sh` (if a test shows a defect there,
stop and report it), at most 110 new or changed lines of tests; nothing rewritten, nothing pushed. Stop and report
at 70 tool calls.
