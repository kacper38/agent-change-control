"""guard 0.12.3 (tracker item #119): on the host a shell call of `cargo`, `rustup`, `rustc` or a `cargo-<tool>` asks,
whatever its verb, a version or help probe too: the rustup proxy may download a toolchain on any call, cargo without
--offline crates. This repository's Rust code builds with `tools/rs/build.sh build|test|clippy|fmt`, which needs no
answer (the rule reads the command, not the script). The rows join host-install as the rule reads a head today; its
modes and a disposable environment hold for them as for its other rows; the asks of 0.12.2 keep their reason. Round 2:
the other rustup proxies and rustup-init ask too; the reason names the head and a `+<toolchain>`, no verb; an install
anywhere in the line wins over a Rust call; in a box a Rust call is logged, an install stays denied. Round 3:
rustup-init and cargo-install, cargo-binstall, cargo-add are installs; the reason names build.sh where a repository
has it.

The rows were written before the code; the commands are data, nothing runs. Row ids: N a head alone, with a verb or a
probe; P a `+<toolchain>`, a path; W a wrapper or a runner, nesting, a list; C capitals; O the asks of 0.12.2; S the
neighbours that stay silent (S3: behind a wrapper, where the guard's command-word reader names no command word); B
tools/rs/build.sh and vendor.sh; N4 the heads of round 2; I a Rust call and an install in one line; R the installers.
"""
import importlib.util
import json
import pathlib

import pytest

HERE = pathlib.Path(__file__).resolve().parent
WHAT = ("`{}` may download a toolchain or crates; where the repository has tools/rs/build.sh, its "
        "build|test|clippy|fmt needs no answer; everything else belongs in a container")
SHAPES = {"claude": "claude/PreToolUse-Bash.json", "copilot": "copilot/PreToolUse-bash.json"}


def _load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G = _load("_g0123_guard_0120", HERE / "test_guard_0120.py")
BP = G.BP
judge = G.judge  # the fixtures of 0.12.0: a judge folder and a work clone on feat/x
work = G.work

# id | expected (ask: the new ask, old: the ask of 0.12.2, install: an install ask of round 3, silent) | the command
# as round 1 named it, of which the reason names the head and a `+<toolchain>` right behind it (_shown), or the old
# reason in full | command (one that starts with `"` is a JSON string)
ROWS = r"""
N1 | ask | cargo | cargo
N1 | ask | rustup | rustup
N1 | ask | rustc | rustc
N1 | ask | cargo-clippy | cargo-clippy
N2 | ask | cargo build | cargo build
N2 | ask | cargo build | cargo build --release --offline --locked
N2 | ask | cargo test | cargo test --offline
N2 | ask | cargo check | cargo -q check
N2 | ask | cargo run | cargo run --bin guard -- version
N2 | ask | cargo clippy | cargo clippy --all-targets -- -D warnings
N2 | ask | cargo fmt | cargo fmt --check
N2 | ask | cargo vendor | cargo vendor tools/rs/vendor
N2 | ask | cargo clean | cargo clean
N2 | ask | rustc main.rs | rustc main.rs
N2 | ask | rustc main.rs | rustc -O main.rs
N2 | ask | rustup show | rustup show
N2 | ask | rustup which | rustup which cargo
N2 | ask | cargo-fmt --check | cargo-fmt --check
N2 | ask | cargo-clippy | cargo-clippy -- -D warnings
N3 | ask | cargo --version | cargo --version
N3 | ask | cargo -V | cargo -V
N3 | ask | cargo --help | cargo --help
N3 | ask | cargo help | cargo help build
N3 | ask | cargo build | cargo build --help
N3 | ask | cargo install | cargo install --help
N3 | ask | rustc --version | rustc --version
N3 | ask | rustc -V | rustc -V
N3 | ask | rustc -vV | rustc -vV
N3 | ask | rustup --version | rustup --version
N3 | ask | rustup --help | rustup --help
N3 | ask | cargo-clippy --version | cargo-clippy --version
P1 | ask | cargo +1.100.0 build | cargo +1.100.0 build
P1 | ask | cargo +1.100.0 | cargo +1.100.0
P1 | ask | cargo +nightly --version | cargo +nightly --version
P1 | ask | rustc +stable --version | rustc +stable --version
P1 | ask | rustup +nightly show | rustup +nightly show
P2 | ask | cargo build | ./cargo build
P2 | ask | cargo build | ~/.cargo/bin/cargo build
P2 | ask | cargo build | ~/.rustup/toolchains/1.100.0-aarch64-apple-darwin/bin/cargo build
P2 | ask | rustc --version | /usr/local/bin/rustc --version
P2 | ask | rustup show | /opt/homebrew/bin/rustup show
P2 | ask | cargo-clippy | ~/.cargo/bin/cargo-clippy
P2 | ask | cargo +nightly build | /usr/local/bin/cargo +nightly build
P3 | ask | cargo | cargo --config x.toml build
W1 | ask | cargo build | sudo cargo build
W1 | ask | cargo build | sudo -u builder cargo build
W1 | ask | cargo build | env RUSTFLAGS=-Dwarnings cargo build
W1 | ask | cargo build | command cargo build
W1 | ask | cargo build | exec cargo build
W1 | ask | cargo build | nohup cargo build
W1 | ask | rustc --version | doas rustc --version
W1 | ask | cargo test | timeout 600 cargo test
W1 | ask | cargo build | nice -n 10 cargo build
W1 | ask | cargo build | ionice -c 3 cargo build
W1 | ask | cargo build | caffeinate -i cargo build
W1 | ask | cargo build | arch -arm64 cargo build
W1 | ask | cargo build | stdbuf -oL cargo build
W1 | ask | cargo build | xargs -n1 cargo build
W1 | ask | cargo build | find . -name Cargo.toml -execdir cargo build \;
W1 | ask | cargo check | watch cargo check
W1 | ask | cargo-clippy | sudo cargo-clippy
W1 | ask | cargo build | CARGO_TARGET_DIR=/tmp/t cargo build
W1 | ask | cargo build | time cargo build
W1 | ask | cargo build | ! cargo build
W1 | ask | cargo build | uv run --offline cargo build
W1 | ask | cargo build | rustup run stable cargo build
W1 | ask | cargo build | mise exec rust@1.100.0 -- cargo build
W1 | ask | cargo build | direnv exec . cargo build
W2 | ask | cargo build | sh -c 'cargo build'
W2 | ask | cargo build | bash -lc "cd tools/rs && cargo build"
W2 | ask | rustc --version | zsh -c 'rustc --version'
W2 | ask | cargo-clippy | dash -c cargo-clippy
W2 | ask | cargo build | eval cargo build
W2 | ask | cargo build | eval "cargo build"
W2 | ask | rustc --version | echo "$(rustc --version)"
W2 | ask | rustc -V | v=$(rustc -V)
W2 | ask | cargo --version | echo `cargo --version`
W2 | ask | rustc -V | docker run --rm rust:1.100.0 sh -c "echo $(rustc -V)"
W2 | ask | cargo build | "bash <<'EOF'\ncargo build\nEOF"
W3 | ask | cargo build | cd tools/rs && cargo build
W3 | ask | cargo build | cargo build | tee build.log
W3 | ask | cargo test | make lint; cargo test
W3 | ask | cargo build | (cd tools/rs && cargo build)
W3 | ask | cargo build | test -d target || cargo build
W3 | ask | cargo build | if true; then cargo build; fi
W3 | ask | cargo build | for d in a b; do cargo build; done
W3 | ask | cargo build | cargo build &
C1 | ask | cargo build | CARGO build
C1 | ask | rustc --version | RUSTC --version
C1 | ask | rustup show | Rustup show
C1 | ask | cargo-clippy | CARGO-CLIPPY
C1 | ask | cargo build | /USR/LOCAL/BIN/CARGO build
N4 | ask | rustdoc | rustdoc src/lib.rs
N4 | ask | rustfmt | rustfmt --check src/main.rs
N4 | ask | clippy-driver | clippy-driver --version
N4 | ask | rust-analyzer | rust-analyzer --version
N4 | ask | rust-gdb | rust-gdb target/debug/guard
N4 | ask | rust-gdbgui | rust-gdbgui target/debug/guard
N4 | ask | rust-lldb | rust-lldb target/debug/guard
N4 | ask | rls | rls --version
N4 | ask | rustfmt +nightly | rustfmt +nightly src/main.rs
N4 | ask | rustfmt | sudo rustfmt src/main.rs
N4 | ask | rust-analyzer | ~/.cargo/bin/rust-analyzer --version
N4 | ask | rustfmt | sh -c 'rustfmt src/main.rs'
N4 | ask | rustfmt | RUSTFMT --check src/main.rs
N4 | ask | rust-analyzer | RUST-ANALYZER --version
# an install anywhere in the line wins over a Rust call, with the reason of 0.12.2; so does a nest not read
I1 | old | `cargo install` installs packages | cargo build && cargo install ripgrep
I1 | old | `npm ci` installs packages | cargo test; npm ci
I1 | old | `pip install` installs packages | cargo build && sh -c 'pip install x'
I1 | old | `npm ci` installs packages | npm ci && cargo build
I1 | old | `npm ci` installs packages | rustfmt src/main.rs; bash -c 'cargo build && npm ci'
I1 | old | `pip install` installs packages | echo "$(cargo -V)" && pip install x
I1 | old | `pip install` installs packages | cargo build && PIP install x
I1 | old | `cargo install` installs packages | rustc -V | cargo install ripgrep
I1 | old | `npm ci` installs packages | "cargo build && bash <<'EOF'\nnpm ci\nEOF"
R1 | install | `rustup-init` installs packages | rustup-init -y --default-toolchain none
R1 | install | `rustup-init` installs packages | ./rustup-init -y
R1 | install | `rustup-init` installs packages | Rustup-Init -y
R1 | install | `rustup-init` installs packages | rustup-init
R1 | install | `rustup-init` installs packages | sudo rustup-init -y --default-toolchain stable
R1 | install | `rustup-init` installs packages | rustup-init -v -y
R1 | install | `cargo install` installs packages | cargo-install ripgrep
R1 | install | `cargo binstall` installs packages | cargo-binstall ripgrep
R1 | install | `cargo add` installs packages | cargo-add serde
R1 | install | `cargo binstall` installs packages | ~/.cargo/bin/cargo-binstall -y ripgrep
R1 | install | `cargo binstall` installs packages | CARGO-BINSTALL ripgrep
R1 | install | `cargo install` installs packages | cargo-install --version 14.1.1 ripgrep
R1 | install | `cargo binstall` installs packages | cargo build && cargo-binstall ripgrep
R1 | install | `rustup-init` installs packages | rustfmt src/main.rs; sh -c 'rustup-init -y'
# a help or version probe of an installer is what `cargo install --help` is: no install, a Rust call
R1 | ask | rustup-init | rustup-init --help
R1 | ask | rustup-init | rustup-init -V
R1 | ask | cargo-binstall | cargo-binstall --help
R1 | ask | cargo-install | cargo-install --version
R1 | ask | cargo-add | cargo-add -h
R1 | ask | cargo-deny | cargo-deny check
R1 | silent | - | grep -rn cargo-binstall docs/
I1 | old | the command nests deeper than 5 levels and was not read | eval eval eval eval eval eval eval cargo build
O1 | old | `cargo install` installs packages | cargo install ripgrep
O1 | old | `cargo binstall` installs packages | cargo binstall ripgrep
O1 | old | `cargo add` installs packages | cargo add serde
O1 | old | `rustup install` installs packages | rustup install stable
O1 | old | `rustup update` installs packages | rustup update
O1 | old | `rustup install` installs packages | rustup toolchain install 1.100.0
O1 | old | `rustup component add` installs packages | rustup component add clippy
O1 | old | `rustup component add` installs packages | rustup component add --help
O1 | old | `rustup target add` installs packages | rustup target add wasm32-unknown-unknown
O1 | old | `cargo install` installs packages | cargo +nightly install ripgrep
O1 | old | `rustup component add` installs packages | rustup +nightly component add rustfmt
O1 | old | `cargo install` installs packages | ~/.cargo/bin/cargo install ripgrep
O1 | old | `cargo install` installs packages | ~/.cargo/bin/cargo +nightly install ripgrep
O1 | old | `cargo add` installs packages | /usr/local/bin/cargo add serde
O1 | old | `rustup update` installs packages | sudo rustup update
O1 | old | `cargo install` installs packages | CARGO install ripgrep
O1 | old | `npm install` installs packages | cargo run -- npm install
S1 | silent | - | echo cargo build
S1 | silent | - | grep rustc file
S1 | silent | - | grep -rn "cargo build" docs/
S1 | silent | - | git commit -m "cargo build"
S1 | silent | - | git log --grep rustup
S1 | silent | - | ls ~/.cargo
S1 | silent | - | cat Cargo.toml Cargo.lock tools/rs/toolchain
S1 | silent | - | which cargo rustc rustup
S1 | silent | - | command -v cargo
S1 | silent | - | type rustc
S1 | silent | - | # cargo build
S1 | silent | - | echo "run cargo build first"
S1 | silent | - | ./cargo.sh build
S1 | silent | - | ./cargo-build.sh
S1 | silent | - | "cat > notes.md <<'EOF'\ncargo build\nEOF"
S1 | silent | - | cat rustfmt.toml
S1 | silent | - | echo rustup-init
S1 | silent | - | grep -rn rls docs/
# the word as an argument behind a wrapper: the guard's reader names no command word there
S3 | silent | - | xargs grep -l cargo
S3 | silent | - | find . -name '*.rs' | xargs grep -l rustc
S3 | silent | - | sudo grep -rn rustc .
S3 | silent | - | nice grep cargo-deny docs/
S3 | silent | - | timeout 5 ls cargo-target
S2 | silent | - | docker run --rm -v "$PWD":/w -w /w rust:1.100.0 cargo vendor
S2 | silent | - | docker exec dev cargo add serde
S2 | silent | - | docker run --rm rust:1.100.0 sh -c 'cargo build && cargo test'
S2 | silent | - | podman run --rm rust:1.100.0 rustc --version
S2 | silent | - | sudo docker run --rm rust:1.100.0 cargo build
S2 | silent | - | timeout 900 docker run --rm rust:1.100.0 cargo build
S2 | silent | - | ssh build-host cargo build
S2 | silent | - | kubectl exec deploy/x -- cargo build
S2 | silent | - | devcontainer exec cargo build
B1 | silent | - | tools/rs/build.sh build
B1 | silent | - | tools/rs/build.sh test
B1 | silent | - | tools/rs/build.sh clippy
B1 | silent | - | tools/rs/build.sh fmt
B1 | silent | - | sh tools/rs/build.sh build
B1 | silent | - | sh tools/rs/build.sh test
B1 | silent | - | /work/repo/tools/rs/build.sh build
B1 | silent | - | sh /work/repo/tools/rs/build.sh clippy
B1 | silent | - | timeout 900 sh tools/rs/build.sh test
B1 | silent | - | tools/rs/vendor.sh
B1 | silent | - | sh tools/rs/vendor.sh check
"""  # noqa: E501


def _shown(named: str) -> str:
    """What a Rust ask names (round 2): the head and a `+<toolchain>` directly behind it, no verb."""
    head, *rest = named.split()
    return " ".join([head, rest[0]] if rest[:1] and rest[0].startswith("+") else [head])


def _rows(text: str) -> list:
    out = []
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            rid, expected, named, command = (p.strip() for p in line.split(" | ", 3))
            out.append((rid, expected, named, json.loads(command) if command.startswith('"') else command))
    return out


TABLE = _rows(ROWS)


@pytest.mark.parametrize("rid, expected, named, command", TABLE, ids=[f"{r[0]}-{n}" for n, r in enumerate(TABLE)])
def test_the_row(guard, rid, expected, named, command):
    ev = guard.Event({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": "/nonexistent-scratch",
                      "tool_input": {"command": command}})
    what = {"ask": WHAT.format(_shown(named)), "old": named, "install": named, "silent": None}[expected]
    want = None if what is None else ("ask", guard.HOST_INSTALL_MSG.format(what=what))
    assert guard.RULES["host-install"](ev, {"host_install": "ask"}) == want, command


@pytest.mark.parametrize("harness", sorted(SHAPES))
def test_every_row_through_the_hook_in_both_harness_shapes(guard, monkeypatch, judge, tmp_path, harness):
    G._profile(guard, monkeypatch, judge, "host")
    monkeypatch.setenv("KZ_HOST_INSTALL", "ask")
    shape = json.loads((HERE / "fixtures" / "_shapes" / SHAPES[harness]).read_text(encoding="utf-8"))
    shape.pop("_fixture")
    bad = []
    for rid, expected, _named, command in TABLE:
        raw = dict(shape, cwd=str(tmp_path), tool_input={"command": command})
        assert guard.Event(raw).harness == harness
        final, rows = BP._hook(guard, monkeypatch, raw)
        fired = rows[-1]["rules"].get("host-install") if rows else None
        want = None if expected == "silent" else "ask"
        if fired != want or (want and final[0] != "ask"):
            bad.append(f"{rid} {command!r}: {final} {rows}")
    assert bad == [], "\n".join(bad)


def test_the_reason_of_a_new_ask_in_full(guard):
    ev = guard.Event({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": "/w",
                      "tool_input": {"command": "cargo build"}})
    assert guard.RULES["host-install"](ev, {}) == ("ask", (
        "Host install: `cargo` may download a toolchain or crates; where the repository has tools/rs/build.sh, its "
        "build|test|clippy|fmt needs no answer; everything else belongs in a container. AGENTS.md: an agent installs "
        "nothing on the developer machine; run checks offline from the cache (uv run --offline, npx --no-install) "
        "and anything that needs a download in a container. Needs the owner's explicit yes."))


# --- the modes, a disposable environment and the box hold as for the rule's other rows (npm ci is the control)

SIGNALS = ("GITHUB_ACTIONS", "TF_BUILD", "CODESPACES", "REMOTE_CONTAINERS", "CLAUDE_CODE_REMOTE", "KZ_HOST_INSTALL")
# host_install | a disposable environment (TF_BUILD) | the answer of `hook pre`
MODES = [("ask", False, "ask"), ("auto", False, "ask"), ("off", False, "skipped"),
         ("ask", True, "ask"), ("auto", True, "skipped"), ("off", True, "skipped")]


@pytest.mark.parametrize("command", ["cargo build", "rustc --version", "cargo-clippy", "npm ci"])
@pytest.mark.parametrize("mode, disposable, expected", MODES)
def test_the_modes_hold_as_for_the_rules_other_rows(guard, monkeypatch, judge, tmp_path, mode, disposable, expected,
                                                    command):
    G._profile(guard, monkeypatch, judge, "host")
    for name in SIGNALS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(guard, "_DISPOSABLE_FILES", ("/nonexistent/.dockerenv", "/nonexistent/.containerenv"))
    if disposable:
        monkeypatch.setenv("TF_BUILD", "True")
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    BP._write_json(root / ".claude" / "guard.json", {"boundary": "own", "host_install": mode})
    final, rows = BP._hook(guard, monkeypatch, BP._bash(root, command))
    assert G._word(final, rows) == expected, (final, rows)
    assert rows[-1]["rules"] == {"host-install": "ask" if expected == "ask" else "skipped"}, rows


@pytest.mark.parametrize("command, expected", [
    ("cargo build", "logged"), ("rustc --version", "logged"), ("cargo-clippy", "logged"), ("rustfmt x.rs", "logged"),
    ("RUSTC -V && cargo build", "logged"), ("npm ci", "deny"), ("cargo build && cargo install ripgrep", "deny"),
    ("rustup-init -y", "deny"), ("cargo-binstall ripgrep", "deny"), ("rustup-init --help", "logged"),
    ("sh tools/rs/build.sh build", "silent"), ("tools/rs/vendor.sh", "silent")])
def test_in_a_box_a_rust_call_is_logged_and_an_install_denied(guard, monkeypatch, judge, work, command, expected):
    G._profile(guard, monkeypatch, judge, "box")
    final, rows = BP._hook(guard, monkeypatch, BP._bash(work, command))
    assert BP._answer(final, rows) == expected, (final, rows)
    if expected != "silent":
        assert rows[-1]["rules"] == {"host-install": expected}, rows


def test_every_row_in_a_box(guard, monkeypatch, judge, work):
    """A new ask is logged; an old ask (an install in the line, a nest not read included) is denied."""
    G._profile(guard, monkeypatch, judge, "box")
    bad = []
    for rid, expected, _named, command in TABLE:
        final, rows = BP._hook(guard, monkeypatch, BP._bash(work, command))
        fired = rows[-1]["rules"].get("host-install") if rows else None
        if fired != {"ask": "logged", "old": "deny", "install": "deny", "silent": None}[expected]:
            bad.append(f"{rid} {command!r}: {final} {rows}")
    assert bad == [], "\n".join(bad)


@pytest.mark.parametrize("command", ["cargo build", "npm ci"])
@pytest.mark.parametrize("mode, expected", [("auto", "skipped"), ("ask", "deny"), ("off", "skipped")])
def test_a_cloud_session_answers_a_rust_call_as_an_install(guard, monkeypatch, judge, work, mode, expected, command):
    G._profile(guard, monkeypatch, judge, "cloud")
    monkeypatch.setenv("KZ_HOST_INSTALL", mode)
    final, rows = BP._hook(guard, monkeypatch, BP._bash(work, command))
    assert G._word(final, rows) == expected, (final, rows)


# --- never weaker: the corpus answers as before but for the Rust calls it had silent

def _listed(changes: dict) -> set:
    return {rid for (rid, _which), (_old, _new, why) in changes.items() if why.startswith("#119")}


def _rust(baseline: list) -> set:
    return {row["id"] for row in baseline if BP._rust_call(row)}


def test_every_change_of_0123_is_a_rust_call_and_none_is_left_out():
    """The changes are listed in test_never_weaker.py (0.9.0) and test_guard_0120.py (0.11.0), stricter only, or left
    out of test_box_profile.py's equality (0.10.0) by the same plain reading of the command's first word."""
    nw = BP.NW
    assert _listed(nw._changes()) == _rust(nw._baseline()) and len(_rust(nw._baseline())) == 6
    assert _listed(G._changed()) == _rust(G._baseline()) == _rust(BP._baseline())
    assert len(_rust(G._baseline())) == 24  # ROWS_B:99 and :210, the eleven Rust asks of each harness' corpus


def test_the_version_is_0_12_3(guard):
    """The rows of this module hold from 0.12.3 on; test_guard_0130.py pins the version of today."""
    assert tuple(int(p) for p in guard.VERSION.split(".")) >= (0, 12, 3)
