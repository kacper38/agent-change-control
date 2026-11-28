# Brief: the Rust workspace, the vendored crates and the build wrapper (tracker item #119, part 1 of 2)

Worktree (all paths below are relative to it): `<worktree>`, called `W` here. Branch `feat/rust-toolchain`, cut from
`main` `5a20e6d`. Scratch folder for everything that is not committed: `<scratch>`. Your shell starts in another
checkout: never `cd`; use absolute paths, `git -C W`, and `sh <scratch>/in-worktree.sh <folder> <command...>` when a
command needs a working directory. The spawn message says what `<worktree>` and `<scratch>` stand for.

## Goal

The first Rust in this repository: a Cargo workspace under `tools/rs/` whose crates come only from a committed
`vendor/` folder, a pinned compiler, and `tools/rs/build.sh` as the one way to build. The program it builds answers
`version` and `build` and judges nothing. It is the base every later step of the guard's port builds on, so it must
be proven that the build needs no network, that a changed vendored file or another compiler is refused, and that
the vendored folder can be made again byte for byte.

## Decisions not to reopen

- All Rust lives in one workspace under `tools/rs/`; nothing at the repository's root. One member crate, `guard`,
  at `tools/rs/guard/`.
- Exactly three direct dependencies: `regex`, `serde_json`, `sha2`, each pinned to one exact version (`=x.y.z`),
  default features, the newest versions the pinned compiler builds. No other crate, no dev-dependency, no
  build-dependency, no build script, no macro crate of ours. What the three pull in is recorded, not chosen.
- The compiler pin is a plain file `tools/rs/toolchain` holding `1.100.0` and a newline. No `rust-toolchain` or
  `rust-toolchain.toml` anywhere.
- `tools/rs/.cargo/config.toml`: crates.io is replaced by the directory source `vendor/`, and `[net] offline = true`.
- `tools/rs/build.sh` is the only way to build. POSIX `sh` (it must run under `dash` and under macOS `/bin/sh`),
  verbs `build`, `test`, `clippy` (warnings are errors) and `fmt` (check only, it changes no file). What it does:
  - finds a `cargo` and a `rustc` that lie in one toolchain folder and whose `rustc --version` names exactly the
    pin, and calls them by their full paths. It never starts a `rustup` proxy and never uses `+<toolchain>`: a proxy
    may download. With no such compiler it refuses, names the pin and says what it found;
  - before `build`, `test` and `clippy` it compares every file under `vendor/` with `vendor.sha256` (one line per
    vendored file) and refuses on a changed, a missing or an extra file, naming the first ones;
  - calls cargo with `--offline --locked` in an environment built from nothing (a short list of variables, no
    `RUSTFLAGS`, `RUSTUP_TOOLCHAIN`, `CARGO_*` or proxy variable inherited), with `CARGO_HOME` and the target folder
    inside `tools/rs/`, so it reads only the repository and writes only inside the clone;
  - holds a lock while it works: a second call waits and then finds the work done;
  - `build` makes the release program and puts it at `tools/rs/bin/guard` with one rename in that folder, so a
    reader never sees a half-written file;
  - downloads nothing and installs nothing.
- The source digest: the SHA-256 of the lines `<sha256 of the file>  <path relative to tools/rs>`, sorted by path in
  byte order, over every file the build reads under `tools/rs/` outside `vendor/` (both manifests, the crate's
  sources, `Cargo.lock`, `toolchain`, `.cargo/config.toml`, `build.sh`) and `vendor.sha256`, which stands for the
  vendored crates. `build.sh` computes it and hands it to the compiler; the program holds it. A later step makes the
  program compute it again on each call; that is not this packet.
- The program: `guard version` prints byte for byte what `python3 tools/guard/guard.py version` prints (the Python
  guard's version, a constant in the Rust source). `guard build` prints one line of JSON with the keys `lock` (the
  SHA-256 of `Cargo.lock`), `rustc` (the line `rustc --version` gave at build time), `source` (the digest above)
  and `target` (the target triple), written with `serde_json`. Every other call, also one with no argument, prints
  nothing on standard output, one line on standard error that says this program judges nothing yet, and exits 2,
  which both harnesses read as a deny.
- `vendor/` is made only by `tools/rs/vendor.sh`, which starts a container of
  `rust:1.100.0-slim-bookworm@sha256:bb875b0f8ce726053e259034848c471840e96bfe591fd52556178ae9a05e6126` (the image
  index, read on 2026-11-28) with the network on: it resolves `Cargo.lock` only when none exists, runs
  `cargo vendor --locked`, and writes `vendor.sha256`. `vendor.sh check` vendors into a temporary folder and compares
  it byte for byte with the committed one (and the lock with the committed lock). Files it writes belong to the user
  who called it. It is the one place where a download happens, and it happens in the container.
- `vendor/` goes into git exactly as cargo wrote it: `.gitattributes` gets `tools/rs/vendor/** -text`, and a
  vendored crate's own `.gitignore` must not hide a vendored file (`git add -f` where one does; say which).
- Python tests may not need the pinned compiler: CI has none until a later step. They use a fake toolchain (small
  `sh` scripts named `cargo` and `rustc` in a temporary toolchain folder that record their arguments and
  environment) and copies of `build.sh` in temporary trees. No skip marker of any kind. What needs the real compiler
  is shown by the done evidence, on the host and in a container.
- `tools/rs/` does not become a `guard-config` path, nothing joins `kit.manifest`, no workflow and no box file
  changes. Those are later steps.
- Prose is not yours: no edit of `DECISIONS.md`, `README.md`, `docs/` or `agents/`. Return the facts; the
  orchestrator writes them up. The guard is not yours either: a second worker changes `tools/guard/` after you.

## Scope

1. `tools/rs/Cargo.toml` (the workspace), `tools/rs/guard/Cargo.toml`, the crate's sources, `tools/rs/toolchain`,
   `tools/rs/.cargo/config.toml`. Rust tests (run by `build.sh test`): each of the three crates is used at least
   once, so linking each is proven (a match, a JSON line with its keys in order, the digest of a known input), and
   the three answers of the program are tested.
2. `tools/rs/vendor.sh`, then the generated files it makes: `tools/rs/Cargo.lock`, `tools/rs/vendor/`,
   `tools/rs/vendor.sha256`.
3. `tools/rs/build.sh`.
4. `.gitignore` (the target folder, `tools/rs/bin/`, the cargo home), `.gitattributes`, and `pyproject.toml`:
   `tools/rs/vendor` and the target folder are left out of `ruff` and out of pytest's collection, whether or not a
   vendored crate ships Python today.
5. `tools/rs/tests/test_build_sh.py` and `tools/rs/tests/test_vendor.py` (pytest, Python 3.9 and later, standard
   library only), with at least these cases:
   - another compiler version in the toolchain folder and on the `PATH`: `build.sh` refuses and names the pin;
   - one changed byte in a vendored file: refused; also when the crate's `.cargo-checksum.json` is changed with it;
     a missing file and an extra file: refused;
   - with the fake toolchain: cargo gets `--offline --locked`, a `CARGO_HOME` inside the tree and none of the
     variables planted in the caller's environment (`RUSTFLAGS`, `RUSTUP_TOOLCHAIN`, `CARGO_BUILD_TARGET`,
     `HTTPS_PROXY`); the program appears by a rename; two calls at once do not run cargo at the same time;
     a failing cargo leaves the old program in place and exits non-zero;
   - the digest `build.sh` hands over equals one computed in Python from the definition above;
   - the committed `vendor.sha256` names exactly the files of the committed `vendor/`, each with its digest;
   - `Cargo.lock` names exactly one package per folder of `vendor/` and the crate itself, and the crate's direct
     dependencies are exactly the three;
   - the version constant in the Rust source equals `VERSION` in `tools/guard/guard.py` (read as text);
   - no file named `rust-toolchain` or `rust-toolchain.toml` exists in the tracked tree.
6. The probes of the plan, each with its output in a file under `<scratch>/b1/`:
   (a) from a checkout that holds only committed files (`git archive` of your head, unpacked in the scratch
   folder), in a container of the pinned image with `--network none`: `build.sh build` and `build.sh test` succeed;
   (b) the crate list: name, version and licence of every vendored crate (from its `Cargo.toml`), and the number of
   files and bytes of `vendor/`;
   (c) what the `rustup` proxy does with a toolchain that is not installed, tried only in a container: `cargo
   +1.99.0 --version` and a `rust-toolchain.toml` that names 1.99.0, each with and without network;
   (d) how long a cold build, a build with nothing changed and a build after one changed source line take, on the
   host and in the container;
   (h) whether two builds of one commit give the same bytes: twice in one place, in two places on the host, and
   twice in the container. Recorded, not required.
7. The conformance runner against the built program: `python3 tools/guard/tests/conformance/conformance_runner.py
   run --guard "W/tools/rs/bin/guard" --only cli:version` differs in no case; the whole run's count of matching and
   differing cases is recorded (it is expected to match in that one case).

## Writable paths

- `tools/rs/` (new), `.gitignore`, `.gitattributes`, `pyproject.toml`
- `W/result.json` (never committed) and anything under `<scratch>/b1/`

## Forbidden paths

- `tools/guard/`, `tools/box/`, `tools/tests/`, every other folder under `tools/`
- `.github/`, `.claude/`, `agents/`, `kit.manifest`, `install.sh`
- `DECISIONS.md`, `README.md`, `AGENTS.md`, `docs/`, `evidence/`
- everything outside `W` and `<scratch>`: the main checkout, the home folder (`~/.cargo`, `~/.rustup`), other
  worktrees

## Forbidden actions

- No install and no download on the host: no `rustup` call at all, no `cargo` or `rustc` through the `PATH` or a
  proxy, no `cargo install`, `cargo add`, `cargo vendor`, `cargo update` or `cargo generate-lockfile` on the host,
  no `brew`, `pip`, `npm`, `uv add`, no `curl` or `wget`. On the host the compiler is called only by its full path
  (`$HOME/.rustup/toolchains/stable-aarch64-apple-darwin/bin/`, version 1.100.0), always with `--offline` and with
  `CARGO_HOME` inside `W` or the scratch folder. Whatever downloads runs in a container of the pinned image.
- No image but the pinned one; no `docker` command that removes or changes an image, a container or a volume that
  is not your own `--rm` container. Other projects' images are on this machine.
- No push, no pull request, no merge, no comment on an issue, no tracker call.
- No `rm`, no `git restore`, `git reset --hard`, `git checkout --`, `git clean`, `git stash`. A fresh folder in the
  scratch folder replaces a clean-up; temporary folders of Python and pytest are fine.
- No `git add .` and no `git add -A`: stage by path (`git -C W add -f -- tools/rs/vendor` is a path).
- A call that asks for permission or is denied: stop and report it, do not look for another way.

## What to ignore

- `ruff check W/evidence` reports old files of another item; the gate is `ruff check W/tools`.
- The conformance tests under `tools/guard/tests/conformance/` take five to ten minutes; that is known.
- Other worktrees and branches, and the untracked folder `.claude/worktrees/` in the main checkout.
- Whether `tools/rs/` should be guarded, shipped in the kit or built in CI: later steps.

## Done evidence

Run each and give its exit code in the result; all must be 0. `PY` is `uv run --offline --no-project --with pytest
--python`, and `-o addopts= --rootdir W` goes on every pytest line.

1. `ruff check W/tools`
2. `PY 3.13 python -m pytest W/tools` (the whole suite; it grows by your tests and loses none)
3. `PY 3.9 python -m pytest W/tools/rs`
4. `sh W/tools/rs/build.sh build`, then `test`, `clippy` and `fmt`, on the host
5. probe (a): the two container calls on a checkout of committed files only, `--network none`
6. `sh W/tools/rs/vendor.sh check`
7. `python3 W/tools/guard/tests/conformance/conformance_runner.py run --guard "W/tools/rs/bin/guard" --only cli:version`
8. `python3 tools/scan/latest_tag.py scan`, run with `W` as its working directory
9. `git -C W status --porcelain` shows only `?? result.json` and the orchestrator's untracked
   `evidence/2026-11-28-rust-toolchain/`, and `git -C W diff --name-only 5a20e6d..HEAD` names only writable paths

## Output format

One JSON object of the shape `worker-result/1` in `W/result.json`:
`{"schema": "worker-result/1", "branch": "feat/rust-toolchain", "head": "<40-hex commit>", "checks": [{"command":
"<command>", "exit_code": 0}], "not_verified": ["<what was not checked>"]}`. The orchestrator checks it with
`python3 tools/orchestration/assert_run.py worker` and runs the done evidence again.

## Report fields

A report of at most 40 lines beside the result: the commits; the crate table of probe (b) as a file name; one line
per probe (a), (c), (d), (h) with its file; how the compiler is found; the names of the environment variables cargo
gets; whether a vendored `.gitignore` hid a file; whether a repository check tripped on a vendored file; every
departure from this brief with its reason; open risks.

## Size limit

At most 30 files outside `vendor/` and 1,200 hand-written lines; at most 6 commits; stop and report at 220 tool
calls. Commits: one topic each, subject in the imperative with a scope, at most 72 characters, the body says why,
`Refs #119`, checked with `python3 W/tools/commit_msg.py <message file>`. The generated files (`Cargo.lock`,
`vendor/`, `vendor.sha256`) go into ONE commit that holds nothing written by hand and whose message names the
script, the image digest and the date; every hand-written file goes into the other commits.

Stop and report, without working around it, when: the offline build needs the network (the plan gives that
question back to the owner); a second `cargo vendor` does not give the same bytes; a vendored crate carries a
licence other than MIT, Apache-2.0, BSD, ISC, Zlib, Unicode or Unlicense terms; `latest_tag.py` or another check of
the repository trips on a vendored file (do not change a scanner); the newest version of one of the three crates
does not build with 1.100.0 (take the newest that does and say so).
