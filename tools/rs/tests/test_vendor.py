"""The committed workspace: vendor/, vendor.sha256, Cargo.lock, the pins (tracker item #119). No compiler needed.

Cargo.lock and the vendored manifests are read as text: Python 3.9 has no TOML reader, and cargo writes both in
one plain form.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

RS = Path(__file__).resolve().parents[1]
REPO = RS.parents[1]
DIRECT = {"regex", "serde_json", "sha2"}
TOOLCHAIN_FILES = ("rust-toolchain", "rust-toolchain.toml")
# SPDX terms a vendored crate may carry (the brief of #119): MIT, Apache-2.0, BSD, ISC, Zlib, Unicode, Unlicense
LICENCE_TERMS = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Zlib", "Unicode-3.0",
                 "Unicode-DFS-2016", "Unlicense", "LLVM-exception"}


def vendored_files() -> list:
    return sorted((p.relative_to(RS).as_posix() for p in (RS / "vendor").rglob("*") if p.is_file()),
                  key=lambda n: n.encode())


def sha256_lines() -> list:
    return (RS / "vendor.sha256").read_text(encoding="utf-8").splitlines()


def lock_packages() -> list:
    packages = []
    for line in (RS / "Cargo.lock").read_text(encoding="utf-8").splitlines():
        if line == "[[package]]":
            packages.append({"dependencies": []})
        elif packages and re.match(r'^ "[^"]+",$', line):
            packages[-1]["dependencies"].append(line.strip(' ",').split(" ")[0])
        elif packages and re.match(r'^[a-z]+ = "', line):
            key, value = line.split(" = ", 1)
            packages[-1][key] = value.strip('"')
    return packages


def package_section(manifest: str, name: str) -> str:
    """The lines of one [section] of a manifest written by cargo."""
    m = re.search(rf"^\[{re.escape(name)}\]\n(.*?)(?=^\[|\Z)", manifest, re.MULTILINE | re.DOTALL)
    return m.group(1) if m else ""


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, check=True).stdout


def test_vendor_sha256_names_exactly_the_files_of_vendor_each_with_its_digest():
    lines = sha256_lines()
    assert [ln[66:] for ln in lines] == vendored_files()
    for line in lines:
        digest, path = line[:64], line[66:]
        assert line[64:66] == "  "
        assert hashlib.sha256((RS / path).read_bytes()).hexdigest() == digest, path


def test_cargo_lock_names_one_package_per_vendor_folder_and_the_crate():
    packages = lock_packages()
    vendored = [p for p in packages if p.get("source") == "registry+https://github.com/rust-lang/crates.io-index"]
    others = [p for p in packages if p not in vendored]
    assert [(p["name"], p.get("source")) for p in others] == [("guard", None)]
    assert sorted(f"{p['name']}-{p['version']}" for p in vendored) == sorted(d.name for d in (RS / "vendor").iterdir())
    assert all(re.fullmatch(r"[0-9a-f]{64}", p.get("checksum", "")) for p in vendored)


def test_the_crate_has_exactly_the_three_direct_dependencies_each_pinned():
    manifest = (RS / "guard" / "Cargo.toml").read_text(encoding="utf-8")
    assert re.findall(r"^\[([^\]]+)\]$", manifest, re.MULTILINE) == ["package", "dependencies"]
    pins = dict(re.findall(r'^([a-z0-9_-]+) = "=([0-9]+\.[0-9]+\.[0-9]+)"$', package_section(manifest, "dependencies"),
                           re.MULTILINE))
    assert set(pins) == DIRECT
    assert len(package_section(manifest, "dependencies").strip().splitlines()) == len(DIRECT)
    assert not re.search(r"^build\s*=", package_section(manifest, "package"), re.MULTILINE)
    assert not (RS / "guard" / "build.rs").exists()
    versions = {p["name"]: p["version"] for p in lock_packages()}
    [guard] = [p for p in lock_packages() if p["name"] == "guard"]
    assert set(guard["dependencies"]) == DIRECT
    assert {name: versions[name] for name in DIRECT} == pins


def test_every_vendored_crate_carries_an_allowed_licence():
    for crate in sorted((RS / "vendor").iterdir()):
        package = package_section((crate / "Cargo.toml").read_text(encoding="utf-8"), "package")
        m = re.search(r'^license = "([^"]+)"$', package, re.MULTILINE)
        assert m, f"{crate.name}: no SPDX licence expression"
        terms = set(re.split(r"[\s()/]+", m.group(1))) - {"", "OR", "AND", "WITH"}
        assert terms <= LICENCE_TERMS, f"{crate.name}: {m.group(1)}"


def test_the_version_constant_equals_the_python_guards():
    guard_py = (REPO / "tools" / "guard" / "guard.py").read_text(encoding="utf-8")
    main_rs = (RS / "guard" / "src" / "main.rs").read_text(encoding="utf-8")
    [python] = re.findall(r'^VERSION = "([^"]+)"$', guard_py, re.MULTILINE)
    [rust] = re.findall(r'^const VERSION: &str = "([^"]+)";$', main_rs, re.MULTILINE)
    assert rust == python


def test_the_compiler_pin_is_one_version_and_no_rust_toolchain_file_is_tracked_outside_vendor():
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+\n", (RS / "toolchain").read_text(encoding="utf-8"))
    tracked = [p for p in git("ls-files", "-z").split("\0") if not p.startswith("tools/rs/vendor/")]
    assert [p for p in tracked if p.rsplit("/", 1)[-1] in TOOLCHAIN_FILES] == []


def test_a_vendored_rust_toolchain_file_names_neither_a_channel_nor_a_path():
    """vendor/ stays as cargo wrote it, so a crate's own file stays too; it must not pin a toolchain (#119)."""
    for path in sorted(p for p in (RS / "vendor").rglob("*") if p.name in TOOLCHAIN_FILES):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(channel|path)\s*=", text, re.MULTILINE), path
        # without a [toolchain] table, rustup reads the file's one line as a channel name
        assert "[toolchain]" in text or not text.strip(), path


def test_both_scripts_are_executable_in_git():
    lines = git("ls-files", "-s", "--", "tools/rs/build.sh", "tools/rs/vendor.sh").splitlines()
    assert sorted((ln.split("\t")[1], ln.split(" ")[0]) for ln in lines) == [
        ("tools/rs/build.sh", "100755"), ("tools/rs/vendor.sh", "100755")]


def test_every_vendored_file_is_tracked_as_cargo_wrote_it():
    """No vendored .gitignore hides a file, and no checkout converts one (.gitattributes: -text)."""
    tracked = git("ls-files", "-z", "--", "tools/rs/vendor").split("\0")
    assert sorted((p[len("tools/rs/"):] for p in tracked if p), key=lambda n: n.encode()) == vendored_files()
    attrs = subprocess.run(["git", "-C", str(REPO), "check-attr", "--stdin", "-z", "text"],
                           input="\0".join(f"tools/rs/{n}" for n in vendored_files()),
                           capture_output=True, text=True, check=True).stdout.split("\0")
    assert set(attrs[2::3]) == {"unset"}
