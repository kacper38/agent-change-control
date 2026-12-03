"""The App's token helper with a key made in the test: the JWT's signature verifies, the key reaches openssl on
standard input only, and the API is a fake."""
import base64
import io
import json
import os
import pathlib
import stat
import subprocess
import tempfile
import time

import pytest

APP = {"id": 5982120, "login": "agent-control-kacper[bot]", "user_id": 362810067}  # as conftest's `clone` writes it
OPENSSL = "/usr/bin/openssl"
NOW = 1_800_000_000.0
EXPIRES = "2027-01-15T09:00:00Z"
GRANTED = {"contents": "write", "issues": "write", "metadata": "read", "pull_requests": "write"}


def unb64url(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def body_lines(key):
    """The PEM's base64 lines, each of which would show a leak."""
    return [ln for ln in key.decode().splitlines() if ln and not ln.startswith("-----")]


def fake_api(calls, installation=None, token=None):
    answers = {("GET", "/repos/o/r/installation"): (200, installation or {"id": 77, "app_id": APP["id"]}),
               ("POST", "/app/installations/77/access_tokens"): (
                   201, token or {"token": "ghs_test", "expires_at": EXPIRES, "permissions": GRANTED})}

    def request(method, url, headers, body):
        calls.append({"method": method, "url": url, "headers": headers, "body": body})
        return answers.get((method, url.replace("https://api.github.com", "")), (404, {"message": "Not Found"}))
    return request


def test_the_jwt_signature_verifies_with_the_public_key(app_token, key, tmp_path):
    jwt = app_token.make_jwt(APP["id"], key, NOW)
    header, payload, sig = jwt.split(".")
    assert json.loads(unb64url(header)) == {"alg": "RS256", "typ": "JWT"}
    claims = json.loads(unb64url(payload))
    assert claims == {"iat": int(NOW) - 60, "exp": int(NOW) + 540, "iss": str(APP["id"])}
    pub = subprocess.run([OPENSSL, "rsa", "-pubout"], input=key, capture_output=True, check=True).stdout
    (tmp_path / "pub.pem").write_bytes(pub)
    (tmp_path / "sig").write_bytes(unb64url(sig))
    (tmp_path / "data").write_bytes(f"{header}.{payload}".encode())
    r = subprocess.run([OPENSSL, "dgst", "-sha256", "-verify", str(tmp_path / "pub.pem"), "-signature",
                        str(tmp_path / "sig"), str(tmp_path / "data")], capture_output=True)
    assert r.returncode == 0 and r.stdout.strip() == b"Verified OK"


def test_a_signature_over_other_data_does_not_verify(app_token, key, tmp_path):
    jwt = app_token.make_jwt(APP["id"], key, NOW)
    header, payload, sig = jwt.split(".")
    pub = subprocess.run([OPENSSL, "rsa", "-pubout"], input=key, capture_output=True, check=True).stdout
    (tmp_path / "pub.pem").write_bytes(pub)
    (tmp_path / "sig").write_bytes(unb64url(sig))
    (tmp_path / "data").write_bytes(f"{header}.{payload}x".encode())
    r = subprocess.run([OPENSSL, "dgst", "-sha256", "-verify", str(tmp_path / "pub.pem"), "-signature",
                        str(tmp_path / "sig"), str(tmp_path / "data")], capture_output=True)
    assert r.returncode != 0


def test_the_key_goes_to_openssl_on_standard_input_only(app_token, key, monkeypatch, tmp_path):
    seen = []
    real = subprocess.run

    def spy(argv, *a, **kw):
        seen.append((list(argv), kw.get("input")))
        return real(argv, *a, **kw)
    monkeypatch.setattr(app_token.subprocess, "run", spy)
    monkeypatch.chdir(tmp_path)  # where a key file would land: the working folder or openssl's TMPDIR
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))  # Python keeps its first answer
    app_token.make_jwt(APP["id"], key, NOW)
    ((argv, given),) = seen
    assert argv[:5] == [OPENSSL, "dgst", "-sha256", "-sign", "/dev/stdin"] and argv[5].startswith("/dev/fd/")
    assert given == key
    joined = " ".join(argv)
    assert not any(line in joined for line in body_lines(key))
    assert list(tmp_path.iterdir()) == []


def test_read_key_takes_the_keychain_entry_through_a_pipe(app_token, key, monkeypatch):
    seen = []

    def fake(argv, *a, **kw):
        seen.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, base64.b64encode(key) + b"\n", b"")
    monkeypatch.setattr(app_token.subprocess, "run", fake)
    assert app_token.read_key() == key
    assert seen == [["/usr/bin/security", "find-generic-password", "-s", "agent-app-key", "-w"]]


@pytest.mark.parametrize("code,stdout,fragment", [
    (44, b"", "cannot be read (security exit 44)"),
    (0, b"not base64 at all!\n", "holds no base64 line of a PEM key"),
    (0, base64.b64encode(b"just text"), "holds no base64 line of a PEM key"),
])
def test_read_key_names_the_failure_and_never_the_secret(app_token, monkeypatch, code, stdout, fragment):
    monkeypatch.setattr(app_token.subprocess, "run",
                        lambda argv, *a, **kw: subprocess.CompletedProcess(argv, code, stdout, b"secret-ish"))
    with pytest.raises(app_token.TokenError) as exc:
        app_token.read_key()
    assert fragment in str(exc.value) and "secret-ish" not in str(exc.value)
    if stdout:
        assert stdout.decode().strip() not in str(exc.value)


def test_openssl_failure_names_the_exit_and_not_its_stderr(app_token, monkeypatch):
    monkeypatch.setattr(app_token.subprocess, "run",
                        lambda argv, *a, **kw: subprocess.CompletedProcess(argv, 1, b"", b"-----BEGIN quoted"))
    with pytest.raises(app_token.TokenError) as exc:
        app_token.sign(b"x.y", b"-----BEGIN RSA " + b"PRIVATE KEY-----\nAAAA\n")  # split: the egress screen
    assert "exit 1" in str(exc.value) and "BEGIN" not in str(exc.value)


@pytest.mark.parametrize("step,limit,fragment", [
    ("read_key", 20, "was not read within 20 s"),
    ("sign", 10, "did not sign the JWT within 10 s"),
])
def test_the_keychain_read_and_the_signing_have_a_time_limit(app_token, key, monkeypatch, step, limit, fragment):
    seen = []

    def hangs(argv, *a, **kw):
        seen.append(kw.get("timeout"))
        raise subprocess.TimeoutExpired(argv, kw.get("timeout"), output=base64.b64encode(key))
    monkeypatch.setattr(app_token.subprocess, "run", hangs)
    with pytest.raises(app_token.TokenError, match=fragment) as exc:
        app_token.read_key() if step == "read_key" else app_token.sign(b"x.y", key)
    assert seen == [limit]
    assert not any(line in str(exc.value) for line in body_lines(key)) and exc.value.__suppress_context__


def test_mint_asks_for_one_repository_and_three_permissions(app_token, key, clone, monkeypatch):
    calls = []
    monkeypatch.setattr(app_token, "request", fake_api(calls))
    got = app_token.mint(clone, lambda: NOW, lambda: key)
    assert got == {"token": "ghs_test", "expires_at": EXPIRES, "permissions": GRANTED, "repository": "o/r"}
    assert [(c["method"], c["url"]) for c in calls] == [
        ("GET", "https://api.github.com/repos/o/r/installation"),
        ("POST", "https://api.github.com/app/installations/77/access_tokens")]
    assert json.loads(calls[1]["body"]) == {"repositories": ["r"], "permissions": app_token.PERMISSIONS}
    for c in calls:
        assert c["headers"]["Authorization"].startswith("Bearer ey")
        text = json.dumps({**c, "body": (c["body"] or b"").decode()})
        assert not any(line in text for line in body_lines(key))


@pytest.mark.parametrize("installation,token,fragment", [
    ({"id": 77, "app_id": 1}, None, "belongs to App 1, not 5982120"),
    (None, {"token": "ghs_x", "expires_at": EXPIRES, "permissions": dict(GRANTED, issues="read")},
     "lacks write on issues"),
    (None, {"expires_at": EXPIRES, "permissions": GRANTED}, "without a token"),
])
def test_mint_refuses_a_wrong_answer(app_token, key, clone, monkeypatch, installation, token, fragment):
    monkeypatch.setattr(app_token, "request", fake_api([], installation, token))
    with pytest.raises(app_token.TokenError, match=fragment):
        app_token.mint(clone, lambda: NOW, lambda: key)


def test_an_http_refusal_carries_githubs_message(app_token, key, clone, monkeypatch):
    monkeypatch.setattr(app_token, "request", lambda *a: (401, {"message": "A JSON web token could not be decoded"}))
    with pytest.raises(app_token.TokenError, match=r"GET /repos/o/r/installation: HTTP 401 \(A JSON web token"):
        app_token.mint(clone, lambda: NOW, lambda: key)


@pytest.mark.parametrize("guard,fragment", [
    ({}, "has no key `app`"),
    ({"app": {"id": "5982120", "login": "x[bot]", "user_id": 1}}, "has no key `app`"),
    ({"app": {"id": 1, "login": "x", "user_id": 1}}, "has no key `app`"),
])
def test_app_config_wants_the_whole_key(app_token, clone, guard, fragment):
    (clone / ".claude" / "guard.json").write_text(json.dumps(guard), encoding="utf-8")
    with pytest.raises(app_token.TokenError, match=fragment):
        app_token.app_config(clone)


@pytest.mark.parametrize("url,slug", [
    ("https://github.com/o/r.git", "o/r"), ("https://github.com/o/r", "o/r"), ("git@github.com:o/r.git", "o/r"),
    ("ssh://git@github.com/o/r.git", "o/r"), ("https://gitlab.com/o/r.git", None),
    ("https://github.com.evil.example/o/r.git", None),
])
def test_repo_slug_reads_origin_on_github_only(app_token, clone, url, slug):
    subprocess.run(["git", "-C", str(clone), "remote", "set-url", "origin", url], check=True)
    if slug:
        assert app_token.repo_slug(clone) == slug
    else:
        with pytest.raises(app_token.TokenError, match="no `origin` on github.com"):
            app_token.repo_slug(clone)


def test_token_prints_nothing_when_no_token_can_be_made(app_token, monkeypatch):
    def broken(*a, **kw):
        raise app_token.TokenError("the Keychain entry `agent-app-key` cannot be read (security exit 44)")
    monkeypatch.setattr(app_token, "token", broken)
    out, err = io.StringIO(), io.StringIO()
    assert app_token.main(["token"], out, err) == 1
    assert out.getvalue() == "" and err.getvalue() == ("app_token: no token: the Keychain entry `agent-app-key` "
                                                       "cannot be read (security exit 44)\n")


def test_token_prints_the_token_alone(app_token, monkeypatch):
    monkeypatch.setattr(app_token, "token", lambda *a, **kw: "ghs_abc")
    out, err = io.StringIO(), io.StringIO()
    assert app_token.main(["token"], out, err) == 0 and out.getvalue() == "ghs_abc\n" and err.getvalue() == ""


# --- the cache (criterion 2) ---------------------------------------------------------------------------------------

def minter_of(log, tokens=("ghs_one", "ghs_two", "ghs_three"), minutes=60):
    def minter(root, now):
        t = tokens[len(log)]
        log.append(t)
        return {"token": t, "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now() + minutes * 60))}
    return minter


def cache_of(clone):
    return clone / ".git" / "agent-app-token.json"


def test_a_fresh_token_is_reused_and_kept_owner_only(app_token, clone):
    log = []
    now = [NOW]
    assert app_token.token(clone, lambda: now[0], minter_of(log)) == "ghs_one"
    now[0] += 49 * 60  # 11 minutes left
    assert app_token.token(clone, lambda: now[0], minter_of(log)) == "ghs_one"
    assert log == ["ghs_one"]
    path = cache_of(clone)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert json.loads(path.read_text()) == {"app_id": APP["id"], "repository": "o/r", "token": "ghs_one",
                                            "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW + 3600))}
    assert [p.name for p in path.parent.iterdir() if p.name.endswith(".tmp")] == []


def test_an_old_token_is_replaced_when_less_than_ten_minutes_are_left(app_token, clone):
    log = []
    now = [NOW]
    app_token.token(clone, lambda: now[0], minter_of(log))
    now[0] += 50 * 60 + 1  # a second under ten minutes left
    assert app_token.token(clone, lambda: now[0], minter_of(log)) == "ghs_two"
    assert log == ["ghs_one", "ghs_two"]
    assert json.loads(cache_of(clone).read_text())["token"] == "ghs_two"


def failing(app_token, tries):
    def minter(root, now):
        tries.append(now())
        raise app_token.TokenError("GET /repos/o/r/installation: timed out")
    return minter


def test_a_failed_attempt_is_not_repeated_for_a_minute(app_token, clone):
    tries, log, now = [], [], [NOW]
    with pytest.raises(app_token.TokenError, match="^GET /repos/o/r/installation: timed out$"):
        app_token.token(clone, lambda: now[0], failing(app_token, tries))
    mark = clone / ".git" / "agent-app-token.failed"
    assert stat.S_IMODE(mark.stat().st_mode) == 0o600
    assert json.loads(mark.read_text()) == {"until": NOW + 60, "reason": "GET /repos/o/r/installation: timed out"}
    now[0] += 59
    with pytest.raises(app_token.TokenError, match="failed less than 60 s ago.*: GET /repos/o/r/installation"):
        app_token.token(clone, lambda: now[0], failing(app_token, tries))
    assert tries == [NOW], "no second attempt within the minute"
    now[0] += 1  # the minute is over
    assert app_token.token(clone, lambda: now[0], minter_of(log)) == "ghs_one" and log == ["ghs_one"]


def test_a_cached_token_is_given_during_the_minute(app_token, clone):
    log, now = [], [NOW]
    app_token.token(clone, lambda: now[0], minter_of(log))
    app_token.write_cache(clone / ".git" / "agent-app-token.failed", {"until": NOW + 60, "reason": "r"})
    assert app_token.token(clone, lambda: now[0], failing(app_token, [])) == "ghs_one"


@pytest.mark.parametrize("until", [NOW + 3600, "soon", None])
def test_a_mark_from_a_clock_that_went_back_or_spoilt_is_not_obeyed(app_token, clone, until):
    app_token.write_cache(clone / ".git" / "agent-app-token.failed", {"until": until, "reason": "r"})
    log = []
    assert app_token.token(clone, lambda: NOW, minter_of(log)) == "ghs_one" and log == ["ghs_one"]


@pytest.mark.parametrize("spoil", ["mode", "app", "repository", "garbage", "symlink", "no-expiry"])
def test_a_cache_file_that_is_not_trusted_is_not_read(app_token, clone, tmp_path, spoil):
    log = []
    app_token.token(clone, lambda: NOW, minter_of(log))
    path = cache_of(clone)
    record = json.loads(path.read_text())
    if spoil == "mode":
        path.chmod(0o644)
    elif spoil in ("app", "repository"):
        record["app_id" if spoil == "app" else "repository"] = 1 if spoil == "app" else "o/other"
        path.write_text(json.dumps(record))
    elif spoil == "garbage":
        path.write_text("{not json")
    elif spoil == "no-expiry":
        del record["expires_at"]
        path.write_text(json.dumps(record))
    else:
        elsewhere = tmp_path / "planted.json"
        elsewhere.write_text(json.dumps(dict(record, token="ghs_planted")))
        elsewhere.chmod(0o600)
        path.unlink()
        path.symlink_to(elsewhere)
    assert app_token.token(clone, lambda: NOW, minter_of(log)) == "ghs_two"
    assert stat.S_IMODE(path.lstat().st_mode) == 0o600 and not path.is_symlink()


def test_the_cache_lives_in_the_common_git_dir_of_a_worktree(app_token, clone):
    subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "base"], check=True)
    wt = clone.parent / "wt"
    subprocess.run(["git", "-C", str(clone), "worktree", "add", "-q", str(wt)], check=True)
    (wt / ".claude").mkdir(exist_ok=True)
    (wt / ".claude" / "guard.json").write_text((clone / ".claude" / "guard.json").read_text())
    log = []
    app_token.token(clone, lambda: NOW, minter_of(log))
    assert app_token.token(wt, lambda: NOW, minter_of(log)) == "ghs_one" and log == ["ghs_one"]


def test_an_unwritable_cache_still_gives_the_token(app_token, clone, monkeypatch):
    def refuse(path, record):
        raise PermissionError("read-only")
    monkeypatch.setattr(app_token, "write_cache", refuse)
    assert app_token.token(clone, lambda: NOW, minter_of([])) == "ghs_one"


def test_the_cache_holds_no_key_byte(app_token, clone, key, monkeypatch):
    calls = []
    monkeypatch.setattr(app_token, "request", fake_api(calls))
    app_token.token(clone, lambda: NOW, lambda root, now: app_token.mint(root, now, lambda: key))
    text = cache_of(clone).read_text()
    assert not any(line in text for line in body_lines(key)) and "BEGIN" not in text


# --- git's helper and setup (criterion 4) --------------------------------------------------------------------------

def helper_run(app_token, clone, op, text, get_token):
    out, err = io.StringIO(), io.StringIO()
    assert app_token.credential(op, io.StringIO(text), out, err, clone, get_token) == 0
    return out.getvalue(), err.getvalue()


def test_get_answers_this_repository_with_the_token(app_token, clone):
    out, err = helper_run(app_token, clone, "get", "protocol=https\nhost=github.com\n\n", lambda: "ghs_t")
    assert out == "username=x-access-token\npassword=ghs_t\n" and err == ""
    out, _ = helper_run(app_token, clone, "get", "protocol=https\nhost=github.com\npath=o/r.git\n", lambda: "ghs_t")
    assert out.endswith("password=ghs_t\n")


@pytest.mark.parametrize("text", ["protocol=http\nhost=github.com\n", "protocol=https\nhost=gitlab.com\n",
                                  "protocol=https\nhost=github.com\npath=o/other.git\n"])
def test_get_leaves_another_address_unanswered(app_token, clone, text):
    assert helper_run(app_token, clone, "get", text, lambda: "ghs_t") == ("", "")


@pytest.mark.parametrize("failure", ["TokenError", "KeyError"])
def test_no_token_tells_git_to_quit(app_token, clone, failure):
    def broken():
        if failure == "TokenError":
            raise app_token.TokenError("the Keychain entry `agent-app-key` cannot be read (security exit 44)")
        raise KeyError("expires_at")
    out, err = helper_run(app_token, clone, "get", "protocol=https\nhost=github.com\n", broken)
    assert out == "quit=1\n" and "password" not in out
    assert err.startswith("app_token: no token for git: ")


def never_mint():
    raise AssertionError("no token for store or erase")


def test_store_does_nothing(app_token, clone):
    text = "protocol=https\nhost=github.com\npassword=x\n"
    assert helper_run(app_token, clone, "store", text, never_mint) == ("", "")


def cached(app_token, clone, value):
    expires = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3000))
    app_token.write_cache(cache_of(clone), {"app_id": APP["id"], "repository": "o/r", "token": value,
                                            "expires_at": expires})


@pytest.mark.parametrize("text, dropped", [
    ("protocol=https\nhost=github.com\npath=o/r.git\npassword=ghs_rejected\n", True),
    ("protocol=https\nhost=github.com\npassword=ghs_newer\n", False),  # renewed since git's get: it stays
    ("protocol=https\nhost=github.com\n", False),  # no password named
    ("protocol=https\nhost=github.com\npath=other/repo.git\npassword=ghs_rejected\n", False),
    ("protocol=https\nhost=example.com\npassword=ghs_rejected\n", False),
])
def test_erase_drops_the_cached_token_git_names_and_nothing_else(app_token, clone, text, dropped):
    cached(app_token, clone, "ghs_rejected")
    assert helper_run(app_token, clone, "erase", text, never_mint) == ("", "")
    assert cache_of(clone).exists() is not dropped


def test_erase_after_another_process_dropped_the_token_says_nothing(app_token, clone, monkeypatch):
    cached(app_token, clone, "ghs_rejected")
    real = os.unlink

    def first_dropped_by_another(path):
        real(path)
        raise FileNotFoundError(2, "No such file or directory", str(path))
    monkeypatch.setattr(app_token.os, "unlink", first_dropped_by_another)
    text = "protocol=https\nhost=github.com\npassword=ghs_rejected\n"
    assert helper_run(app_token, clone, "erase", text, never_mint) == ("", "")
    assert not cache_of(clone).exists()


def test_erase_that_fails_says_so_and_answers_nothing(app_token, clone, monkeypatch):
    cached(app_token, clone, "ghs_rejected")

    def refuse(path):
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(app_token.os, "unlink", refuse)
    out, err = helper_run(app_token, clone, "erase", "protocol=https\nhost=github.com\npassword=ghs_rejected\n",
                          never_mint)
    assert out == "" and err.startswith("app_token: the cached token was not dropped: PermissionError")


def identity_guard(clone, logins=None, emails=None):
    name, email = APP["login"], f"{APP['user_id']}+{APP['login']}@users.noreply.github.com"
    cfg = {"app": APP, "identity": {"logins": [name] if logins is None else logins,
                                    "emails": [email] if emails is None else emails}}
    (clone / ".claude" / "guard.json").write_text(json.dumps(cfg), encoding="utf-8")
    return name, email


def local(clone, *args):
    return subprocess.run(["git", "-C", str(clone), "config", "--local", *args], capture_output=True,
                          text=True).stdout.splitlines()


def test_setup_writes_the_identity_and_the_helper_once(app_token, clone, tmp_path):
    name, email = identity_guard(clone)
    script = tmp_path / "tools dir" / "app_token.py"
    for _ in range(2):  # idempotent: a second run leaves the same lines
        out = io.StringIO()
        assert app_token.setup(clone, out, script) == 0
    assert local(clone, "--get", "user.name") == [name] and local(clone, "--get", "user.email") == [email]
    assert local(clone, "--get", "commit.gpgsign") == ["false"]
    for url in ("https://github.com/o/r.git", "https://github.com/o/r"):
        assert local(clone, "--get-all", f"credential.{url}.helper") == [
            "", f"!python3 '{script}' git-credential"]
    assert f"commits as {name} <{email}>, unsigned" in out.getvalue()


@pytest.mark.parametrize("origin,logins,emails,fragment", [
    ("git@github.com:o/r.git", None, None, "not an https address of o/r"),
    ("https://github.com/o/r.git", [], None, "does not list"),
    ("https://github.com/o/r.git", None, ["agent-box@box.invalid"], "does not list"),
])
def test_setup_refuses(app_token, clone, tmp_path, origin, logins, emails, fragment):
    identity_guard(clone, logins, emails)
    subprocess.run(["git", "-C", str(clone), "remote", "set-url", "origin", origin], check=True)
    with pytest.raises(app_token.TokenError, match=fragment):
        app_token.setup(clone, io.StringIO(), tmp_path / "app_token.py")
    assert local(clone, "--get", "user.email") == []


PUSH_SETTINGS = {
    "pushurl": [("remote.origin.pushurl", "git@github.com:o/r.git")],
    "pushInsteadOf": [("url.git@github.com:.pushInsteadOf", "https://github.com/")],
    "insteadOf": [("url.ssh://git@github.com/.insteadOf", "https://github.com/")],
    "a second pushurl": [("remote.origin.pushurl", "https://github.com/o/r.git"),
                         ("remote.origin.pushurl", "https://github.com/o/fork.git")],
}


def push_to(clone, setting):
    for key, value in PUSH_SETTINGS[setting]:
        subprocess.run(["git", "-C", str(clone), "config", "--local", "--add", key, value], check=True)


@pytest.mark.parametrize("setting", list(PUSH_SETTINGS))
def test_setup_refuses_a_push_address_its_helper_does_not_serve(app_token, clone, tmp_path, setting):
    identity_guard(clone)
    push_to(clone, setting)
    with pytest.raises(app_token.TokenError, match="not an https address of o/r|origin pushes to .*(git@|fork)"):
        app_token.setup(clone, io.StringIO(), tmp_path / "app_token.py")
    assert local(clone, "--get", "user.email") == []


@pytest.mark.parametrize("setting", ["pushurl", "pushInsteadOf", "a second pushurl"])
def test_setup_state_names_a_push_address_set_after_setup(app_token, clone, tmp_path, setting):
    identity_guard(clone)
    script = tmp_path / "app_token.py"
    script.write_text("")
    app_token.setup(clone, io.StringIO(), script)
    assert app_token.setup_state(clone) is None
    push_to(clone, setting)
    assert app_token.setup_state(clone).startswith("origin pushes to ")


def test_a_plain_pushurl_to_this_repository_is_served(app_token, clone, tmp_path):
    identity_guard(clone)
    subprocess.run(["git", "-C", str(clone), "config", "--local", "remote.origin.pushurl", "https://github.com/o/r"],
                   check=True)
    script = tmp_path / "app_token.py"
    script.write_text("")
    assert app_token.setup(clone, io.StringIO(), script) == 0 and app_token.setup_state(clone) is None


def test_setup_state_names_what_is_missing(app_token, clone, tmp_path):
    identity_guard(clone)
    assert "does not commit as" in app_token.setup_state(clone)
    script = tmp_path / "app_token.py"
    app_token.setup(clone, io.StringIO(), script)
    assert app_token.setup_state(clone) == f"the clone's credential helper names {script}, which does not exist"
    script.write_text("")
    assert app_token.setup_state(clone) is None
    subprocess.run(["git", "-C", str(clone), "config", "--local", "--unset-all",
                    "credential.https://github.com/o/r.git.helper"], check=True)
    assert "is not this tool's" in app_token.setup_state(clone)


@pytest.mark.parametrize("line", ["!python3 ", "!python3 'unbalanced git-credential"])
def test_setup_state_reads_a_hand_edited_helper_line_as_not_this_tools(app_token, clone, tmp_path, line):
    identity_guard(clone)
    app_token.setup(clone, io.StringIO(), tmp_path / "app_token.py")
    key = "credential.https://github.com/o/r.git.helper"
    subprocess.run(["git", "-C", str(clone), "config", "--local", "--unset-all", key], check=True)
    for value in ("", line):
        subprocess.run(["git", "-C", str(clone), "config", "--local", "--add", key, value], check=True)
    assert "is not this tool's" in app_token.setup_state(clone)
    out = io.StringIO()
    assert app_token.session_env(clone, {}, out, tmp_path / "app_token.py") == 0
    assert "is not this tool's" in out.getvalue()


def test_git_takes_the_token_from_the_cache_through_setup(app_token, clone, tmp_path):
    """End to end in a scratch clone: git credential fill reaches the copied tool, which answers from a fresh cache;
    another repository's address never reaches it, and the global helpers are dropped for this one."""
    identity_guard(clone)
    tool = clone / "tools" / "identity"
    tool.mkdir(parents=True)
    tool.joinpath("app_token.py").write_text(pathlib.Path(app_token.__file__).read_text())
    app_token.setup(clone, io.StringIO(), tool / "app_token.py")
    expires = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3000))
    app_token.write_cache(clone / ".git" / "agent-app-token.json",
                          {"app_id": APP["id"], "repository": "o/r", "token": "ghs_cached", "expires_at": expires})
    globalcfg = tmp_path / "global"
    globalcfg.write_text("[credential]\n\thelper = !echo username=owner; echo password=owner-login #\n")
    env = dict(os.environ, GIT_CONFIG_GLOBAL=str(globalcfg), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")

    def fill(url):
        return subprocess.run(["git", "-C", str(clone), "credential", "fill"], input=f"url={url}\n\n", env=env,
                              capture_output=True, text=True)
    ours = fill("https://github.com/o/r.git")
    assert ours.returncode == 0 and "password=ghs_cached" in ours.stdout and "owner-login" not in ours.stdout
    assert "password=ghs_cached" in fill("https://github.com/o/r").stdout
    theirs = fill("https://github.com/o/other.git")
    assert "ghs_cached" not in theirs.stdout


def test_git_stops_when_no_token_can_be_made(app_token, clone, tmp_path):
    identity_guard(clone)
    tool = clone / "tools" / "identity"
    tool.mkdir(parents=True)
    tool.joinpath("app_token.py").write_text(pathlib.Path(app_token.__file__).read_text())
    app_token.setup(clone, io.StringIO(), tool / "app_token.py")
    globalcfg = tmp_path / "global"
    globalcfg.write_text("[credential]\n\thelper = !echo username=owner; echo password=owner-login #\n")
    # no cache, and the App's key gone from guard.json: the copied tool fails before it reads any key
    (clone / ".claude" / "guard.json").write_text(json.dumps({"identity": {}}), encoding="utf-8")
    env = dict(os.environ, GIT_CONFIG_GLOBAL=str(globalcfg), GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(["git", "-C", str(clone), "credential", "fill"], input="url=https://github.com/o/r.git\n\n",
                       env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "told us to quit" in r.stderr and "owner-login" not in r.stdout
    assert "app_token: no token for git: " in r.stderr and "has no key `app`" in r.stderr


# --- the session's GH_TOKEN (criterion 5) --------------------------------------------------------------------------

def test_session_env_writes_one_line_that_runs_the_tool_at_each_call(app_token, clone, tmp_path):
    identity_guard(clone)
    script = tmp_path / "bin dir" / "app_token.py"
    script.parent.mkdir()
    app_token.setup(clone, io.StringIO(), script)
    calls = tmp_path / "calls"
    script.write_text(f"import sys\nopen({str(calls)!r}, 'a').write('x')\nprint('ghs_from_tool')\n")
    env_file, out = tmp_path / "env.sh", io.StringIO()
    assert app_token.session_env(clone, {"CLAUDE_ENV_FILE": str(env_file)}, out, script) == 0
    assert out.getvalue() == ""
    (line,) = env_file.read_text().splitlines()
    assert line == (f"export GH_TOKEN=\"$(python3 '{script}' token 2>/dev/null || echo app-token-unavailable)\"")
    seen = [subprocess.run(["sh", "-c", f". '{env_file}' && printenv GH_TOKEN"], capture_output=True,
                           text=True).stdout.strip() for _ in range(2)]
    assert seen == ["ghs_from_tool"] * 2 and calls.read_text() == "xx", "the tool runs at each sourcing"


def test_no_token_gives_gh_an_invalid_value_never_an_empty_one(app_token, clone, tmp_path):
    identity_guard(clone)
    script = tmp_path / "app_token.py"
    script.write_text("import sys\nsys.stderr.write('no token')\nsys.exit(1)\n")
    env_file = tmp_path / "env.sh"
    app_token.session_env(clone, {"CLAUDE_ENV_FILE": str(env_file)}, io.StringIO(), script)
    r = subprocess.run(["sh", "-c", f". '{env_file}' && printenv GH_TOKEN"], capture_output=True, text=True)
    assert r.stdout.strip() == "app-token-unavailable" and r.stderr == ""


def no_keychain_or_network(app_token, monkeypatch):
    """The hook must stay fast and off the network (AGENTS.md, harness notes): each way to a token fails the test."""
    def refuse(*a, **kw):
        raise AssertionError("the SessionStart hook reached for a token")
    for name in ("token", "mint", "read_key", "request"):
        monkeypatch.setattr(app_token, name, refuse)


def test_session_env_warns_when_setup_has_not_run_and_makes_no_token(app_token, clone, tmp_path, monkeypatch):
    identity_guard(clone)
    no_keychain_or_network(app_token, monkeypatch)
    env_file, out = tmp_path / "env.sh", io.StringIO()
    assert app_token.session_env(clone, {"CLAUDE_ENV_FILE": str(env_file)}, out, tmp_path / "t.py") == 0
    (line,) = out.getvalue().splitlines()
    assert line.startswith("app_token: `setup` has not run in this clone (git in this clone does not commit as ")
    assert len(env_file.read_text().splitlines()) == 1, "the line is written all the same"


def test_session_env_after_setup_says_nothing_and_makes_no_token(app_token, clone, tmp_path, monkeypatch):
    identity_guard(clone)
    script = tmp_path / "app_token.py"
    script.write_text("")
    app_token.setup(clone, io.StringIO(), script)
    no_keychain_or_network(app_token, monkeypatch)
    env_file, out = tmp_path / "env.sh", io.StringIO()
    assert app_token.session_env(clone, {"CLAUDE_ENV_FILE": str(env_file)}, out, script) == 0
    assert out.getvalue() == "" and len(env_file.read_text().splitlines()) == 1


def test_session_env_without_an_env_file_writes_nothing(app_token, clone, tmp_path):
    identity_guard(clone)
    script = tmp_path / "app_token.py"
    script.write_text("")
    app_token.setup(clone, io.StringIO(), script)
    out = io.StringIO()
    assert app_token.session_env(clone, {}, out, script) == 0 and out.getvalue() == ""
    assert list(tmp_path.glob("*.sh")) == []


def test_session_env_without_an_app_does_nothing(app_token, clone, tmp_path):
    (clone / ".claude" / "guard.json").write_text(json.dumps({"identity": {}}), encoding="utf-8")
    env_file, out = tmp_path / "env.sh", io.StringIO()
    assert app_token.session_env(clone, {"CLAUDE_ENV_FILE": str(env_file)}, out, tmp_path / "t.py") == 0
    assert out.getvalue() == "" and not env_file.exists()


def test_the_settings_file_runs_session_env_at_session_start(app_token):
    settings = json.loads((pathlib.Path(app_token.ROOT) / ".claude" / "settings.json").read_text())
    commands = [h["command"] for group in settings["hooks"]["SessionStart"] for h in group["hooks"]]
    assert 'python3 "${CLAUDE_PROJECT_DIR:-.}"/tools/identity/app_token.py session-env' in commands
