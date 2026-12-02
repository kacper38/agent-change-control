#!/usr/bin/env python3
"""app_token — the GitHub App's installation token for this clone (Phase 2 plan step 2.1a, item #108).

  python3 tools/identity/app_token.py token        print an installation token for this repository (cached)
  python3 tools/identity/app_token.py git-credential get|store|erase      git's credential helper for this repository
  python3 tools/identity/app_token.py setup        the clone's git identity and helper (plan section 6, line 4)
  python3 tools/identity/app_token.py session-env  SessionStart hook: GH_TOKEN for each Bash call of the session

The App is named by the key `app` of .claude/guard.json in this clone ({"id": <App ID>, "login": "<slug>[bot]",
"user_id": <the bot account's id>}); the repository by the clone's `origin`. The token is limited to that one
repository and to the App's three permissions (PERMISSIONS). `token` keeps the last one in a file of mode 0600 in
the clone's git directory (CACHE_NAME, shared by its worktrees) and makes a new one when less than RENEW_S are left;
a cache file that is not this user's, is open to others, or names another App or repository is not read. A failed
attempt is marked in a second such file (FAIL_NAME): for BACKOFF_S after it `token` answers no token at once, so a
Keychain dialog nobody answers or an unreachable API holds one Bash call, not each one. The Keychain read and the
signing have time limits (KEYCHAIN_TIMEOUT_S, SIGN_TIMEOUT_S), the API calls HTTP_TIMEOUT_S each.

The key: the Keychain entry `agent-app-key` holds the App's private key, the PEM as one base64 line (plan
section 6, line 6). /usr/bin/security prints it to this process's pipe, and /usr/bin/openssl reads it on standard
input to sign the JWT; the data to sign comes on a second pipe. /usr/bin/openssl by its full path: on the Mac it
is LibreSSL, and the `openssl` on the PATH may be another program. The key is never an argument, a file or output,
and no message of this tool quotes it or a token.

`setup` writes into the clone's own git configuration, which its worktrees share: the bot's name and address,
`commit.gpgsign=false`, and for this repository's https address an emptied helper list followed by this tool, so
git in this clone commits and pushes as the App, for every session and for the owner's own terminal. When no token
can be made the helper answers `quit=1`: git stops at once, asks no other helper and prompts for nothing, so
nothing falls back to the owner's stored login. `setup` refuses, and `session-env` warns, when origin's fetch or push
address as git resolves it (pushurl, insteadOf, pushInsteadOf) is another: a push there would not ask this helper.

`session-env` (the SessionStart hook of .claude/settings.json) appends one line to the file CLAUDE_ENV_FILE
names. Claude Code sources that file before each Bash call, a subagent's included (probe (a), canary
env-file-each-call), so each call runs `token` and gh acts as the App. When no token can be made GH_TOKEN gets the
non-empty, invalid value `app-token-unavailable`: gh fails with 401 and never falls back to the owner's stored
login. Without CLAUDE_ENV_FILE (another harness) it writes nothing; without the key `app` it does nothing at all.
It warns when `setup` has not run; it reads no Keychain and calls no network, so the first Bash call makes the token.

Standard library only, Python >= 3.9. Exit codes: 0 done; 1 no token (the reason on stderr, nothing on stdout);
2 usage.
"""
import argparse
import base64
import calendar
import json
import os
import re
import shlex
import stat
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
KEYCHAIN_TIMEOUT_S = 20  # time to answer a Keychain dialog; the Bash call that ran `token` waits that long
SIGN_TIMEOUT_S = 10      # openssl signs in milliseconds
USER_AGENT = "agent-change-control-app-token"
CACHE_NAME = "agent-app-token.json"
FAIL_NAME = "agent-app-token.failed"
RENEW_S = 600            # a token with less than ten minutes left is replaced
BACKOFF_S = 60           # after a failed attempt, no new one for a minute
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
        r = subprocess.run([SECURITY, "find-generic-password", "-s", KEY_SERVICE, "-w"], capture_output=True,
                           timeout=KEYCHAIN_TIMEOUT_S)
    except OSError as exc:
        raise TokenError(f"{SECURITY} cannot run ({exc.strerror}); the key lives in the macOS Keychain") from None
    except subprocess.TimeoutExpired:  # security is killed; what it printed goes with the exception, unread
        raise TokenError(f"the Keychain entry `{KEY_SERVICE}` was not read within {KEYCHAIN_TIMEOUT_S} s (a "
                         "Keychain dialog nobody answered?)") from None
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
                           capture_output=True, pass_fds=(r_fd,), timeout=SIGN_TIMEOUT_S)
    except OSError as exc:
        raise TokenError(f"{OPENSSL} cannot run ({exc.strerror})") from None
    except subprocess.TimeoutExpired:
        raise TokenError(f"{OPENSSL} did not sign the JWT within {SIGN_TIMEOUT_S} s") from None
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


# --- the cache -----------------------------------------------------------------------------------------------------

def git_dir(root: Path = ROOT) -> Path:
    """The clone's common git directory (a worktree's too)."""
    r = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-common-dir"], capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        raise TokenError(f"{root} is not inside a git clone")
    return (root / r.stdout.strip()).resolve()


def expires_epoch(expires_at: str) -> float:
    return float(calendar.timegm(time.strptime(expires_at, "%Y-%m-%dT%H:%M:%SZ")))


def read_cache(path: Path) -> Optional[dict]:
    """The cached record, or None when the file is missing, not a regular file of this user, open to group or
    others, or unreadable."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not (stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and st.st_mode & 0o077 == 0):
            return None
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            fd = -1
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    finally:
        if fd != -1:
            os.close(fd)
    return data if isinstance(data, dict) else None


def write_cache(path: Path, record: dict) -> None:
    """Write through a new file of mode 0600 and one rename, so a reader sees the old record or the new one."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(record, fh)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def token(root: Path = ROOT, now: Callable[[], float] = time.time,
          minter: Optional[Callable[..., dict]] = None) -> str:
    """A token with at least RENEW_S left: the cached one, or a new one that replaces it; none for BACKOFF_S after
    a failed attempt."""
    app, slug = app_config(root), repo_slug(root)
    path = git_dir(root) / CACHE_NAME
    cached = read_cache(path)
    try:
        fresh = (cached is not None and cached.get("app_id") == app["id"] and cached.get("repository") == slug
                 and isinstance(cached.get("token"), str) and cached["token"]
                 and expires_epoch(cached["expires_at"]) - now() >= RENEW_S)
    except (KeyError, TypeError, ValueError):
        fresh = False
    if fresh:
        return cached["token"]
    mark_path = path.with_name(FAIL_NAME)
    mark = read_cache(mark_path)
    try:
        left = mark["until"] - now() if mark is not None else 0
    except (KeyError, TypeError):
        left = 0
    if 0 < left <= BACKOFF_S:  # a mark further ahead comes from a clock that went back: not obeyed
        raise TokenError(f"an attempt failed less than {BACKOFF_S} s ago, the next waits until then: "
                         f"{mark.get('reason')}")
    try:
        minted = (minter or mint)(root, now)
    except TokenError as exc:  # its message holds no key or token byte, so the mark may keep it
        try:
            write_cache(mark_path, {"until": now() + BACKOFF_S, "reason": str(exc)})
        except OSError:
            pass  # without the mark the next call tries again
        raise
    try:
        write_cache(path, {"app_id": app["id"], "repository": slug, "token": minted["token"],
                           "expires_at": minted["expires_at"]})
    except OSError:
        pass  # the cache only saves calls; the token is good without it
    return minted["token"]


# --- git ---------------------------------------------------------------------------------------------------------

def bot_identity(app: dict) -> tuple:
    """(name, address) the forge links to the bot account: the address is made from the bot's user id."""
    return app["login"], f"{app['user_id']}+{app['login']}@users.noreply.github.com"


def helper_urls(slug: str) -> list:
    """The https addresses of the repository a credential context must name; git matches the path exactly, so
    the address with and without `.git` are both listed."""
    return [f"https://github.com/{slug}.git", f"https://github.com/{slug}"]


def helper_command(script: Path) -> str:
    return f"!python3 {shlex.quote(str(script))} git-credential"


def credential(op: str, stdin, out, err, root: Path = ROOT,
               get_token: Optional[Callable[[], str]] = None) -> int:
    """git's helper protocol: `get` answers this repository on github.com over https; `erase` (git's call after a
    401) drops the cached token when it is the one git names, so the next `get` makes a new one; store does
    nothing, since the token lives in the tool's own cache."""
    fields = {}
    for line in stdin.read().splitlines():
        if not line.strip():
            break
        name, _, value = line.partition("=")
        fields[name] = value
    if op not in ("get", "erase"):
        return 0
    try:
        slug = repo_slug(root)
        path = fields.get("path", "").rstrip("/")
        if fields.get("protocol") != "https" or fields.get("host") != "github.com" or (
                path and path not in (slug, slug + ".git")):
            return 0  # not this repository: no answer, the next helper (none, after setup) is asked
        if op == "erase":
            forget(root, fields.get("password", ""))
            return 0
        value = (get_token or (lambda: token(root)))()
    except Exception as exc:  # every failure, a bug included, ends in quit: git must not fall back to a prompt
        reason = str(exc) if isinstance(exc, TokenError) else f"{type(exc).__name__} in app_token.py"
        if op == "erase":  # git reads nothing back from erase; the token stays until it is renewed
            err.write(f"app_token: the cached token was not dropped: {reason}\n")
            return 0
        err.write(f"app_token: no token for git: {reason}\n")
        out.write("quit=1\n")
        return 0
    out.write(f"username=x-access-token\npassword={value}\n")
    return 0


def forget(root: Path, password: str) -> None:
    """Drop the cache when it holds this token; one another process renewed before the read stays (a renewal
    between the read and the unlink is dropped too, which costs one more mint)."""
    path = git_dir(root) / CACHE_NAME
    cached = read_cache(path)
    if password and cached is not None and cached.get("token") == password:
        try:
            os.unlink(path)
        except FileNotFoundError:  # another git process dropped it first: the token is gone all the same
            pass


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def stray_pushes(root: Path, slug: str) -> list:
    """origin's push addresses, as git resolves them (pushurl, insteadOf, pushInsteadOf), that are not this
    repository's https address: a push there would not ask this helper, so it goes out with another login."""
    urls = git(root, "remote", "get-url", "--push", "--all", "origin").stdout.splitlines()
    return [u for u in urls if u not in helper_urls(slug)]


def setup(root: Path = ROOT, out=None, script: Optional[Path] = None) -> int:
    """Write the clone's identity and helper; refuse when origin's fetch or push address is not this repository's
    https address or when the key `identity` would not count the bot (the approval check reads it)."""
    out = out or sys.stdout
    app, slug = app_config(root), repo_slug(root)
    origin = git(root, "remote", "get-url", "origin").stdout.strip()
    if origin not in helper_urls(slug):
        raise TokenError(f"origin is {origin}, not an https address of {slug}: a credential helper applies to "
                         "https only")
    stray = stray_pushes(root, slug)
    if stray:
        raise TokenError(f"origin pushes to {', '.join(stray)}, not to an https address of {slug}: that push would "
                         "go out with another login than the App's")
    name, email = bot_identity(app)
    cfg = json.loads((root / ".claude" / "guard.json").read_text(encoding="utf-8"))
    ident = cfg.get("identity") if isinstance(cfg.get("identity"), dict) else {}
    if name.lower() not in [s.lower() for s in ident.get("logins") or []] or email.lower() not in [
            s.lower() for s in ident.get("emails") or []]:
        raise TokenError(f"the key `identity` of .claude/guard.json does not list {name} and {email}; the approval "
                         "check would not count these commits as agent work")
    helper = helper_command(script or Path(__file__).resolve())
    steps = [("user.name", name), ("user.email", email), ("commit.gpgsign", "false")]
    for key, value in steps:
        r = git(root, "config", "--local", key, value)
        if r.returncode != 0:
            raise TokenError(f"git config --local {key} failed: {r.stderr.strip()}")
    for url in helper_urls(slug):
        key = f"credential.{url}.helper"
        git(root, "config", "--local", "--unset-all", key)  # exit 5 when unset: nothing to drop
        for value in ("", helper):
            r = git(root, "config", "--local", "--add", key, value)
            if r.returncode != 0:
                raise TokenError(f"git config --local --add {key} failed: {r.stderr.strip()}")
    out.write(f"app_token setup: this clone commits as {name} <{email}>, unsigned, and pushes to {slug} with "
              f"the App's token ({helper}).\n")
    out.write("A commit of your own here: git -c user.name=\"<you>\" -c user.email=\"<your address>\" "
              "-c commit.gpgsign=true commit ...\n")
    return 0


def setup_state(root: Path = ROOT) -> Optional[str]:
    """None when `setup` has run with this copy's App and its helper script exists, else what is missing."""
    try:
        app, slug = app_config(root), repo_slug(root)
    except TokenError as exc:
        return str(exc)
    name, email = bot_identity(app)
    if git(root, "config", "--get", "user.email").stdout.strip() != email:
        return f"git in this clone does not commit as {email}"
    stray = stray_pushes(root, slug)
    if stray:
        return f"origin pushes to {', '.join(stray)}, which this tool's helper does not serve"
    helpers = git(root, "config", "--local", "--get-all", f"credential.{helper_urls(slug)[0]}.helper").stdout
    lines = helpers.splitlines()
    if len(lines) != 2 or lines[0] != "" or not lines[1].startswith("!python3 "):
        return f"the clone's credential helper for {helper_urls(slug)[0]} is not this tool's"
    try:
        script = shlex.split(lines[1][1:])[1]
    except (IndexError, ValueError):  # a hand-edited line: no script word, or unbalanced quotes
        return f"the clone's credential helper for {helper_urls(slug)[0]} is not this tool's"
    if not os.path.isfile(script):
        return f"the clone's credential helper names {script}, which does not exist"
    return None


# --- the session's GH_TOKEN ----------------------------------------------------------------------------------------

UNAVAILABLE = "app-token-unavailable"


def env_line(script: Path) -> str:
    return f'export GH_TOKEN="$(python3 {shlex.quote(str(script))} token 2>/dev/null || echo {UNAVAILABLE})"\n'


def session_env(root: Path = ROOT, environ=None, out=None, script: Optional[Path] = None) -> int:
    """The SessionStart hook; it always exits 0, since a hook cannot stop a session from starting. It reads only
    files and the clone's git configuration: no Keychain and no network (AGENTS.md, harness notes), so the first
    Bash call makes the token."""
    environ = os.environ if environ is None else environ
    out = out or sys.stdout
    try:
        app_config(root)
    except TokenError:
        return 0  # no App in this clone: gh and git stay as they are
    env_file = environ.get("CLAUDE_ENV_FILE")
    warnings = []
    if env_file:
        try:
            with open(env_file, "a", encoding="utf-8") as fh:
                fh.write(env_line(script or Path(__file__).resolve()))
        except OSError as exc:
            warnings.append(f"CLAUDE_ENV_FILE cannot be written ({exc.strerror}): gh acts as whoever is logged in")
    state = setup_state(root)
    if state:
        warnings.append(f"`setup` has not run in this clone ({state}); git commits and pushes as another identity "
                        "than the App's. Run: python3 tools/identity/app_token.py setup")
    for w in warnings:
        out.write(f"app_token: {w}\n")
    return 0


# --- main ----------------------------------------------------------------------------------------------------------

def main(argv: list, out=None, err=None) -> int:
    out, err = out or sys.stdout, err or sys.stderr
    ap = argparse.ArgumentParser(prog="app_token", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("verb", choices=["token", "git-credential", "setup", "session-env"])
    ap.add_argument("op", nargs="?")
    ns = ap.parse_args(argv)
    if ns.verb == "git-credential":
        if ns.op not in ("get", "store", "erase"):
            ap.error("git-credential takes get, store or erase")
        return credential(ns.op, sys.stdin, out, err)
    if ns.op is not None:
        ap.error(f"{ns.verb} takes no argument")
    if ns.verb == "session-env":
        return session_env(out=out)
    try:
        if ns.verb == "setup":
            return setup(out=out)
        out.write(token() + "\n")
    except TokenError as exc:
        err.write(f"app_token: {'setup refused' if ns.verb == 'setup' else 'no token'}: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
