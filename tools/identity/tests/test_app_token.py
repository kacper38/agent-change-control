"""The App's token helper with a key made in the test: the JWT's signature verifies, the key reaches openssl on
standard input only, and the API is a fake."""
import base64
import io
import json
import subprocess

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
        app_token.sign(b"x.y", b"-----BEGIN RSA PRIVATE KEY-----\nAAAA\n")
    assert "exit 1" in str(exc.value) and "BEGIN" not in str(exc.value)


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
    monkeypatch.setattr(app_token, "mint", broken)
    out, err = io.StringIO(), io.StringIO()
    assert app_token.main(["token"], out, err) == 1
    assert out.getvalue() == "" and err.getvalue() == ("app_token: no token: the Keychain entry `agent-app-key` "
                                                       "cannot be read (security exit 44)\n")


def test_token_prints_the_token_alone(app_token, monkeypatch):
    monkeypatch.setattr(app_token, "mint", lambda *a, **kw: {"token": "ghs_abc"})
    out, err = io.StringIO(), io.StringIO()
    assert app_token.main(["token"], out, err) == 0 and out.getvalue() == "ghs_abc\n" and err.getvalue() == ""
