import importlib.util
import json
import os
import pathlib
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
TOOL = HERE.parent
OPENSSL = "/usr/bin/openssl"
APP = {"id": 5982120, "login": "agent-control-kacper[bot]", "user_id": 362810067}


def _load(name, as_name=None):
    """tools/identity/<name>.py, registered as `as_name` (orchestration's tests load their probe.py too)."""
    as_name = as_name or name
    if as_name in sys.modules:
        return sys.modules[as_name]
    sys.path.insert(0, str(TOOL))
    spec = importlib.util.spec_from_file_location(as_name, TOOL / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[as_name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def app_token():
    return _load("app_token")


@pytest.fixture(scope="session")
def probe():
    _load("app_token")
    return _load("probe", "identity_probe")


@pytest.fixture(scope="session")
def key():
    """A fresh RSA key, made in the test and held in memory only."""
    if not os.access(OPENSSL, os.X_OK):
        pytest.skip(f"{OPENSSL} is not here")
    return subprocess.run([OPENSSL, "genrsa", "2048"], capture_output=True, check=True).stdout


@pytest.fixture
def clone(tmp_path):
    """A clone with an origin on github.com and the `app` key in .claude/guard.json."""
    root = tmp_path / "clone"
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", "https://github.com/o/r.git"], check=True)
    (root / ".claude").mkdir()
    (root / ".claude" / "guard.json").write_text(json.dumps({"app": APP}), encoding="utf-8")
    return root
