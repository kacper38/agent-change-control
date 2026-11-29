# Round 3 for part 2 of item #119: two findings of the first review

Asked of the guard's worker after the first `fresh-review` round of pull request #120 (1 MAJOR and 5 MINOR; two of
the MINOR ones are in `guard.py`). You start from the branch tip the spawn message names: the other worker's
round 5 (files under `tools/rs/` only) is on it. Paths and rules are those of `brief-2-guard-rows.md`; what is not
named here does not change. The version stays 0.12.3.

## 1. An installer is an install: `rustup-init`, and a cargo install program called by its own name

Today `rustup-init -y` and `cargo-binstall ripgrep` get the Rust reason, so in a box they are logged and run,
while `cargo binstall` and `rustup toolchain install` are denied there. The record says an install stays a deny
in a box.

- `rustup-init` joins the rule's installs: on the host it asks with an install reason in the form of the rule's
  others (it installs `rustup` and a toolchain), in a box it is denied, and in a line with Rust calls it wins as
  every install does.
- A head `cargo-install`, `cargo-binstall` or `cargo-add` is judged as `cargo install`, `cargo binstall` and
  `cargo add` are: the same answer in every profile and the reason of that form. Every other `cargo-<tool>` head
  stays a Rust call.
- A help or version probe of these heads is treated as the table treats `cargo install --help` today; say in the
  report what that is.
- Rows for each in `test_guard_0123.py`, host and box; the two fixtures of `rustup-init` follow through
  `make_fixtures.py`.

## 2. The reason must not send a task repository to a path it does not have

The kit ships this guard to task repositories, where `tools/rs/build.sh` does not exist (and, once the kit ships
it, builds the guard and not the repository's own code). The text of a Rust ask becomes:

    `{}` may download a toolchain or crates; where the repository has tools/rs/build.sh, its
    build|test|clippy|fmt needs no answer; everything else belongs in a container

as one line, with the rule's prefix and closing sentence as now. Whatever matches the reason's text (the box
exception does) follows; the comment above the rows follows.

## The recorded answers

Recorded again with the guard in place, in a commit of its own that holds only `golden/guard-0.12.3.jsonl`; its
message names the command and the counts, and how many lines of the file changed. The floors rise with the rule's
commit where they must. The baselines of 0.10.0 and 0.11.0 are written again only if a fixture file moved.

## Planted breaks

Each in a copy in your scratch folder, each failing a test of the suite: `rustup-init` given back to the Rust
calls (its box row fails); `cargo-binstall` given back to the Rust calls; the old reason text.

## Done evidence

The whole suite is the orchestrator's to run this time. Yours, all with exit code 0: `ruff check W/tools`;
`PY 3.13` and `PY 3.9` on `W/tools/guard/tests` (the conformance tests are among them); `python3
W/tools/guard/guard.py version` prints `0.12.3`; the runner's `run --guard "python3 W/tools/guard/guard.py"`:
every case matches (give the count); `git -C W status --porcelain` shows only `?? result.json` and the untracked
evidence folder; `git -C W diff --name-only <the tip you started from>..HEAD` names only `tools/guard/guard.py` and
files under `tools/guard/tests/`. `result.json` for the new head.

## Report

At most 15 lines: the commits; the counts of rows, fixtures and conformance cases; the two reason texts in full;
what a probe of the new install heads gets; how many lines of the recorded answers changed; the planted breaks
with the test that caught each; anything done otherwise and why.

## Size limit

At most 2 commits (the rule with its rows; the recorded answers); at most 25 changed lines in `guard.py` and 80
new or changed lines of tests outside fixtures; nothing rewritten, nothing pushed. Stop and report at 90 tool
calls.
