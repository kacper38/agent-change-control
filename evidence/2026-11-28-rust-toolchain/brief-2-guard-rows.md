# Brief: the guard asks before a host call of cargo, rustup or rustc (tracker item #119, part 2 of 2)

Worktree (all paths below are relative to it): `<worktree>`, called `W` here. Branch `feat/rust-toolchain`; part 1
of this item (the workspace `tools/rs/`, its vendored crates and `tools/rs/build.sh`) is already on it, and you
build on its head `c877a38`. Scratch folder for everything that is not committed: `<scratch>`, your own folder in it
`<scratch>/b2/`. Your shell starts in another checkout: never `cd`; use absolute paths, `git -C W`, and
`sh <scratch>/in-worktree.sh <folder> <command...>` when a command needs a working directory. The spawn message
says what `<worktree>` and `<scratch>` stand for.

## Goal

Guard 0.12.3: on the host a shell call whose command is `cargo`, `rustup`, `rustc` or a `cargo-<tool>` asks, whatever
its verb. A call through the `rustup` proxy can download a toolchain, and a cargo call without `--offline` can
download crates; the build of this repository goes through `tools/rs/build.sh`, which is offline, pinned and
stays silent. The recorded answers of the conformance run follow the new version in the same pull request.

## Decisions not to reopen

- The rows join the rule `host-install` (`tools/guard/guard.py`, `_hi_judge` and the tables above it). No new
  rule name, no new knob: the modes `auto`, `ask` and `off` and the box, CI and container behaviour of that rule
  hold for the new rows as for its old ones.
- "Its command" is what the rule already reads as a command's head: the first word of a simple command after the
  wrappers the rule knows, by its base name (so also by a path), inside `sh -c`, `eval`, a substitution and the
  other forms exactly as far as the rule reads today for `pip install`. No new reader. A container call
  (`docker run ... cargo vendor`, `docker exec ... cargo add`) stays silent, as `docker run ... pip install` is
  today. The word as an argument (`echo cargo`, `grep rustc file`, `git commit -m "cargo build"`, `ls
  ~/.cargo`) stays silent.
- Whatever its verb: `cargo build`, `cargo test --offline`, `cargo` alone, `cargo --version`, `cargo +1.100.0
  build`, `cargo +nightly --version`, `rustc --version`, `rustc -vV`, `rustc main.rs`, `rustup show`, `rustup which
  cargo`, `rustup --version`, `cargo-clippy`, `cargo-fmt --check`, `cargo-vendor` all ask. The version and help
  probes that the rule exempts for other tools are not exempt for these heads: the proxy may download on any call.
- The rows that ask today (`cargo install`, `cargo binstall`, `cargo add`, `rustup install`, `rustup update`,
  `rustup component add`, `rustup target add`, also with `+<toolchain>` and by a path) keep their answer and their
  reason text, byte for byte.
- The reason of a new ask names the command as typed (head and verb), says in one clause why (the call may
  download a toolchain or crates), names `tools/rs/build.sh build|test|clippy|fmt` as the way that needs no answer
  and a container for everything else, and keeps the prefix and the closing sentence of the rule's other asks.
- `tools/rs/build.sh <verb>`, `sh tools/rs/build.sh <verb>` and the same by an absolute path are silent, and so is
  `tools/rs/vendor.sh`: the rule reads the command, not the script, and the script's download happens in a
  container. Rows pin both.
- The version is 0.12.3. Not 0.13.0: that number belongs to another item whose text is frozen.
- The rows are written before the code (data only, nothing runs), in a new file
  `tools/guard/tests/test_guard_0123.py` after the pattern of `test_guard_0122.py`, and the fixtures for both
  harness shapes come from `tools/guard/tests/make_fixtures.py`, as the corpus is made today.
- An existing row or fixture that expects silence for a host call of one of these heads is changed to ask and
  listed in the report. No test function and no test file is removed, and no skip marker is added.
- The recorded answers: `tools/guard/tests/conformance/golden/guard-0.12.2.jsonl` is moved with `git mv` to
  `guard-0.12.3.jsonl` and written again by the runner's `record` with the guard in place. That rename and its new
  content are ONE commit that holds nothing else; its message names the command and the counts. The constant
  `GOLDEN` in `conformance_runner.py` and the floors and comments in `test_conformance.py` change in the commit
  before it, with the rule (floors only rise). The conformance tests are red between those two commits; the
  message of the first says so.
- The Rust program reports the Python guard's version: the constant `VERSION` in `tools/rs/guard/src/main.rs` follows
  to 0.12.3 (a test of part 1 compares the two), in the commit with the rule.
- Prose is not yours: no edit of `DECISIONS.md`, `README.md`, `docs/` or `agents/`. Return the facts; the
  orchestrator writes them up.

## Scope

1. `tools/guard/tests/test_guard_0123.py`: the rows, with ids. At least: every head with no verb, with a build
   verb, with a probe, with `+<toolchain>`, by a relative and an absolute path, behind each wrapper kind the rule
   reads, inside `sh -c` and a substitution, in a pipeline and after `&&`; the old install rows with their old
   reason; the silent neighbours of the list above; `build.sh` and `vendor.sh`; the three modes; the box and the
   disposable environment (silent as for the rule's other rows); both harness shapes.
2. `tools/guard/guard.py`: the rows in `host-install`, `VERSION = "0.12.3"`.
3. Fixtures through `make_fixtures.py`, and the existing rows and fixtures that must flip.
4. `GOLDEN`, the floors and their comments; the version constant of the Rust program.
5. The recorded answers, in their own commit.
6. Planted breaks, each tried in a copy of the guard in the scratch folder and each failing a test of the suite:
   the new heads taken out; `rustc` alone taken out; the probe exemption given back to `cargo`; `+<toolchain>`
   no longer read; a path no longer reduced to its base name. Say which test caught each.

## Writable paths

- `tools/guard/guard.py`
- `tools/guard/tests/` (the new test file, `make_fixtures.py`, `fixtures/`, existing rows that flip, and under
  `conformance/` only `conformance_runner.py` for the one constant, `test_conformance.py` for floors and comments,
  and `golden/`)
- the one line of the constant `VERSION` in `tools/rs/guard/src/main.rs`
- `W/result.json` (never committed) and anything under `<scratch>/b2/`

## Forbidden paths

- everything else under `tools/rs/` (`build.sh`, `vendor.sh`, `vendor/`, the manifests, the lock, its tests)
- `tools/box/`, `tools/tests/`, every other folder under `tools/`
- `.github/`, `.claude/`, `agents/`, `kit.manifest`, `install.sh`, `pyproject.toml`
- `DECISIONS.md`, `README.md`, `AGENTS.md`, `docs/`, `evidence/`
- everything outside `W` and `<scratch>`

## Forbidden actions

- No install and no download: no `rustup`, no `cargo` or `rustc` call of your own, no `pip`, `npm`, `uv add`,
  `brew`, `curl` or `wget`. The Rust program is built only with `sh W/tools/rs/build.sh build` and `test`.
- No push, no pull request, no merge, no comment on an issue, no tracker call.
- No `rm`, no `git restore`, `git reset --hard`, `git checkout --`, `git clean`, `git stash`. No `git add .` and
  no `git add -A`: stage by path.
- No change that makes the guard answer weaker for any input than 0.12.2 does (`test_never_weaker.py` holds).
- A call that asks for permission or is denied: stop and report it, do not look for another way.

## What to ignore

- `ruff check W/evidence` reports old files of another item; the gate is `ruff check W/tools`.
- The conformance tests take five to ten minutes; that is known.
- The session that runs you is judged by the guard of the main checkout (0.12.2), not by the one you change.
- Whether a repository that builds its own Rust code wants these asks: the knob `host_install` exists, and the
  orchestrator records the question.

## Done evidence

Run each and give its exit code in the result; all must be 0. `PY` is `uv run --offline --no-project --with pytest
--python`, and `-o addopts= --rootdir W` goes on every pytest line.

1. `ruff check W/tools`
2. `PY 3.13 python -m pytest W/tools` (the whole suite; it grows by your tests and loses none)
3. `PY 3.9 python -m pytest W/tools/guard/tests`
4. `python3 W/tools/guard/guard.py version` prints `0.12.3`
5. `python3 W/tools/guard/tests/conformance/conformance_runner.py run --guard "python3 W/tools/guard/guard.py"`:
   every case matches (give the count)
6. `sh W/tools/rs/build.sh build`, then `sh W/tools/rs/build.sh test`, then the runner with
   `--guard "W/tools/rs/bin/guard" --only cli:version`: no case differs
7. `git -C W status --porcelain` shows only `?? result.json` and the orchestrator's untracked
   `evidence/2026-11-28-rust-toolchain/`, and `git -C W diff --name-only c877a38..HEAD` names only
   writable paths

## Output format

One JSON object of the shape `worker-result/1` in `W/result.json` (it replaces part 1's file):
`{"schema": "worker-result/1", "branch": "feat/rust-toolchain", "head": "<40-hex commit>", "checks": [{"command":
"<command>", "exit_code": 0}], "not_verified": ["<what was not checked>"]}`. The orchestrator checks it with
`python3 tools/orchestration/assert_run.py worker` and runs the done evidence again.

## Report fields

A report of at most 30 lines beside the result: the commits; the counts of new rows and fixtures; the cases of
the conformance run before and after; every existing row or fixture that flipped, with its file; the reason text
of a new ask in full; the planted breaks with the test that caught each; every departure from this brief with its
reason; open risks.

## Size limit

At most 3 commits (the rule with its rows, the recorded answers, and one more only if needed); at most 60 changed
lines in `guard.py` and 400 new lines of tests outside fixtures; stop and report at 150 tool calls. Commits:
subject in the imperative with a scope, at most 72 characters, the body says why, `Refs #119`, checked with
`python3 W/tools/commit_msg.py <message file>`.
