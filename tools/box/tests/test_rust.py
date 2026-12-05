"""Item #139 (Phase 3 step 3.2c): the toolchain in the image, the judge's program built once per judge commit, the
doctor's Rust checks. Offline; nothing here starts a container: docker is faked, and the build script that runs in
the container is run here on a copy of tools/rs with a fake toolchain, as tools/rs/tests/test_build_sh.py does."""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess

import pytest

PROGRAM_BUILD = '{"lock": "l", "rustc": "rustc 1.100.0", "source": "%s", "target": "t"}'


@pytest.fixture(scope="module")
def doctor(box_dir):
    spec = importlib.util.spec_from_file_location("box_doctor", box_dir / "doctor.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def stages(box_dir) -> list:
    """The Dockerfile's stages, each the text from one FROM to the next."""
    text = (box_dir / "Dockerfile").read_text(encoding="utf-8")
    return ["FROM " + part for part in re.split(r"^FROM ", text, flags=re.M)[1:]]


# --- pins and Dockerfile ---------------------------------------------------------------------------------------

def test_the_rust_image_is_the_one_vendor_sh_pins_and_the_toolchain_its_version(box, box_dir):
    pins = box.read_pins()
    rs = box_dir.parent / "rs"
    assert re.fullmatch(r"rust:[\w.-]+@sha256:[0-9a-f]{64}", pins["RUST_IMAGE"])
    vendor = re.search(r"^IMAGE='([^']+)'$", (rs / "vendor.sh").read_text(encoding="utf-8"), re.M).group(1)
    assert pins["RUST_IMAGE"] == vendor, "tools/box/pins.env and tools/rs/vendor.sh name different Rust images"
    assert pins["RUST_TOOLCHAIN"] == (rs / "toolchain").read_text(encoding="utf-8").strip()
    assert pins["RUST_IMAGE"].startswith(f"rust:{pins['RUST_TOOLCHAIN']}-")


def test_the_linker_pins_name_libc_gcc_the_compiler_driver_and_binutils_by_exact_version(box):
    items = dict(item.split("=", 1) for item in box.read_pins()["RUST_APT_PINS"].split())
    assert set(items) == {"libc6", "libc-bin", "libc6-dev", "gcc", "gcc-14", "binutils"}
    assert items["gcc-14"] and items["binutils"], "the compiler driver and the linker's package need a version"
    assert items["libc6"] == items["libc-bin"] == items["libc6-dev"], "libc6-dev needs the exact libc6"
    assert all(re.fullmatch(r"[\w.:+~-]+", v) and re.search(r"\d", v) for v in items.values()), items


def test_the_rust_stage_adds_clippy_and_rustfmt_and_checks_the_version(box_dir):
    (rust,) = [s for s in stages(box_dir) if s.startswith("FROM ${RUST_IMAGE} AS rust")]
    assert re.search(r"^ARG RUST_TOOLCHAIN$", rust, re.M)
    assert "rustup component add clippy rustfmt" in rust
    assert "rustc --version" in rust and "${RUST_TOOLCHAIN}" in rust
    for name in ("cargo-clippy", "clippy-driver", "cargo-fmt", "rustfmt"):
        assert name in rust, name


def test_the_final_stage_gets_the_toolchains_folder_and_nothing_else_of_rustup(box_dir):
    final = stages(box_dir)[-1]
    assert final.startswith("FROM ${NODE_IMAGE}\n")
    assert "COPY --from=rust /usr/local/rustup/toolchains /usr/local/rustup/toolchains" in final
    assert re.search(r"^ENV RUSTUP_HOME=/usr/local/rustup$", final, re.M)
    assert "/usr/local/cargo" not in final, "the final stage must not copy cargo's home with the rustup proxies"
    assert [ln for ln in final.splitlines() if "--from=rust" in ln] == [
        "COPY --from=rust /usr/local/rustup/toolchains /usr/local/rustup/toolchains"]


def test_the_linker_pins_are_installed_in_the_final_stage_only(box_dir):
    *earlier, final = stages(box_dir)
    assert not [s for s in earlier if "RUST_APT_PINS" in s]
    assert re.search(r"^ARG RUST_APT_PINS$", final, re.M)
    (install,) = [ln for ln in final.splitlines() if "${RUST_APT_PINS}" in ln]
    assert "apt-get install" in install and "--no-install-recommends" in install


# --- the source digest -----------------------------------------------------------------------------------------

FAKE_RUSTC = ("#!/bin/sh\ncase ${1:-} in\n    --version) echo 'rustc PIN (fake)' ;;\n"
              "    -vV) printf 'rustc PIN (fake)\\nhost: fake-triple\\n' ;;\n    *) exit 1 ;;\nesac\n")
# build: a program that answers `build` with the facts build.sh handed to cargo, as the real program does
FAKE_CARGO = r"""#!/bin/sh
case ${1:-} in --version) echo 'cargo PIN (fake)'; exit 0 ;; esac
if [ "$1" = build ]; then
    mkdir -p "$CARGO_TARGET_DIR/release"
    facts="{\"lock\": \"$GUARD_LOCK_SHA256\", \"rustc\": \"$GUARD_RUSTC\", \"source\": \"$GUARD_SOURCE_SHA256\""
    facts="$facts, \"target\": \"$GUARD_TARGET\"}"
    printf '#!/bin/sh\n[ "$1" = build ] && echo '"'%s'"'\n' "$facts" > "$CARGO_TARGET_DIR/release/guard"
    chmod 755 "$CARGO_TARGET_DIR/release/guard"
fi
"""


def fake_rustup(home, pin) -> str:
    """A RUSTUP_HOME whose one toolchain is the fake of the pin."""
    tc = home / "toolchains" / "fake" / "bin"
    tc.mkdir(parents=True)
    for name, text in (("cargo", FAKE_CARGO), ("rustc", FAKE_RUSTC)):
        (tc / name).write_text(text.replace("PIN", pin), encoding="utf-8")
        (tc / name).chmod(0o755)
    return str(home)


def copy_rs(box_dir, dst):
    shutil.copytree(box_dir.parent / "rs", dst, ignore=shutil.ignore_patterns("target", "bin", ".cargo-home"))


def test_the_script_in_the_container_writes_the_program_and_its_build_answer(box, box_dir, tmp_path):
    """JUDGE_BUILD as the container runs it, on a copy of this clone's tools/rs with a fake toolchain under
    RUSTUP_HOME: build.sh computes the source digest and hands it to cargo; box.py's recipe must give the same."""
    judge, out = tmp_path / "judge", tmp_path / "out"
    copy_rs(box_dir, judge / "tools" / "rs")
    out.mkdir()
    pin = (box_dir.parent / "rs" / "toolchain").read_text(encoding="utf-8").strip()
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "TMPDIR": str(tmp_path),
           "RUSTUP_HOME": fake_rustup(tmp_path / "rustup", pin)}
    r = subprocess.run(["sh", "-c", box.JUDGE_BUILD, "sh", str(judge), str(out)], env=env, capture_output=True,
                       text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert sorted(os.listdir(out)) == ["build.json", "guard"]
    facts = json.loads((out / "build.json").read_text(encoding="utf-8"))
    assert facts["source"] == box.source_digest(str(judge / "tools" / "rs"))
    assert facts["source"] == box.source_digest(str(box_dir.parent / "rs"))
    assert not (judge / "tools" / "rs" / "target").exists(), "the build ran in a copy, not in the judge"


def test_the_digest_follows_the_recipe_of_build_sh(box, tmp_path):
    rs = tmp_path / "rs"
    for name in ("Cargo.toml", "Cargo.lock", "toolchain", ".cargo/config.toml", "build.sh", "vendor.sha256",
                 "guard/src/main.rs", "guard/Cargo.toml", "vendor/x/lib.rs", "tests/t.py"):
        (rs / name).parent.mkdir(parents=True, exist_ok=True)
        (rs / name).write_text(name, encoding="utf-8")
    names = sorted(["Cargo.toml", "Cargo.lock", "toolchain", ".cargo/config.toml", "build.sh", "vendor.sha256",
                    "guard/src/main.rs", "guard/Cargo.toml"], key=str.encode)
    lines = "".join(f"{hashlib.sha256(n.encode()).hexdigest()}  {n}\n" for n in names)
    assert box.source_digest(str(rs)) == hashlib.sha256(lines.encode()).hexdigest()
    before = box.source_digest(str(rs))
    (rs / "vendor" / "x" / "lib.rs").write_text("other", encoding="utf-8")  # vendor.sha256 stands for vendor/
    (rs / "tests" / "t.py").write_text("other", encoding="utf-8")
    assert box.source_digest(str(rs)) == before
    (rs / "guard" / "src" / "main.rs").write_text("other", encoding="utf-8")
    assert box.source_digest(str(rs)) != before


# --- the judge's program ---------------------------------------------------------------------------------------

SHA = "a" * 40


def make_judge(tmp_path):
    rs = tmp_path / "judge" / SHA / "tools" / "rs"
    for name in ("Cargo.toml", "Cargo.lock", "toolchain", ".cargo/config.toml", "build.sh", "vendor.sha256",
                 "guard/src/main.rs"):
        (rs / name).parent.mkdir(parents=True, exist_ok=True)
        (rs / name).write_text(name, encoding="utf-8")
    return str(tmp_path / "judge" / SHA)


def fake_docker(box, monkeypatch, code=0, build_json=None, also=None, plant=None):
    """subprocess.run faked as the container: writes guard and build.json into the folder mounted at /out, then
    hands that folder to plant, as a build script could change it."""
    seen = []

    def fake_run(argv, **kw):
        seen.append(argv)
        out = [a for a in argv if a.endswith(",dst=/out")][0].split(",")[1][len("src="):]
        judge = [a for a in argv if ",dst=/judge," in a + ","][0].split(",")[1][len("src="):]
        if also:
            also()
        if code == 0:
            with open(os.path.join(out, "guard"), "w", encoding="utf-8") as fh:
                fh.write("program")
            text = build_json if build_json is not None else \
                PROGRAM_BUILD % box.source_digest(os.path.join(judge, "tools", "rs"))
            with open(os.path.join(out, "build.json"), "w", encoding="utf-8") as fh:
                fh.write(text)
        if plant:
            plant(out)
        return subprocess.CompletedProcess(argv, code, "line one\nline two\nbuild.sh: cargo build failed (exit 101)\n"
                                           if code else "", "")

    monkeypatch.setattr(box.subprocess, "run", fake_run)
    return seen


def left(tmp_path):
    folder = tmp_path / "judge-bin"
    return sorted(os.listdir(folder)) if folder.is_dir() else []


def test_the_program_is_built_in_a_container_with_no_network_no_token_and_the_judge_read_only(box, monkeypatch,
                                                                                               tmp_path):
    judge = make_judge(tmp_path)
    seen = fake_docker(box, monkeypatch)
    folder = box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert folder == str(tmp_path / "judge-bin" / SHA) == box.judge_bin_folder(str(tmp_path), SHA)
    assert sorted(os.listdir(folder)) == ["build.json", "guard", "guard.sha256"] and left(tmp_path) == [SHA]
    (argv,) = seen
    assert argv[:3] == ["docker", "run", "--rm"] and "agent-box:abc" in argv
    for flag, value in (("--network", "none"), ("--user", "1000:1000"), ("--entrypoint", "timeout"),
                        ("--security-opt", "no-new-privileges"), ("--cap-drop", "ALL"), ("--pids-limit", "512")):
        assert argv[argv.index(flag) + 1] == value, flag
    assert argv[argv.index("-e") + 1] == "HOME=/tmp" and argv.count("-e") == 1
    mounts = [argv[i + 1] for i, a in enumerate(argv) if a == "--mount"]
    assert len(mounts) == 2
    assert f"type=bind,src={judge},dst=/judge,readonly" in mounts
    assert [m for m in mounts if m.endswith(",dst=/out") and "/judge-bin/." in m]
    assert not any(token in a for a in argv for token in box.TOKEN_ENV.values())
    assert not any("TOKEN" in a or "github" in a for a in argv)
    assert box.JUDGE_BUILD_S == 600
    assert argv[argv.index("agent-box:abc"):] == ["agent-box:abc", "-k", "10", "600", "sh", "-c", box.JUDGE_BUILD,
                                                  "sh", "/judge", "/out"]
    assert "--read-only" not in argv and not [a for a in argv if a.startswith("--memory")]


def built_folder(box, tmp_path, judge):
    """<root>/judge-bin/<SHA>/ as a build leaves it: guard, build.json with the judge's digest, guard.sha256."""
    folder = tmp_path / "judge-bin" / SHA
    folder.mkdir(parents=True)
    (folder / "guard").write_text("program", encoding="utf-8")
    (folder / "build.json").write_text(PROGRAM_BUILD % box.source_digest(os.path.join(judge, "tools", "rs")),
                                       encoding="utf-8")
    (folder / "guard.sha256").write_text(f"{hashlib.sha256(b'program').hexdigest()}  guard\n", encoding="utf-8")
    return folder


def snapshot(folder) -> dict:
    return {name: (os.path.islink(folder / name), (folder / name).read_bytes() if (folder / name).exists() else None)
            for name in sorted(os.listdir(folder))}


def test_an_existing_folder_that_passes_the_check_is_taken_without_a_build(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    built_folder(box, tmp_path, judge)
    monkeypatch.setattr(box.subprocess, "run", lambda *a, **k: pytest.fail("a container was started"))
    assert box.judge_program("agent-box:abc", str(tmp_path), SHA, judge) == str(tmp_path / "judge-bin" / SHA)


def _no_guard(folder):
    (folder / "guard").unlink()


def _guard_a_link(folder):
    (folder / "real").write_text("program", encoding="utf-8")
    (folder / "guard").unlink()
    (folder / "guard").symlink_to(folder / "real")


def _build_json_unreadable(folder):
    (folder / "build.json").write_text("not json", encoding="utf-8")


def _other_source(folder):
    (folder / "build.json").write_text(PROGRAM_BUILD % ("0" * 64), encoding="utf-8")


def _no_record(folder):
    (folder / "guard.sha256").unlink()


def _guard_changed(folder):
    (folder / "guard").write_text("changed after the build", encoding="utf-8")


def _relink(folder, name):
    """name becomes a link to a file outside the folder with the same bytes."""
    outside = folder.parent.parent / f"outside-{name}"
    outside.write_bytes((folder / name).read_bytes())
    (folder / name).unlink()
    (folder / name).symlink_to(outside)


def _record_a_link(folder):
    _relink(folder, "guard.sha256")


def _build_json_a_link(folder):
    _relink(folder, "build.json")


def _fourth_entry(folder):
    (folder / "extra").write_text("x", encoding="utf-8")


@pytest.mark.parametrize("spoil, what", [(_no_guard, "guard is missing"), (_guard_a_link, "guard is a link"),
                                         (_build_json_unreadable, "build.json is not readable"),
                                         (_other_source, "names the source"),
                                         (_no_record, "guard.sha256 is missing"),
                                         (_guard_changed, "guard.sha256 records"),
                                         (_record_a_link, "guard.sha256 is a link"),
                                         (_build_json_a_link, "build.json is a link"),
                                         (_fourth_entry, "extra, a regular file")])
def test_an_existing_folder_that_fails_the_check_stops_the_start_and_stays(box, monkeypatch, tmp_path, spoil, what):
    judge = make_judge(tmp_path)
    folder = built_folder(box, tmp_path, judge)
    spoil(folder)
    before = snapshot(folder)
    monkeypatch.setattr(box.subprocess, "run", lambda *a, **k: pytest.fail("a container was started"))
    with pytest.raises(box.BoxError) as exc:
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    message = str(exc.value)
    assert str(folder) in message and what in message and "nothing is deleted" in message
    assert snapshot(folder) == before and left(tmp_path) == [SHA]


@pytest.mark.skipif(not hasattr(os, "getuid") or os.getuid() == 0, reason="uid 0 reads a file of mode 000")
def test_an_unreadable_guard_stops_the_start_with_the_checks_own_message(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    folder = built_folder(box, tmp_path, judge)
    (folder / "guard").chmod(0)
    try:
        with pytest.raises(box.BoxError) as exc:
            box.check_judge_program(str(folder), judge)
        assert "guard is not readable" in str(exc.value) and "nothing is deleted" in str(exc.value)
        assert sorted(os.listdir(folder)) == ["build.json", "guard", "guard.sha256"]
    finally:
        (folder / "guard").chmod(0o644)


def test_a_fresh_build_records_the_guards_sha256_and_passes_the_check(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    fake_docker(box, monkeypatch)
    folder = box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    record = (tmp_path / "judge-bin" / SHA / "guard.sha256").read_text(encoding="utf-8")
    assert record == f"{hashlib.sha256(b'program').hexdigest()}  guard\n"
    assert box.check_judge_program(folder, judge) is None


def test_a_failed_build_names_its_exit_and_last_lines_and_leaves_no_folder(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    fake_docker(box, monkeypatch, code=1)
    with pytest.raises(box.BoxError, match=r"(?s)exit 1\).*cargo build failed \(exit 101\)") as exc:
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert "line two" in str(exc.value)
    assert left(tmp_path) == []


def clock(box, monkeypatch, seconds):
    """box.build_clock faked: the build takes seconds."""
    ticks = iter([1000.0, 1000.0 + seconds])
    monkeypatch.setattr(box, "build_clock", lambda: next(ticks))


@pytest.mark.parametrize("code, killed", [(124, False), (137, True)])
def test_a_build_that_runs_out_of_time_stops_the_start_and_leaves_no_folder(box, monkeypatch, tmp_path, code,
                                                                            killed):
    judge = make_judge(tmp_path)
    fake_docker(box, monkeypatch, code=code)
    clock(box, monkeypatch, box.JUDGE_BUILD_S + 10)
    with pytest.raises(box.BoxError, match="did not end within 600 seconds") as exc:
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert ("killed" in str(exc.value)) is killed and "failed" not in str(exc.value)
    assert left(tmp_path) == []


@pytest.mark.parametrize("code", [124, 137])
def test_exit_124_or_137_before_the_limit_is_a_failed_build(box, monkeypatch, tmp_path, code):
    judge = make_judge(tmp_path)
    fake_docker(box, monkeypatch, code=code)
    clock(box, monkeypatch, 5)
    with pytest.raises(box.BoxError, match=rf"failed \(exit {code}\)") as exc:
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert "did not end within" not in str(exc.value) and left(tmp_path) == []


def _outside(tmp_path, text="the owner's file\n"):
    path = tmp_path / "outside"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_build_that_plants_guard_sha256_as_a_link_leaves_the_file_outside_alone(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    outside = _outside(tmp_path)
    fake_docker(box, monkeypatch, plant=lambda out: os.symlink(outside, os.path.join(out, "guard.sha256")))
    with pytest.raises(box.BoxError, match="guard.sha256"):
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert outside.read_text(encoding="utf-8") == "the owner's file\n" and left(tmp_path) == []


def test_a_guard_sha256_link_that_appears_after_the_entry_check_is_not_followed(box, monkeypatch, tmp_path):
    """The host creates guard.sha256 with O_EXCL | O_NOFOLLOW: a link planted after the folder was checked, as
    by a container that still ran, is not written through."""
    judge = make_judge(tmp_path)
    outside = _outside(tmp_path)
    fake_docker(box, monkeypatch)
    real = box.file_sha256

    def plant_then_hash(path):
        os.symlink(outside, os.path.join(os.path.dirname(path), "guard.sha256"))
        return real(path)

    monkeypatch.setattr(box, "file_sha256", plant_then_hash)
    with pytest.raises(box.BoxError, match="cannot record the sha256"):
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert outside.read_text(encoding="utf-8") == "the owner's file\n" and left(tmp_path) == []


def test_a_build_that_plants_build_json_as_a_link_stops_the_start(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    outside = _outside(tmp_path, PROGRAM_BUILD % box.source_digest(os.path.join(judge, "tools", "rs")))

    def plant(out):
        os.unlink(os.path.join(out, "build.json"))
        os.symlink(outside, os.path.join(out, "build.json"))

    fake_docker(box, monkeypatch, plant=plant)
    with pytest.raises(box.BoxError, match="build.json is a link"):
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert left(tmp_path) == []


def test_a_build_that_plants_guard_as_a_link_stops_the_start(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    outside = _outside(tmp_path)

    def plant(out):
        os.unlink(os.path.join(out, "guard"))
        os.symlink(outside, os.path.join(out, "guard"))

    fake_docker(box, monkeypatch, plant=plant)
    with pytest.raises(box.BoxError, match="guard is a link"):
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert left(tmp_path) == []


@pytest.mark.parametrize("make, kind", [(lambda p: open(p, "w").close(), "a regular file"),
                                        (os.mkdir, "a directory")])
def test_a_build_that_leaves_a_third_entry_stops_the_start(box, monkeypatch, tmp_path, make, kind):
    judge = make_judge(tmp_path)
    fake_docker(box, monkeypatch, plant=lambda out: make(os.path.join(out, "extra")))
    with pytest.raises(box.BoxError, match=f"extra, {kind}"):
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert left(tmp_path) == []


def test_a_docker_call_past_its_timeout_names_docker_ps_and_leaves_no_folder(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    seen = []

    def hang(argv, **kw):
        seen.append(kw.get("timeout"))
        raise subprocess.TimeoutExpired(argv, kw.get("timeout"))

    monkeypatch.setattr(box.subprocess, "run", hang)
    with pytest.raises(box.BoxError, match=r"(?s)may still be running.*docker ps"):
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert seen == [box.JUDGE_BUILD_S + 60] and left(tmp_path) == []


def test_a_judge_without_build_sh_starts_no_container(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    os.unlink(os.path.join(judge, "tools", "rs", "build.sh"))
    monkeypatch.setattr(box.subprocess, "run", lambda *a, **k: pytest.fail("a container was started"))
    with pytest.raises(box.BoxError, match="tools/rs/build.sh"):
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert left(tmp_path) == []


@pytest.mark.parametrize("text", ["", "not json", "[1, 2]", '"source"', '{"lock": "l"}', '{"source": 7}'])
def test_a_build_answer_that_is_not_one_object_with_a_source_stops_the_start(box, monkeypatch, tmp_path, text):
    judge = make_judge(tmp_path)
    fake_docker(box, monkeypatch, build_json=text)
    with pytest.raises(box.BoxError, match="build.json"):
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert left(tmp_path) == []


def test_a_program_that_reports_another_source_stops_the_start(box, monkeypatch, tmp_path):
    judge = make_judge(tmp_path)
    fake_docker(box, monkeypatch, build_json=PROGRAM_BUILD % ("0" * 64))
    with pytest.raises(box.BoxError, match="source digest") as exc:
        box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert "0" * 64 in str(exc.value) and box.source_digest(os.path.join(judge, "tools", "rs")) in str(exc.value)
    assert left(tmp_path) == []


def test_two_builds_of_one_sha_end_with_one_folder(box, monkeypatch, tmp_path):
    """The other start renames its folder into place while this one builds: this one takes that folder."""
    judge = make_judge(tmp_path)

    def other_start():
        built_folder(box, tmp_path, judge)
        other = b"the other's"
        (tmp_path / "judge-bin" / SHA / "guard").write_bytes(other)
        (tmp_path / "judge-bin" / SHA / "guard.sha256").write_text(f"{hashlib.sha256(other).hexdigest()}  guard\n",
                                                                   encoding="utf-8")

    fake_docker(box, monkeypatch, also=other_start)
    folder = box.judge_program("agent-box:abc", str(tmp_path), SHA, judge)
    assert left(tmp_path) == [SHA]
    assert (tmp_path / "judge-bin" / SHA / "guard").read_text(encoding="utf-8") == "the other's"
    assert folder == str(tmp_path / "judge-bin" / SHA)


def test_the_judge_bin_folder_is_mounted_read_only_beside_the_judge(box, tmp_path):
    m = box.mounts(str(tmp_path), "b1", str(tmp_path / "judge" / SHA), "/m.json", str(tmp_path / "judge-bin" / SHA))
    assert len(m) == 6 and m[-1] == (str(tmp_path / "judge-bin" / SHA), "/judge-bin", True)
    assert (str(tmp_path / "judge" / SHA), "/judge", True) in m
    box.check_mounts(m)


def test_the_kit_ships_no_part_of_the_box(box_dir):
    """Review 1 of #152, finding 7: a judge without tools/rs/build.sh stops every start, which is right only while
    the box serves this repository alone, whose main holds build.sh since step 3.2. Shipping the box to another
    repository fails here and brings that decision back to the table."""
    shipped = []
    for line in (box_dir.parents[1] / "kit.manifest").read_text(encoding="utf-8").splitlines():
        fields = line.split("#", 1)[0].split()
        shipped += [f.rstrip("/") for f in fields[1:3] if not f.startswith("@")]
    assert shipped, "kit.manifest names no path"
    for path in shipped:
        for box_path in ("bin/box", "tools/box"):
            assert not (path in (box_path, ".", "") or path.startswith(box_path + "/")
                        or box_path.startswith(path + "/")), f"kit.manifest ships {path}, a part of the box"


# --- the doctor ------------------------------------------------------------------------------------------------

def toolchain(folder, names):
    folder.mkdir(parents=True)
    for name in names:
        (folder / name).write_text(f"#!/bin/sh\necho {name}\n", encoding="utf-8")
        (folder / name).chmod(0o755)
    return folder


def test_the_doctor_finds_the_toolchain_as_build_sh_does_and_never_a_proxy(doctor, tmp_path, monkeypatch):
    toolchain(tmp_path / "toolchains" / "a-proxy" / "bin", ("cargo", "rustc", "rustup"))
    real = toolchain(tmp_path / "toolchains" / "b-real" / "bin", ("cargo", "rustc"))
    monkeypatch.setenv("RUSTUP_HOME", str(tmp_path))
    assert doctor.rust_bin() == str(real)
    monkeypatch.setenv("RUSTUP_HOME", str(tmp_path / "none"))
    assert doctor.rust_bin() == ""


def test_the_doctor_wants_rustc_and_cargo_at_the_pin_by_their_full_paths(doctor, box, monkeypatch, tmp_path):
    pins = box.read_pins()
    wanted = doctor.wanted_versions(pins)
    assert wanted["rustc"] == wanted["cargo"] == pins["RUST_TOOLCHAIN"]
    tc = toolchain(tmp_path / "toolchains" / "x" / "bin", ("cargo", "rustc"))
    monkeypatch.setenv("RUSTUP_HOME", str(tmp_path))
    called = []
    monkeypatch.setattr(doctor, "output", lambda argv: called.append(argv) or f"x {pins['RUST_TOOLCHAIN']} (y)")
    found = {name: (w, f) for name, w, f in doctor.version_checks(pins)}
    assert found["rustc"] == found["cargo"] == (pins["RUST_TOOLCHAIN"], pins["RUST_TOOLCHAIN"])
    assert [str(tc / "rustc"), "--version"] in called and [str(tc / "cargo"), "--version"] in called


def test_the_doctor_needs_clippy_and_rustfmt_beside_the_compiler(doctor, monkeypatch, tmp_path):
    monkeypatch.setenv("RUSTUP_HOME", str(tmp_path))
    toolchain(tmp_path / "toolchains" / "x" / "bin", ("cargo", "rustc", "cargo-clippy"))
    [(ok, line)] = doctor.rust_checks()
    assert not ok and "rustfmt" in line
    (tmp_path / "toolchains" / "x" / "bin" / "rustfmt").write_text("", encoding="utf-8")
    (tmp_path / "toolchains" / "x" / "bin" / "rustfmt").chmod(0o755)
    [(ok, line)] = doctor.rust_checks()
    assert ok, line


def test_the_doctor_runs_the_four_verbs_of_build_sh_in_the_kit_after_the_python_checks(doctor, monkeypatch):
    seen = []

    def fake_run(argv, **kw):
        seen.append((argv, kw.get("cwd")))
        return subprocess.CompletedProcess(argv, 1 if argv[-1] == "clippy" else 0, "done\n", "")

    monkeypatch.setattr(doctor.subprocess, "run", fake_run)
    results = doctor.kit_checks("/kit")
    assert [argv for argv, _ in seen][-4:] == [["sh", "tools/rs/build.sh", verb]
                                               for verb in ("build", "test", "clippy", "fmt")]
    assert seen[0][0][:2] == ["ruff", "check"] and all(cwd == "/kit" for _, cwd in seen)
    assert [ok for ok, _ in results][-4:] == [True, True, False, True]
    assert results[-2][1].startswith("build.sh clippy: exit 1")
