"""vendor.sh before it starts docker, in a copy; a fake docker on the PATH records whether it started (#119)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

VENDOR_SH = Path(__file__).resolve().parents[1] / "vendor.sh"
FAKE_DOCKER = "#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$(dirname \"$0\")/docker-started\"\n"


@pytest.fixture
def copy(tmp_path):
    """tools/rs with a copy of vendor.sh and the pin its image's tag names, and a folder with a fake docker."""
    rs = tmp_path / "rs"
    rs.mkdir()
    (rs / "vendor.sh").write_bytes(VENDOR_SH.read_bytes())
    [pin] = re.findall(r"^IMAGE='rust:([0-9.]+)-", VENDOR_SH.read_text(encoding="utf-8"), re.MULTILINE)
    (rs / "toolchain").write_text(pin + "\n", encoding="utf-8")
    fake = tmp_path / "fake-bin"
    fake.mkdir()
    (fake / "docker").write_text(FAKE_DOCKER, encoding="utf-8")
    (fake / "docker").chmod(0o755)
    return rs, fake


def run(rs: Path, *args: str, path: str) -> subprocess.CompletedProcess:
    return subprocess.run(["/bin/sh", str(rs / "vendor.sh"), *args], env={"PATH": path, "HOME": str(rs.parent)},
                          capture_output=True, text=True, timeout=60)


def test_with_nothing_to_refuse_docker_is_started(copy):
    """The control of the tests below: the fake docker is started, read-only for check."""
    rs, fake = copy
    assert run(rs, "check", path=f"{fake}:/usr/bin:/bin").returncode == 0
    args = (fake / "docker-started").read_text(encoding="utf-8").splitlines()
    assert args[:2] == ["run", "--rm"] and f"{rs.resolve()}:/src:ro" in args and args[-2:] == ["inside", "check"]


@pytest.mark.parametrize("args", [["install"], ["check", "extra"]])
def test_a_wrong_call_is_a_usage_error(copy, args):
    rs, fake = copy
    result = run(rs, *args, path=f"{fake}:/usr/bin:/bin")
    assert result.returncode == 2 and "usage: vendor.sh [check]" in result.stderr
    assert not (fake / "docker-started").exists()


@pytest.mark.skipif(os.path.exists("/.dockerenv"), reason="in a container `inside` would vendor")
def test_inside_is_refused_where_no_container_is(copy):
    rs, fake = copy
    result = run(rs, "inside", "check", path=f"{fake}:/usr/bin:/bin")
    assert result.returncode == 1 and "runs only in the container" in result.stderr


def test_a_pin_other_than_the_image_tag_is_refused(copy):
    rs, fake = copy
    (rs / "toolchain").write_text("1.99.0\n", encoding="utf-8")
    result = run(rs, "check", path=f"{fake}:/usr/bin:/bin")
    assert result.returncode == 1 and "the pin 1.99.0" in result.stderr
    assert not (fake / "docker-started").exists()


def test_no_docker_on_path_is_refused(copy, tmp_path):
    rs, _ = copy
    bare = tmp_path / "bare-bin"  # what vendor.sh runs before docker, and no docker (CI has one in /usr/bin)
    bare.mkdir()
    for tool in ("dirname", "cat"):
        os.symlink(shutil.which(tool), bare / tool)
    result = run(rs, "check", path=str(bare))
    assert result.returncode == 1 and "docker is not on PATH" in result.stderr


def test_the_write_mode_refuses_an_existing_vendor_folder(copy):
    rs, fake = copy
    (rs / "vendor").mkdir()
    result = run(rs, path=f"{fake}:/usr/bin:/bin")
    assert result.returncode == 1 and "deletes nothing" in result.stderr
    assert not (fake / "docker-started").exists()
