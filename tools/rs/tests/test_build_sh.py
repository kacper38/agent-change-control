"""build.sh in copies of a small tree, with a fake toolchain: no Rust compiler is needed (tracker item #119).

The fake `cargo` and `rustc` are sh scripts in a temporary toolchain folder: cargo numbers its calls, records the
arguments and environment of each beside itself and acts on marker files there (`sleep`, `fail`); for `build` it
puts the file `program` where cargo puts the release program.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

BUILD_SH = Path(__file__).resolve().parents[1] / "build.sh"
REPO = BUILD_SH.parents[2]
PIN = "1.100.0"
FAKE_RUSTC = "#!/bin/sh\n" \
    'here=$(cd "$(dirname "$0")" && pwd)\n' \
    'echo ran >> "$here/rustc-ran"\n' \
    "case ${1:-} in\n" \
    '    --version) echo "rustc VERSION (fake 2026-11-09)" ;;\n' \
    "    -vV) printf 'rustc VERSION (fake 2026-11-09)\\nhost: fake-triple\\n' ;;\n" \
    "    *) exit 1 ;;\n" \
    "esac\n"
FAKE_CARGO = "#!/bin/sh\n" \
    'here=$(cd "$(dirname "$0")" && pwd)\n' \
    'case ${1:-} in --version) echo "cargo VERSION (fake 2026-11-09)"; exit 0 ;; esac\n' \
    'n=$(($(cat "$here/count" 2> /dev/null || echo 0) + 1)) && echo "$n" > "$here/count"\n' \
    "n=$(printf '%04d' \"$n\")\n" \
    "printf '%s\\n' \"$@\" > \"$here/args.$n\"\n" \
    'env > "$here/env.$n"\n' \
    'echo "start $$" >> "$here/events"\n' \
    'if [ -f "$here/sleep" ]; then sleep 1; fi\n' \
    'echo "end $$" >> "$here/events"\n' \
    'if [ -f "$here/fail" ]; then exit 101; fi\n' \
    'if [ "$1" = build ]; then\n' \
    '    mkdir -p "$CARGO_TARGET_DIR/release" && cp "$here/program" "$CARGO_TARGET_DIR/release/guard"\n' \
    "fi\n"
TREE = {
    "toolchain": PIN + "\n",
    "Cargo.toml": '[workspace]\nmembers = ["guard"]\n',
    "Cargo.lock": "version = 4\n",
    ".cargo/config.toml": "[net]\noffline = true\n",
    "guard/Cargo.toml": '[package]\nname = "guard"\n',
    "guard/src/main.rs": "fn main() {}\n",
    "guard/tests/cli.rs": "#[test]\nfn t() {}\n",
    "vendor/demo-1.0.0/Cargo.toml": '[package]\nname = "demo"\n',
    "vendor/demo-1.0.0/src/lib.rs": "pub fn demo() {}\n",
    "vendor/demo-1.0.0/.cargo-checksum.json": '{"files":{},"package":"00"}\n',
}
# variables a shell sets for itself in the fake cargo's process, not handed over by build.sh
SHELL_OWN = {"PWD", "OLDPWD", "SHLVL", "_"}
LIB_VAR = "DYLD_FALLBACK_LIBRARY_PATH" if sys.platform == "darwin" else "LD_LIBRARY_PATH"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sum_lines(rs: Path, names) -> str:
    """'<sha256>  <path>' per file, sorted by path in byte order: the form of vendor.sha256 and the digest."""
    return "".join(f"{sha((rs / n).read_bytes())}  {n}\n" for n in sorted(names, key=lambda n: n.encode()))


def files_under(rs: Path, folder: str) -> list:
    return [p.relative_to(rs).as_posix() for p in (rs / folder).rglob("*") if p.is_file()]


def source_digest(rs: Path) -> str:
    """The definition: over the files the build reads outside vendor/, with vendor.sha256 standing for vendor/."""
    names = ["Cargo.toml", "Cargo.lock", "toolchain", ".cargo/config.toml", "build.sh", "vendor.sha256"]
    return sha(sum_lines(rs, names + files_under(rs, "guard")).encode())


def write_vendor_sha256(rs: Path) -> None:
    (rs / "vendor.sha256").write_text(sum_lines(rs, files_under(rs, "vendor")), encoding="utf-8")


def fake_toolchain(folder: Path, version: str = PIN) -> Path:
    folder.mkdir(parents=True)
    for name, text in (("cargo", FAKE_CARGO), ("rustc", FAKE_RUSTC)):
        (folder / name).write_text(text.replace("VERSION", version), encoding="utf-8")
        (folder / name).chmod(0o755)
    (folder / "program").write_text("#!/bin/sh\necho one\n", encoding="utf-8")
    return folder


@pytest.fixture
def tree(tmp_path):
    """A copy of build.sh in tools/rs of a small tree, and a fake toolchain of the pin under HOME/.rustup."""
    tmp = tmp_path.resolve()
    rs = tmp / "repo" / "tools" / "rs"
    for name, text in TREE.items():
        (rs / name).parent.mkdir(parents=True, exist_ok=True)
        (rs / name).write_text(text, encoding="utf-8")
    (rs / "build.sh").write_bytes(BUILD_SH.read_bytes())
    write_vendor_sha256(rs)
    home = tmp / "home"
    tc = fake_toolchain(home / ".rustup" / "toolchains" / "fake" / "bin")
    return rs, home, tc


def run(rs: Path, home: Path, verb: str = "build", path=(), extra=None) -> subprocess.CompletedProcess:
    env = {"PATH": os.pathsep.join([*map(str, path), "/usr/bin", "/bin"]), "HOME": str(home), **(extra or {})}
    return subprocess.run(["sh", str(rs / "build.sh"), verb], env=env, capture_output=True, text=True, timeout=60)


def calls(tc: Path) -> list:
    """(arguments, environment) of each recorded cargo call."""
    out = []
    for args in sorted(tc.glob("args.*")):
        lines = (tc / f"env.{args.suffix[1:]}").read_text(encoding="utf-8").splitlines()
        out.append((args.read_text(encoding="utf-8").splitlines(), dict(ln.split("=", 1) for ln in lines if "=" in ln)))
    return out


def test_cargo_runs_offline_locked_in_an_environment_built_from_nothing(tree, tmp_path):
    rs, home, tc = tree
    planted = {"RUSTFLAGS": "-C opt-level=0", "RUSTUP_TOOLCHAIN": "nightly",
               "CARGO_BUILD_TARGET": "x86_64-pc-windows-gnu", "HTTPS_PROXY": "http://proxy.invalid:3128",
               "CARGO_HOME": str(tmp_path / "elsewhere"),
               "CARGO_TARGET_DIR": str(tmp_path / "elsewhere"), "RUSTC": "/bin/false"}
    result = run(rs, home, extra=planted)
    assert result.returncode == 0, result.stderr
    [(args, env)] = calls(tc)
    assert args == ["build", "--offline", "--locked", "--release"]
    assert set(env) - SHELL_OWN - {LIB_VAR} == {"PATH", "HOME", "CARGO_HOME", "CARGO_TARGET_DIR", "RUSTC", "TMPDIR",
                                                "GUARD_LOCK_SHA256", "GUARD_RUSTC", "GUARD_SOURCE_SHA256",
                                                "GUARD_TARGET"}
    # macOS drops DYLD_* when it starts the protected /bin/sh, so a sh script sees the loader path only elsewhere
    assert env.get(LIB_VAR) == (None if sys.platform == "darwin" else f"{tc.parent}/lib")
    for name in ("RUSTFLAGS", "RUSTUP_TOOLCHAIN", "CARGO_BUILD_TARGET", "HTTPS_PROXY"):
        assert name not in env
    assert env["CARGO_HOME"] == env["HOME"] == str(rs / ".cargo-home")
    assert env["CARGO_TARGET_DIR"] == str(rs / "target")
    assert env["TMPDIR"].startswith(str(rs / "target") + "/")
    assert env["RUSTC"] == f"{tc}/rustc"
    assert env["PATH"] == f"{tc}:/usr/bin:/bin"


def test_the_source_digest_follows_its_definition(tree):
    rs, home, tc = tree
    assert run(rs, home).returncode == 0
    (rs / "guard" / "src" / "main.rs").write_text("fn main() { }\n", encoding="utf-8")
    assert run(rs, home).returncode == 0
    first, second = (env for _, env in calls(tc))
    assert second["GUARD_SOURCE_SHA256"] == source_digest(rs) != first["GUARD_SOURCE_SHA256"]
    assert second["GUARD_LOCK_SHA256"] == sha((rs / "Cargo.lock").read_bytes())
    assert second["GUARD_RUSTC"] == f"rustc {PIN} (fake 2026-11-09)"
    assert second["GUARD_TARGET"] == "fake-triple"


def test_the_program_appears_by_a_rename_and_a_reader_keeps_the_old_one(tree):
    rs, home, tc = tree
    assert run(rs, home).returncode == 0
    program = rs / "bin" / "guard"
    first = program.stat().st_ino
    with program.open("rb") as reader:
        (tc / "program").write_text("#!/bin/sh\necho two\n", encoding="utf-8")
        result = run(rs, home)
        assert result.returncode == 0, result.stderr
        assert reader.read() == b"#!/bin/sh\necho one\n"
    assert program.stat().st_ino != first
    assert program.read_bytes() == b"#!/bin/sh\necho two\n"
    assert os.access(program, os.X_OK)
    assert sorted(p.name for p in program.parent.iterdir()) == ["guard"]


def test_a_failing_cargo_leaves_the_old_program_and_exits_non_zero(tree):
    rs, home, tc = tree
    assert run(rs, home).returncode == 0
    (tc / "fail").touch()
    (tc / "program").write_text("#!/bin/sh\necho two\n", encoding="utf-8")
    result = run(rs, home)
    assert result.returncode == 1
    assert "cargo build failed" in result.stderr
    assert (rs / "bin" / "guard").read_bytes() == b"#!/bin/sh\necho one\n"


def test_two_calls_at_once_do_not_run_cargo_at_the_same_time(tree):
    rs, home, tc = tree
    (tc / "sleep").touch()
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home)}
    procs = [subprocess.Popen(["sh", str(rs / "build.sh"), "build"], env=env, stderr=subprocess.PIPE, text=True)
             for _ in range(2)]
    errs = [p.communicate(timeout=60)[1] for p in procs]
    assert [p.returncode for p in procs] == [0, 0], errs
    events = (tc / "events").read_text(encoding="utf-8").split()
    assert events[0::4] == ["start", "start"] and events[2::4] == ["end", "end"]
    assert events[1::4] == events[3::4] and events[1] != events[5]  # each call ends before the next starts
    assert any("waiting for the lock" in e and "up to date" in e for e in errs), errs
    assert tokens(rs) == ["free"]


def test_another_compiler_in_the_toolchain_folder_and_on_path_is_refused(tree):
    rs, home, tc = tree
    other = fake_toolchain(home / ".rustup" / "toolchains" / "old" / "bin", "1.99.0")
    for name in ("cargo", "rustc"):
        (tc / name).write_text((other / name).read_text(encoding="utf-8"), encoding="utf-8")
    on_path = fake_toolchain(home / "path-bin", "1.101.0")
    result = run(rs, home, path=[on_path])
    assert result.returncode == 1
    assert f"of the pin {PIN}" in result.stderr
    assert "rustc 1.99.0" in result.stderr and "rustc 1.101.0" in result.stderr
    assert calls(tc) == calls(other) == calls(on_path) == []


@pytest.mark.parametrize("proxy", ["rustup beside it", "cargo and rustc are one file"])
def test_a_rustup_proxy_folder_on_path_is_never_run(tree, proxy):
    rs, home, tc = tree
    folder = fake_toolchain(home / "proxies", PIN)
    if proxy == "rustup beside it":
        (folder / "rustup").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    else:
        (folder / "cargo").write_bytes((folder / "rustc").read_bytes())
    result = run(rs, home, path=[folder])
    assert result.returncode == 0, result.stderr
    assert not (folder / "rustc-ran").exists() and calls(folder) == []
    assert len(calls(tc)) == 1


def tokens(rs: Path) -> list:
    """The lock's token names; the folder of a second first call may lie beside them, unused."""
    names = (p.name for p in (rs / "target" / "build.lock").iterdir())
    return sorted(n for n in names if n == "free" or n.startswith("held."))


def change_one_byte(path: Path) -> None:
    data = bytearray(path.read_bytes())
    data[0] ^= 1
    path.write_bytes(bytes(data))


@pytest.mark.parametrize("damage", ["changed byte", "changed byte and checksum file", "missing file", "extra file"])
def test_a_vendored_tree_that_differs_from_vendor_sha256_is_refused(tree, damage):
    rs, home, tc = tree
    crate = rs / "vendor" / "demo-1.0.0"
    named = "vendor/demo-1.0.0/src/lib.rs"
    if damage.startswith("changed byte"):
        change_one_byte(crate / "src" / "lib.rs")
    if damage == "changed byte and checksum file":
        files = {"src/lib.rs": sha((crate / "src" / "lib.rs").read_bytes())}
        (crate / ".cargo-checksum.json").write_text(f'{{"files":{files},"package":"00"}}\n', encoding="utf-8")
    if damage == "missing file":
        (crate / "src" / "lib.rs").unlink()
    if damage == "extra file":
        named = "vendor/demo-1.0.0/src/extra.rs"
        (rs / named).write_text("pub fn extra() {}\n", encoding="utf-8")
    for verb in ("build", "test", "clippy"):
        result = run(rs, home, verb)
        assert result.returncode == 1
        assert "refused: vendor/ differs from vendor.sha256" in result.stderr and named in result.stderr
    assert calls(tc) == []


def test_fmt_and_clippy_hand_over_their_checks(tree):
    rs, home, tc = tree
    assert run(rs, home, "clippy").returncode == 0
    change_one_byte(rs / "vendor" / "demo-1.0.0" / "src" / "lib.rs")
    assert run(rs, home, "fmt").returncode == 0  # fmt reads no vendored file, so it does not compare them
    (clippy, _), (fmt, _) = calls(tc)
    assert clippy == ["clippy", "--offline", "--locked", "--all-targets", "--", "-D", "warnings"]
    assert fmt == ["fmt", "--all", "--check"]


def test_a_cargo_configuration_above_tools_rs_is_refused(tree):
    rs, home, tc = tree
    (rs.parents[1] / ".cargo").mkdir()
    (rs.parents[1] / ".cargo" / "config.toml").write_text("[build]\nrustflags = []\n", encoding="utf-8")
    result = run(rs, home)
    assert result.returncode == 1 and str(rs.parents[1] / ".cargo" / "config.toml") in result.stderr
    assert calls(tc) == []


@pytest.mark.parametrize("entry", ["config", ".extra.toml", "..x", "sub"])
def test_anything_but_config_toml_in_tools_rs_cargo_is_refused(tree, entry):
    """cargo 1.100.0 prefers .cargo/config to config.toml beside it, and the digest covers config.toml only."""
    rs, home, tc = tree
    if entry in ("config", "..x"):  # `..x` is a name only the glob .cargo/..?* finds
        (rs / ".cargo" / entry).write_text('[build]\ntarget-dir = "elsewhere"\n', encoding="utf-8")
    elif entry == "sub":  # an empty folder
        (rs / ".cargo" / entry).mkdir()
    else:  # a link of another name
        (rs.parent / "outside.toml").write_text("[build]\n", encoding="utf-8")
        os.symlink(rs.parent / "outside.toml", rs / ".cargo" / entry)
    for verb in ("build", "fmt"):
        result = run(rs, home, verb)
        assert result.returncode == 1 and f"tools/rs/.cargo/{entry}: " in result.stderr
    assert calls(tc) == []


@pytest.mark.parametrize("verb", ["", "install", "build test"])
def test_a_wrong_call_is_a_usage_error(tree, verb):
    rs, home, tc = tree
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home)}
    result = subprocess.run(["sh", str(rs / "build.sh"), *verb.split()], env=env, capture_output=True, text=True)
    assert result.returncode == 2 and "usage" in result.stderr
    assert calls(tc) == []


@pytest.mark.parametrize("name", ["config.toml", "config"])
def test_a_cargo_configuration_in_the_cargo_home_is_refused(tree, name):
    rs, home, tc = tree
    planted = rs / ".cargo-home" / name
    planted.parent.mkdir()
    planted.write_text("[build]\nrustflags = []\n", encoding="utf-8")
    result = run(rs, home)
    assert result.returncode == 1 and str(planted) in result.stderr
    assert calls(tc) == []


@pytest.mark.parametrize("folder, link, verb", [
    ("vendor", "vendor/demo-1.0.0/src/linked.rs", "build"),
    ("guard", "guard/src/linked.rs", "fmt"),  # guard/ is checked for every verb, fmt too
])
def test_a_link_under_vendor_or_guard_is_refused(tree, folder, link, verb):
    rs, home, tc = tree
    (rs.parent / "outside.rs").write_text("pub fn outside() {}\n", encoding="utf-8")
    os.symlink(rs.parent / "outside.rs", rs / link)
    result = run(rs, home, verb)
    assert result.returncode == 1
    assert f"tools/rs/{folder}/ holds what is neither" in result.stderr and link in result.stderr
    assert calls(tc) == []


def test_a_lock_left_by_a_process_that_is_gone_is_taken_over(tree):
    rs, home, tc = tree
    gone = subprocess.run(["sh", "-c", "echo $$"], capture_output=True, text=True, check=True).stdout.strip()
    (rs / "target" / "build.lock").mkdir(parents=True)
    (rs / "target" / "build.lock" / f"held.{gone}").touch()
    result = run(rs, home)
    assert result.returncode == 0, result.stderr
    assert f"the lock's holder (pid {gone}) is gone" in result.stderr and len(calls(tc)) == 1
    assert tokens(rs) == ["free"]
    assert sorted(p.name for p in (rs / "bin").iterdir()) == ["guard"]


def test_after_a_killed_build_and_after_a_failed_one_the_next_call_runs(tree):
    rs, home, tc = tree
    (tc / "sleep").touch()
    killed = subprocess.Popen(["sh", str(rs / "build.sh"), "build"], env={"PATH": "/usr/bin:/bin", "HOME": str(home)},
                              stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 30
    while not (tc / "events").exists() and time.monotonic() < deadline:  # cargo runs: the lock is held
        time.sleep(0.05)
    killed.kill()
    killed.wait()
    (tc / "sleep").unlink()
    after_kill = run(rs, home)
    assert after_kill.returncode == 0 and f"(pid {killed.pid}) is gone" in after_kill.stderr
    (tc / "fail").touch()
    assert run(rs, home).returncode == 1
    (tc / "fail").unlink()
    after_fail = run(rs, home)
    assert after_fail.returncode == 0 and "waiting" not in after_fail.stderr
    assert tokens(rs) == ["free"]


def guard_answer(tmp: Path, command: str) -> subprocess.CompletedProcess:
    """The guard of this checkout on one Bash call, nothing inherited. The event's folder is a repository of the
    test's own (the checkout's guard.json and copies of the two scripts, no guard.local.json), so a local override
    of the checkout that runs the suite cannot decide the answer."""
    repo = tmp / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".claude").mkdir()
    (repo / ".claude" / "guard.json").write_bytes((REPO / ".claude" / "guard.json").read_bytes())
    (repo / "tools" / "rs").mkdir(parents=True)
    for name in ("build.sh", "vendor.sh"):
        (repo / "tools" / "rs" / name).write_bytes((BUILD_SH.parent / name).read_bytes())
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
             "cwd": str(repo), "session_id": "test-build-sh", "tool_use_id": "test-build-sh"}
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp / "home"), "KZ_TELEMETRY_DIR": str(tmp / "telemetry"),
           "KZ_HOST_INSTALL": "ask"}
    return subprocess.run([sys.executable, str(REPO / "tools" / "guard" / "guard.py"), "hook", "pre"],
                          input=json.dumps(event), env=env, capture_output=True, text=True, timeout=60)


SCRIPT_CALLS = [f"{shell}{script} {verb}" for verb in ("build", "test", "clippy", "fmt")
                for shell, script in (("sh ", "tools/rs/build.sh"), ("bash ", "tools/rs/build.sh"),
                                      ("", "tools/rs/build.sh"), ("", "./tools/rs/build.sh"), ("", str(BUILD_SH)),
                                      ("sh ", str(BUILD_SH)))] + ["sh tools/rs/vendor.sh check"]


@pytest.mark.parametrize("command", SCRIPT_CALLS)
def test_the_guard_is_silent_on_the_scripts(tmp_path, command):
    result = guard_answer(tmp_path, command)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_the_guard_asks_on_a_script_that_deletes(tmp_path):
    """The control: without it, a guard that is switched off would pass the test above."""
    script = tmp_path / "deletes.sh"
    script.write_text("rm -f x\n", encoding="utf-8")
    result = guard_answer(tmp_path, f"sh {script}")
    assert result.returncode == 0 and json.loads(result.stdout)["permissionDecision"] == "ask"


def test_a_token_with_the_callers_own_pid_is_the_callers(tree):
    rs, home, tc = tree
    lock = rs / "target" / "build.lock"
    lock.mkdir(parents=True)
    # the planting shell becomes the script by exec, so held.$$ carries the pid build.sh runs with
    plant = f': > "{lock}/held.$$" && exec sh "{rs / "build.sh"}" build'
    result = subprocess.run(["sh", "-c", plant], env={"PATH": "/usr/bin:/bin", "HOME": str(home)},
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "carries this call's pid" in result.stderr and len(calls(tc)) == 1
    assert tokens(rs) == ["free"]


def test_a_token_of_a_live_process_that_is_no_build_is_refused_after_the_wait(tree):
    rs, home, tc = tree
    text = (rs / "build.sh").read_text(encoding="utf-8")
    assert text.count("\nlock_wait=300\n") == 1
    (rs / "build.sh").write_text(text.replace("\nlock_wait=300\n", "\nlock_wait=2\n"), encoding="utf-8")
    lock = rs / "target" / "build.lock"
    lock.mkdir(parents=True)
    token = lock / f"held.{os.getpid()}"  # this test's own process: alive, and no build
    token.touch()
    result = run(rs, home)
    assert result.returncode == 1 and "no lock after 2 s" in result.stderr
    assert f"mv '{token}' '{lock}/free'" in result.stderr
    assert token.exists() and calls(tc) == []
