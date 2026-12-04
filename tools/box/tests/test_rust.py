"""Item #139 (Phase 3 step 3.2c): the toolchain in the image, the judge's program built once per judge commit, the
doctor's Rust checks. Offline; nothing here starts a container: docker is faked, and the build script that runs in
the container is run here on a copy of tools/rs with a fake toolchain, as tools/rs/tests/test_build_sh.py does."""
import re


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


def test_the_linker_pins_name_libc_and_gcc_by_exact_version(box):
    items = dict(item.split("=", 1) for item in box.read_pins()["RUST_APT_PINS"].split())
    assert set(items) == {"libc6", "libc-bin", "libc6-dev", "gcc"}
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
