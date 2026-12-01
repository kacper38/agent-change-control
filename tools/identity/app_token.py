#!/usr/bin/env python3
"""app_token — the GitHub App's installation token for this clone (Phase 2 plan step 2.1a, item #108).

  python3 tools/identity/app_token.py token        print an installation token for this repository

The App is named by the key `app` of .claude/guard.json in this clone ({"id": <App ID>, "login": "<slug>[bot]",
"user_id": <the bot account's id>}); the repository by the clone's `origin`. The token is limited to that one
repository and to the App's three permissions (PERMISSIONS).

The key: the Keychain entry `agent-app-key` holds the App's private key, the PEM as one base64 line (plan
section 6, line 6). /usr/bin/security prints it to this process's pipe, and /usr/bin/openssl reads it on standard
input to sign the JWT; the data to sign comes on a second pipe. /usr/bin/openssl by its full path: on the Mac it
is LibreSSL, and the `openssl` on the PATH may be another program. The key is never an argument, a file or output,
and no message of this tool quotes it or a token.

Standard library only, Python >= 3.9. Exit codes: 0 done; 1 no token (the reason on stderr, nothing on stdout);
2 usage.
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

ROOT = Path(__file__).resolve().parents[2]
KEY_SERVICE = "agent-app-key"
SECURITY = "/usr/bin/security"
OPENSSL = "/usr/bin/openssl"
API = "https://api.github.com"
PERMISSIONS = {"contents": "write", "issues": "write", "pull_requests": "write"}
JWT_BACKDATE_S = 60      # GitHub's advice: iat a minute early, against clock drift
JWT_LIFETIME_S = 540     # GitHub allows ten minutes at most
HTTP_TIMEOUT_S = 15
USER_AGENT = "agent-change-control-app-token"
_ORIGIN_RE = re.compile(r"^(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
                        r"([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$")


class TokenError(Exception):
    """No token can be made; the message names the step and never holds a key or token byte."""


# --- configuration -------------------------------------------------------------------------------------------------

def app_config(root: Path = ROOT) -> dict:
    """The key `app` of .claude/guard.json: id and user_id as integers, login ending in [bot]."""
    path = root / ".claude" / "guard.json"
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise TokenError(f"{path} cannot be read: {exc}") from None
    app = cfg.get("app") if isinstance(cfg, dict) else None
    if not (isinstance(app, dict) and isinstance(app.get("id"), int) and isinstance(app.get("user_id"), int)
            and isinstance(app.get("login"), str) and app["login"].endswith("[bot]")):
        raise TokenError(f'{path} has no key `app` of the form {{"id": N, "login": "<slug>[bot]", "user_id": N}}')
    return {"id": app["id"], "login": app["login"], "user_id": app["user_id"]}


def repo_slug(root: Path = ROOT) -> str:
    """owner/name of the clone's `origin` on github.com."""
    r = subprocess.run(["git", "-C", str(root), "remote", "get-url", "origin"], capture_output=True, text=True)
    match = _ORIGIN_RE.match(r.stdout.strip()) if r.returncode == 0 else None
    if not match:
        raise TokenError(f"the clone at {root} has no `origin` on github.com")
    return f"{match.group(1)}/{match.group(2)}"


# --- the key and the JWT -------------------------------------------------------------------------------------------

def read_key() -> bytes:
    """The PEM from the Keychain entry, through a pipe; the entry holds it as base64."""
    try:
        r = subprocess.run([SECURITY, "find-generic-password", "-s", KEY_SERVICE, "-w"], capture_output=True)
    except OSError as exc:
        raise TokenError(f"{SECURITY} cannot run ({exc.strerror}); the key lives in the macOS Keychain") from None
    if r.returncode != 0:  # security's stderr names the item, never its secret; it is left out all the same
        raise TokenError(f"the Keychain entry `{KEY_SERVICE}` cannot be read (security exit {r.returncode})")
    try:
        pem = base64.b64decode(b"".join(r.stdout.split()), validate=True)
    except ValueError:
        pem = b""
    if not pem.startswith(b"-----BEGIN"):
        raise TokenError(f"the Keychain entry `{KEY_SERVICE}` holds no base64 line of a PEM key")
    return pem


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def sign(data: bytes, key: bytes) -> bytes:
    """RS256 over data: the key on openssl's standard input, the data on an inherited pipe."""
    r_fd, w_fd = os.pipe()
    try:
        os.write(w_fd, data)  # a JWT's signing input is far below a pipe's buffer
        os.close(w_fd)
        w_fd = -1
        p = subprocess.run([OPENSSL, "dgst", "-sha256", "-sign", "/dev/stdin", f"/dev/fd/{r_fd}"], input=key,
                           capture_output=True, pass_fds=(r_fd,))
    except OSError as exc:
        raise TokenError(f"{OPENSSL} cannot run ({exc.strerror})") from None
    finally:
        os.close(r_fd)
        if w_fd != -1:
            os.close(w_fd)
    if p.returncode != 0 or not p.stdout:  # openssl's stderr is left out: it could quote what it failed to read
        raise TokenError(f"{OPENSSL} could not sign the JWT (exit {p.returncode})")
    return p.stdout


def make_jwt(app_id: int, key: bytes, now: float) -> str:
    header = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = {"iat": int(now) - JWT_BACKDATE_S, "exp": int(now) + JWT_LIFETIME_S, "iss": str(app_id)}
    payload = b64url(json.dumps(claims, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}".encode("ascii")
    return f"{header}.{payload}.{b64url(sign(signing_input, key))}"


# --- the API -------------------------------------------------------------------------------------------------------

def request(method: str, url: str, headers: dict, body: Optional[bytes]) -> tuple:
    """(HTTP status, parsed JSON or None); network errors raise TokenError. Tests replace this function."""
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        raise TokenError(f"{method} {url}: {getattr(exc, 'reason', exc)}") from None
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, None


def api(method: str, path: str, auth: str, body: Optional[dict] = None, ok: tuple = (200, 201)) -> dict:
    """One call with `Authorization: Bearer <auth>`; a status outside `ok` raises TokenError with GitHub's message."""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": USER_AGENT, "Authorization": f"Bearer {auth}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    status, answer = request(method, API + path, headers, data)
    if status not in ok:
        message = answer.get("message") if isinstance(answer, dict) else None
        raise TokenError(f"{method} {path}: HTTP {status}" + (f" ({message})" if message else ""))
    return answer if isinstance(answer, dict) else {}


def mint(root: Path = ROOT, now: Callable[[], float] = time.time, key_reader: Callable[[], bytes] = read_key) -> dict:
    """A new installation token: {"token", "expires_at", "permissions", "repository"}."""
    app, slug = app_config(root), repo_slug(root)
    jwt = make_jwt(app["id"], key_reader(), now())
    installation = api("GET", f"/repos/{slug}/installation", jwt)
    if installation.get("app_id") != app["id"]:
        raise TokenError(f"the installation on {slug} belongs to App {installation.get('app_id')}, not {app['id']}")
    answer = api("POST", f"/app/installations/{installation.get('id')}/access_tokens", jwt,
                 {"repositories": [slug.split("/", 1)[1]], "permissions": PERMISSIONS})
    token, expires_at = answer.get("token"), answer.get("expires_at")
    if not (isinstance(token, str) and token and isinstance(expires_at, str)):
        raise TokenError("GitHub answered the token request without a token or its expiry")
    granted = answer.get("permissions") or {}
    missing = sorted(k for k, v in PERMISSIONS.items() if granted.get(k) != v)
    if missing:
        raise TokenError(f"the token lacks write on {', '.join(missing)}: the App's permissions changed")
    return {"token": token, "expires_at": expires_at, "permissions": granted, "repository": slug}


# --- main ----------------------------------------------------------------------------------------------------------

def main(argv: list, out=None, err=None) -> int:
    out, err = out or sys.stdout, err or sys.stderr
    ap = argparse.ArgumentParser(prog="app_token", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("verb", choices=["token"])
    ns = ap.parse_args(argv)
    if ns.verb == "token":
        try:
            out.write(mint()["token"] + "\n")
        except TokenError as exc:
            err.write(f"app_token: no token: {exc}\n")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
