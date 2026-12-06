#!/usr/bin/env python3
"""box — build and start the box (plan step 1.0a): a container in which a session builds with permission checks off.

  bin/box build                       build the image from pins.env, tag agent-box:<git SHA of HEAD>
  bin/box run NAME                    a terminal session in box NAME (needs a terminal)
  bin/box run NAME --brief FILE       one headless session on FILE; writes a result file and prints its path
  bin/box doctor                      show the box is what it claims, and run CI's checks inside it

Standard library only, Python >= 3.9; runs on the owner's Mac. The image build is the one download, and it runs
in the container runtime that is already there. Everything a box keeps lives under ~/.agent-box (never the
owner's own Claude home): claude-home/ (CLAUDE_CONFIG_DIR for every box, transcripts kept 90 days), judge/<SHA>/
(a read-only copy of main, taken at each start, whose hooks are the only ones that run), judge-bin/<SHA>/ (the
judge's Rust program and its build.json, built once per judge SHA in a container of the box's image with no network
and no token, mounted read-only at /judge-bin; a build that fails or whose program reports another source digest
than the judge's starts no box), boxes/NAME/clone/ (the
box's own clone of the repository, made inside the box over HTTPS) and boxes/NAME/results/. The container gets
none of the owner's home, no Docker socket and only these mounts. The Claude token comes from the Keychain entry
agent-box-claude (plan section 7) and reaches the container by variable name only. GitHub access is the App's
installation token (Phase 2 step 2.1c, item #110): the wrapper mints one for each box with
tools/identity/app_token.py, so the App's key stays in the host's Keychain and never enters the box; it writes the
token to boxes/NAME/github/token, which the box mounts read-only as a folder at /run/agent-box/github, and replaces
it by one rename when less than 15 minutes are left, for as long as the wrapper lives. At a clean exit it revokes
the token and removes the file; after a crash the token ends at its expiry, within the hour. Inside, a root-owned
gh shim reads that file at each call, git's credential helper goes through the shim, and the firewall's one
request reads the same file. GH_TOKEN and GITHUB_TOKEN of the host never reach the container. No token is printed,
put on a command line, or kept in the image or the repository; a missing token stops the start with the reason,
and nothing falls back to the owner's own gh login. The box commits as the App's bot, whose name and address come
from the key `app` of .claude/guard.json. A clone whose committed policy (.claude/guard.json at HEAD) does not say
boundary own starts no box. Inside, the judge's guard runs its profile `box` (guard 0.11.0): it logs or denies
and never asks, so the wrapper no longer sets KZ_RULES_OFF (plan section 5, row 1, ended by step 1.0b).
Exit codes: 0 done, 1 refused or failed (the message names what to fix), 2 usage.
"""
import argparse
import calendar
import datetime as _dt
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PINS = os.path.join(HERE, "pins.env")
IMAGE = "agent-box"
CLAUDE_TOKEN = "agent-box-claude"
TOKEN_ENV = {CLAUDE_TOKEN: "CLAUDE_CODE_OAUTH_TOKEN"}
HOST_GITHUB_ENV = ("GH_TOKEN", "GITHUB_TOKEN")  # the host's own GitHub tokens: never in docker's environment
APP_TOKEN = os.path.join(os.path.dirname(HERE), "identity", "app_token.py")
TOKEN_MOUNT = "/run/agent-box/github"  # the folder the box sees; the file in it is TOKEN_FILE
TOKEN_FILE = "token"
# GitHub's installation tokens: `ghs_` and 390 characters with dots and dashes (read 2026-12-02, no longer the
# 40 of letters and digits); the check keeps out what could break a header or a line: whitespace, newlines, `:`.
PLAIN_TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,4096}")
RENEW_LEFT_S = 900  # plan step 2.1c: a new token when less than 15 minutes are left
CHECK_S = 30  # how often the wrapper looks; after the Mac slept, a new token comes within this
RETRY_S = 60  # after a failed renewal, the next attempt
STOP_WAIT_S = 90  # longer than one mint can take (Keychain 20 s, signing 10 s, two calls of 15 s)
MODEL = "claude-opus-5-5"  # plan section 6, decision 13: the wrapper pins the model; a brief cannot change it
TRANSCRIPT_DAYS = 90  # decision 10
PROJECT_DIR_FORM = '"${CLAUDE_PROJECT_DIR:-.}"'
PIN_LINE = re.compile(r"([A-Z][A-Z0-9_]*)=(\S(?:.*\S)?)")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
SLUG = re.compile(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?")


class BoxError(Exception):
    """A refusal or failure with a message that names what to fix."""


def box_root() -> str:
    return os.path.expanduser("~/.agent-box")


def read_pins(path: str = PINS) -> dict:
    pins = {}
    with open(path, encoding="utf-8") as fh:
        for n, raw in enumerate(fh, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            m = PIN_LINE.fullmatch(line)
            if not m:
                raise BoxError(f"{path}:{n}: not KEY=VALUE: {line!r}")
            if m.group(1) in pins:
                raise BoxError(f"{path}:{n}: {m.group(1)} is pinned twice")
            pins[m.group(1)] = m.group(2)
    return pins


def git(*args: str, cwd: str = REPO, stdout=subprocess.PIPE) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, stdout=stdout, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        raise BoxError(f"git {' '.join(args)}: {r.stderr.strip()[:300]}")
    return (r.stdout or "").strip()


def image_tag() -> str:
    """agent-box:<SHA of HEAD>; with uncommitted changes under tools/box, <SHA>-dirty, which only the probe takes."""
    sha = git("rev-parse", "HEAD")
    dirty = git("status", "--porcelain", "--", os.path.relpath(HERE, REPO))
    return f"{IMAGE}:{sha}{'-dirty' if dirty else ''}"


def build(tag: str, out=None) -> None:
    pins = read_pins()
    argv = ["docker", "build", "--file", os.path.join(HERE, "Dockerfile"), "--tag", tag,
            "--label", f"org.opencontainers.image.revision={tag.split(':', 1)[1]}"]
    for key, value in pins.items():
        argv += ["--build-arg", f"{key}={value}"]
    r = subprocess.run(argv + [HERE], stdout=out, stderr=subprocess.STDOUT if out else None)
    if r.returncode != 0:
        raise BoxError(f"docker build failed (exit {r.returncode}) for {tag}")


def clean_image() -> str:
    """The image for HEAD, built if it is not there; a tree with uncommitted box files starts no box."""
    tag = image_tag()
    if tag.endswith("-dirty"):
        raise BoxError("tools/box has uncommitted changes; a box runs only an image tagged with a commit")
    r = subprocess.run(["docker", "image", "inspect", tag], capture_output=True, text=True)
    if r.returncode != 0:
        build(tag, out=sys.stderr)
    return tag


def keychain(service: str) -> str:
    """The secret stored under service for this user. Never printed; a missing entry names itself."""
    try:
        r = subprocess.run(["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s", service,
                            "-w"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BoxError(f"cannot read the Keychain entry {service}: {exc}") from exc
    value = r.stdout.strip()
    if r.returncode != 0 or not value:
        raise BoxError(f"the Keychain entry {service} is missing or empty; store it as plan section 7 says "
                       f"(security add-generic-password -U -a \"$USER\" -s {service} -w)")
    return value


def repo_slug(url: str) -> str:
    m = SLUG.fullmatch(url.strip())
    if not m:
        raise BoxError(f"origin is not a GitHub repository: {url!r}")
    return m.group(1)


def token_env() -> dict:
    """docker's environment: the host's, without the host's GitHub tokens, with the Claude token from the Keychain
    (docker_argv passes it into the container by name)."""
    env = {k: v for k, v in os.environ.items() if k not in HOST_GITHUB_ENV}
    env.update({TOKEN_ENV[service]: keychain(service) for service in TOKEN_ENV})
    return env


# --- the App's token for the box (Phase 2 step 2.1c, item #110) ---------------------------------------------------

def app_token():
    """tools/identity/app_token.py (step 2.1a), the one place that reads the App's key and signs with it."""
    spec = importlib.util.spec_from_file_location("box_app_token", APP_TOKEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def bot_identity(mod) -> tuple:
    """(name, address) of the App's bot, from the key `app` of this checkout's .claude/guard.json."""
    try:
        return mod.bot_identity(mod.app_config(pathlib.Path(REPO)))
    except mod.TokenError as exc:
        raise BoxError(f"no App for the box to act as: {exc}") from None


def app_minter(mod):
    """A function that mints a new installation token for this repository: {"token", "expires_at", ...}."""
    def mint() -> dict:
        try:
            return mod.mint(pathlib.Path(REPO))
        except mod.TokenError as exc:  # its message holds no key or token byte (app_token.py)
            raise BoxError(f"no token from the App: {exc}") from None
    return mint


def app_revoker(mod):
    """A function that revokes an installation token with itself (DELETE /installation/token)."""
    def revoke(token: str) -> None:
        try:
            mod.api("DELETE", "/installation/token", token, ok=(204,))
        except mod.TokenError as exc:
            raise BoxError(f"GitHub did not revoke the token: {exc}") from None
    return revoke


def utc(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def write_token(path: str, token: str) -> None:
    """Write through a new file of mode 0600 and one rename, so a reader in the box sees the old token or the new
    one, never a half-written file."""
    fd, tmp = tempfile.mkstemp(prefix=f".{TOKEN_FILE}.", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(token)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def error_text(exc: Exception) -> str:
    """A BoxError's text, which the kit writes without token text; of any other error only its type."""
    return str(exc) if isinstance(exc, BoxError) else type(exc).__name__


class TokenFeed:
    """The App's installation token for one box, in FOLDER/token: minted at start, replaced by one rename when less
    than renew_left_s are left, looked at every check_s for as long as the wrapper lives. stop() revokes the token
    and removes the file; a mint that ends after stop() revokes its token instead of writing it. No message and no
    line of the log holds a token. The file is the host user's, 0600 in a 0700 folder: the box's user (uid 1000)
    reads it because OrbStack, like Docker Desktop, shows a bind-mounted file as owned by whoever reads it (checked
    2026-12-02). A runtime that keeps host uids, as Docker on a Linux host whose user is not uid 1000, leaves the
    shim without a token: it fails closed with 401, and the probe's token questions fail."""

    def __init__(self, folder: str, mint, revoke, log: str, renew_left_s: float = RENEW_LEFT_S,
                 check_s: float = CHECK_S, now=time.time):
        self.folder, self.path, self.log_path = folder, os.path.join(folder, TOKEN_FILE), log
        self._mint, self._revoke = mint, revoke
        self.renew_left_s, self.check_s, self.now = renew_left_s, check_s, now
        self.token, self.expires = None, 0.0
        self._stop = threading.Event()
        self._lock = threading.Lock()  # between a renewal's write and stop(): no token is written after stop()
        self._closed = False
        self._thread = None

    def log(self, message: str) -> None:
        try:
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(f"{utc(time.time())} {message}\n")
        except OSError:
            pass  # the log is a convenience; the token file is what the box reads

    def start(self) -> None:
        """The first token, written before the box starts; a failure stops the start."""
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        os.chmod(self.folder, 0o700)
        self.renew()
        self.log(f"minted, expires {utc(self.expires)}")
        self._thread = threading.Thread(target=self._loop, name="box-token", daemon=True)
        self._thread.start()

    def renew(self) -> None:
        minted = self._mint()
        token = minted.get("token") if isinstance(minted, dict) else None
        if not (isinstance(token, str) and PLAIN_TOKEN.fullmatch(token)):
            raise BoxError("GitHub answered with a token that is not plain; its text is not shown")
        try:
            expires = float(calendar.timegm(time.strptime(str(minted.get("expires_at")), "%Y-%m-%dT%H:%M:%SZ")))
        except ValueError:
            raise BoxError(f"GitHub answered with an expiry that is not a time: {minted.get('expires_at')!r}") \
                from None
        with self._lock:
            if not self._closed:
                write_token(self.path, token)
                self.token, self.expires = token, expires
                return
        self.revoke_quietly(token, "a token minted after the stop")

    def revoke_quietly(self, token: str, what: str) -> None:
        """Revoke and log; a failure is logged, never raised: the caller is on its way out."""
        try:
            self._revoke(token)
            self.log(f"{what}: revoked")
        except Exception as exc:  # any failure: the token then ends at its expiry, within the hour
            self.log(f"{what}: not revoked, it ends at its expiry: {error_text(exc)}")

    def _loop(self) -> None:
        retry_at = 0.0
        while not self._stop.wait(self.check_s):
            now = self.now()
            if self.expires - now >= self.renew_left_s or now < retry_at:
                continue
            try:
                self.renew()
            except Exception as exc:  # the thread must not die: a dead one would end the box's access unseen
                retry_at = self.now() + RETRY_S
                self.log(f"renewal failed, next try in {RETRY_S} s: {error_text(exc)}")
            else:
                self.log(f"renewed, expires {utc(self.expires)}")

    def stop(self) -> None:
        """A clean exit: no more renewals, the token revoked, the file removed. After a crash none of this happens
        and the token ends at its expiry, within the hour."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=STOP_WAIT_S)
        with self._lock:
            self._closed = True
            token, self.token = self.token, None
        try:
            if token:
                self.revoke_quietly(token, "the token at exit")
        finally:
            try:
                os.unlink(self.path)
            except FileNotFoundError:
                pass
            except OSError as exc:
                self.log(f"the token file was not removed: {exc}")


def committed_boundary(repo: str, rev: str = "HEAD") -> str:
    """boundary in .claude/guard.json as committed at rev; "" when the file or the key is missing."""
    r = subprocess.run(["git", "show", f"{rev}:.claude/guard.json"], cwd=repo, capture_output=True, text=True)
    return boundary_of(r.stdout) if r.returncode == 0 else ""


CLONE_FACTS = ("git -C /work rev-parse HEAD && git -C /work rev-parse --abbrev-ref HEAD && "
               "{ git -C /work show HEAD:.claude/guard.json 2>/dev/null || true; }")


def parse_clone_facts(code: int, stdout: str, stderr: str = "") -> dict:
    lines = stdout.splitlines()
    if code != 0 or len(lines) < 2 or not re.fullmatch(r"[0-9a-f]{40}", lines[0].strip()):
        raise BoxError(f"cannot read the box's clone (exit {code}: {stderr.strip()[:200]}); look at it, "
                       f"nothing is deleted")
    return {"head": lines[0].strip(), "branch": lines[1].strip(), "boundary": boundary_of("\n".join(lines[2:]))}


def clone_facts(image: str, clone: str) -> dict:
    """HEAD, branch and the committed boundary of the box's clone, read by git inside a throwaway container with
    no network and the clone read-only: the session controls that clone, .git/config included, so the owner's
    own git never runs in it."""
    argv = ["docker", "run", "--rm", "--network", "none", "--user", "1000:1000", "--entrypoint", "sh",
            "--security-opt", "no-new-privileges", "--mount", f"type=bind,src={clone},dst=/work,readonly",
            image, "-c", CLONE_FACTS]
    r = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return parse_clone_facts(r.returncode, r.stdout, r.stderr)


VERIFIED = os.path.join(os.path.dirname(HERE), "orchestration", "verified.json")
GATE = "hook-deny-checks-off"


def box_changed_since(sha: str) -> bool:
    """True when tools/box differs between sha and HEAD, or sha is not a commit here."""
    r = subprocess.run(["git", "diff", "--quiet", sha, "HEAD", "--", os.path.relpath(HERE, REPO)], cwd=REPO,
                       capture_output=True)
    return r.returncode != 0


def probe_gate(pins: dict, path: str = VERIFIED, changed=box_changed_since) -> None:
    """No session with permission checks off before the probe has shown that a hook's deny blocks the call, for
    this CLI version and for the image as tools/box is now: the answer also rests on the image's settings and the
    wrapper's rewrite of them, so any change under tools/box since the probed image asks for a new probe run
    (criterion 2 of #63). A record made on an image with uncommitted changes never counts."""
    try:
        with open(path, encoding="utf-8") as fh:
            box = json.load(fh).get("box") or {}
    except (OSError, ValueError, AttributeError) as exc:
        raise BoxError(f"no probe record at {path}: {exc}") from exc
    status = ((box.get("questions") or {}).get(GATE) or {}).get("status")
    if box.get("cli_version") != pins.get("CLAUDE_CODE") or status != "holds":
        raise BoxError(f"the probe has not shown that a hook's deny holds with permission checks off for CLI "
                       f"{pins.get('CLAUDE_CODE')} (record: CLI {box.get('cli_version')}, {GATE} {status}); "
                       f"run python3 tools/box/box_probe.py first")
    probed = str(box.get("image", "")).split(":", 1)[-1]
    if not re.fullmatch(r"[0-9a-f]{40}", probed) or changed(probed):
        raise BoxError(f"tools/box changed since the probed image {box.get('image')}; run python3 "
                       f"tools/box/box_probe.py again before a session starts")


def boundary_of(text: str) -> str:
    """boundary in the text of a guard.json; "" when unreadable or missing."""
    try:
        data = json.loads(text)
    except ValueError:
        return ""
    return str(data.get("boundary", "")) if isinstance(data, dict) else ""


def own_or_refuse(boundary: str, what: str) -> None:
    if boundary != "own":
        raise BoxError(f"{what}: the committed .claude/guard.json says boundary {boundary or 'nothing'}, not own; "
                       f"a box starts only for a boundary own repository")


def require_own(repo: str, rev: str, what: str) -> None:
    """For the owner's own checkout (main); the box's clone is read inside a container (clone_facts)."""
    own_or_refuse(committed_boundary(repo, rev), what)


def take_judge(root: str) -> tuple:
    """(SHA, folder): main as of now, fetched, exported once per SHA, read-only."""
    git("fetch", "--quiet", "origin", "main")
    sha = git("rev-parse", "origin/main")
    require_own(REPO, sha, "main")
    folder = os.path.join(root, "judge", sha)
    if not os.path.isdir(folder):
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        tmp = tempfile.mkdtemp(prefix=f".{sha[:12]}-", dir=os.path.dirname(folder))
        archive = subprocess.Popen(["git", "archive", "--format=tar", sha], cwd=REPO, stdout=subprocess.PIPE)
        untar = subprocess.run(["tar", "-x", "-C", tmp], stdin=archive.stdout, capture_output=True, text=True)
        archive.stdout.close()
        if archive.wait() != 0 or untar.returncode != 0:
            shutil.rmtree(tmp, ignore_errors=True)  # our own half-written export, never anything else
            raise BoxError(f"cannot export main {sha[:12]}: {untar.stderr.strip()[:200]}")
        try:
            os.rename(tmp, folder)
        except OSError:
            shutil.rmtree(tmp, ignore_errors=True)
            if not os.path.isdir(folder):  # another start exported the same SHA at the same time: take that one
                raise BoxError(f"cannot move the export of main {sha[:12]} to {folder}") from None
    return sha, folder


# --- the judge's program (Phase 3 step 3.2c, item #139) -----------------------------------------------------------

JUDGE_BIN_MOUNT = "/judge-bin"
# The files of tools/rs whose digest the program holds, beside every file under guard/ (header of tools/rs/build.sh;
# vendor.sha256 stands for vendor/).
RS_SOURCE_FILES = ("Cargo.toml", "Cargo.lock", "toolchain", ".cargo/config.toml", "build.sh", "vendor.sha256")
# Run by sh in the container, $1 the judge and $2 the output folder: the build runs in a copy, since the judge is
# read-only and build.sh writes target/ and bin/ beside itself.
JUDGE_BUILD_S = 600  # the build's time limit; coreutils timeout in the container ends it, then kills it 10 s later
build_clock = time.monotonic  # how long the build ran; a test replaces it
JUDGE_BUILD = ('set -eu; work=$(mktemp -d); cp -R "$1/tools/rs" "$work/rs"; cd "$work/rs"; sh ./build.sh build; '
               'cp bin/guard "$2/guard"; "$2/guard" build > "$2/build.json"')


def source_digest(rs: str) -> str:
    """The source digest build.sh hands the program, by the recipe in its header: SHA-256 of the lines
    "<sha256 of the file>  <path relative to tools/rs>", sorted by path in byte order. Computed here without running
    anything of the judge's."""
    names = list(RS_SOURCE_FILES)
    for folder, _, files in os.walk(os.path.join(rs, "guard")):
        names += [pathlib.PurePath(os.path.relpath(os.path.join(folder, f), rs)).as_posix() for f in files]
    lines = []
    for name in sorted(names, key=lambda n: n.encode()):
        with open(os.path.join(rs, name), "rb") as fh:
            lines.append(f"{hashlib.sha256(fh.read()).hexdigest()}  {name}\n")
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def judge_bin_folder(root: str, sha: str) -> str:
    return os.path.join(root, "judge-bin", sha)


def read_regular(path: str) -> bytes:
    """The bytes of path, read without following a link and only from a regular file: the program's folder was
    writable by the build container, so the host takes nothing there on trust. Raises OSError otherwise."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"{path} is not a regular file")
        return fh.read()


def file_sha256(path: str) -> str:
    return hashlib.sha256(read_regular(path)).hexdigest()


def entry_kind(path: str) -> str:
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return "missing"
    except OSError as exc:
        return f"not to be looked at ({exc})"
    if stat.S_ISLNK(mode):
        return "a link"
    if stat.S_ISDIR(mode):
        return "a directory"
    return "a regular file" if stat.S_ISREG(mode) else "neither a regular file nor a directory"


def entries_differ(folder: str, names: tuple) -> str:
    """'' when folder holds exactly names, each a regular file and not a link; otherwise the first difference."""
    try:
        found = os.listdir(folder)
    except OSError as exc:
        return f"the folder cannot be listed ({exc})"
    for name in names:
        kind = entry_kind(os.path.join(folder, name))
        if kind != "a regular file":
            return f"{name} is {kind}"
    for name in sorted(set(found) - set(names)):
        return f"it holds {name}, {entry_kind(os.path.join(folder, name))}, besides {', '.join(names)}"
    return ""


def check_judge_program(folder: str, judge: str) -> None:
    """The check of a program folder at every start, a fresh build included: exactly guard, build.json and
    guard.sha256, each a regular file and not a link and read without following one; build.json one JSON object
    whose source is the judge's source digest, and guard.sha256 naming the sha256 guard has now. The record lies
    beside the program: it catches a changed or damaged file, not someone who can write in the owner's home folder
    and change both. Nothing is deleted on a failure."""
    def refuse(what: str):
        raise BoxError(f"the judge's program in {folder} does not pass the check: {what}; nothing is deleted: look "
                       f"at the folder and remove it, and the next start builds it anew")

    what = entries_differ(folder, ("guard", "build.json", "guard.sha256"))
    if what:
        refuse(what)
    try:
        facts = json.loads(read_regular(os.path.join(folder, "build.json")).decode("utf-8"))
    except (OSError, ValueError) as exc:
        refuse(f"build.json is not readable ({exc})")
    try:
        want = source_digest(os.path.join(judge, "tools", "rs"))
    except OSError as exc:
        raise BoxError(f"cannot compute the source digest of the judge in {judge}: {exc}") from None
    got = facts.get("source") if isinstance(facts, dict) else None
    if got != want:
        refuse(f"build.json names the source {json.dumps(got)[:80]}, the judge's tools/rs has {want}")
    try:
        record = read_regular(os.path.join(folder, "guard.sha256")).decode("utf-8")
    except (OSError, ValueError) as exc:
        refuse(f"guard.sha256 is not readable ({exc})")
    try:
        now = file_sha256(os.path.join(folder, "guard"))
    except OSError as exc:
        refuse(f"guard is not readable ({exc})")
    if record != f"{now}  guard\n":
        refuse(f"guard has the sha256 {now}, guard.sha256 records {record.strip()[:80]!r}")


def judge_program(image: str, root: str, sha: str, judge: str) -> str:
    """<root>/judge-bin/<SHA>/ with the judge's program as guard, its answer to `build` as build.json and the
    program's sha256 as guard.sha256, built once per judge SHA in a throwaway container of the box's image: no
    network, uid 1000, no token, the judge read-only. A new folder appears by one rename, so a half-built folder is
    never taken and two starts at once end with one; every folder, new or not, passes check_judge_program before it
    is returned. Fails closed: from step 3.7 on the judge's hooks call this program, so a failed build, an
    unreadable answer, a source digest other than the judge's or a failed check starts no box."""
    folder = judge_bin_folder(root, sha)
    if not os.path.isdir(folder):
        build_judge_program(image, folder, sha, judge)
    check_judge_program(folder, judge)
    return folder


def build_judge_program(image: str, folder: str, sha: str, judge: str) -> None:
    if not os.path.isfile(os.path.join(judge, "tools", "rs", "build.sh")):
        raise BoxError(f"the judge {sha[:12]} has no tools/rs/build.sh, so its program cannot be built; look at "
                       f"{judge}")
    os.makedirs(os.path.dirname(folder), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=f".{sha[:12]}-", dir=os.path.dirname(folder))
    try:
        argv = ["docker", "run", "--rm", "--network", "none", "--user", "1000:1000", "--entrypoint", "timeout",
                "--security-opt", "no-new-privileges", "--cap-drop", "ALL", "--pids-limit", "512", "-e", "HOME=/tmp",
                "--mount", f"type=bind,src={judge},dst=/judge,readonly", "--mount", f"type=bind,src={tmp},dst=/out",
                image, "-k", "10", str(JUDGE_BUILD_S), "sh", "-c", JUDGE_BUILD, "sh", "/judge", "/out"]
        started = build_clock()
        try:
            r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               stdin=subprocess.DEVNULL, timeout=JUDGE_BUILD_S + 60)
        except subprocess.TimeoutExpired:
            raise BoxError(f"building the judge's program for {sha[:12]} did not end within {JUDGE_BUILD_S + 60} "
                           f"seconds and docker was stopped; its container may still be running: `docker ps` shows "
                           f"it") from None
        # timeout ends the build with 124, or 137 when it had to kill it; either before the limit is the build's own
        if r.returncode in (124, 137) and build_clock() - started >= JUDGE_BUILD_S:
            killed = " and was killed" if r.returncode == 137 else ""
            raise BoxError(f"building the judge's program for {sha[:12]} in {image} did not end within "
                           f"{JUDGE_BUILD_S} seconds{killed} (exit {r.returncode})")
        if r.returncode != 0:
            last = "\n  ".join((r.stdout or "").strip().splitlines()[-10:]) or "no output"
            raise BoxError(f"building the judge's program for {sha[:12]} in {image} failed (exit {r.returncode}); "
                           f"its last lines:\n  {last}")
        what = entries_differ(tmp, ("guard", "build.json"))  # the container has exited; the host trusts no entry
        if what:
            raise BoxError(f"the build of the judge's program for {sha[:12]} left {tmp} not as the host takes it: "
                           f"{what}; it must hold guard and build.json, each a regular file and not a link")
        try:
            facts = json.loads(read_regular(os.path.join(tmp, "build.json")).decode("utf-8"))
        except (OSError, ValueError) as exc:
            raise BoxError(f"the judge's program for {sha[:12]} gave no readable build.json: {exc}") from None
        if not isinstance(facts, dict) or not isinstance(facts.get("source"), str):
            raise BoxError(f"the judge's program for {sha[:12]} answered `build` without a source in one JSON object "
                           f"(build.json: {json.dumps(facts)[:200]})")
        try:
            want = source_digest(os.path.join(judge, "tools", "rs"))
        except OSError as exc:
            raise BoxError(f"cannot compute the source digest of the judge {sha[:12]}: {exc}") from None
        if facts["source"] != want:
            raise BoxError(f"the judge's program for {sha[:12]} reports the source digest {facts['source']}, the "
                           f"judge's tools/rs has {want}; look at tools/rs/build.sh of the judge")
        try:
            line = f"{file_sha256(os.path.join(tmp, 'guard'))}  guard\n"
            fd = os.open(os.path.join(tmp, "guard.sha256"), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o644)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(line)
        except OSError as exc:
            raise BoxError(f"cannot record the sha256 of the judge's program for {sha[:12]} in {tmp}: {exc}") from None
        try:
            os.rename(tmp, folder)
        except OSError:
            if not os.path.isdir(folder):  # another start built the same SHA at the same time: take that one
                raise BoxError(f"cannot move the judge's program for {sha[:12]} to {folder}") from None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)  # our own temporary folder, gone after the rename or a failure


def managed_settings(judge: str) -> dict:
    """The judge's hooks as managed settings, the only hooks that run in the box; fails closed on a hook that does
    not resolve to the judge."""
    with open(os.path.join(judge, ".claude", "settings.json"), encoding="utf-8") as fh:
        project = json.load(fh)
    hooks = json.loads(json.dumps(project.get("hooks") or {}).replace(json.dumps(PROJECT_DIR_FORM)[1:-1], "/judge"))
    commands = [h.get("command", "") for groups in hooks.values() for group in groups for h in group.get("hooks", [])]
    if not commands or any("/judge/" not in c or "CLAUDE_PROJECT_DIR" in c for c in commands):
        raise BoxError("the judge's .claude/settings.json has a hook that does not resolve to the judge")
    return {"_about": "Generated by tools/box/box.py from the judge's .claude/settings.json at the box's start.",
            "allowManagedHooksOnly": True, "hooks": hooks, "permissions": project.get("permissions") or {},
            "cleanupPeriodDays": TRANSCRIPT_DAYS, "model": MODEL}


def mounts(root: str, name: str, judge: str, managed: str, program: str) -> list:
    """[(host source, container target, read-only)]: the only mounts a box gets. judge is <root>/judge/<SHA>;
    program is the folder judge_program returned and checked, which nothing in the box uses before step 3.7."""
    box = os.path.join(root, "boxes", name)
    return [(os.path.join(box, "clone"), "/work", False),
            (os.path.join(root, "claude-home"), "/box-home", False),
            (judge, "/judge", True),
            (managed, "/etc/claude-code/managed-settings.json", True),
            (token_folder(root, name), TOKEN_MOUNT, True),
            (program, JUDGE_BIN_MOUNT, True)]


def token_folder(root: str, name: str) -> str:
    """The host folder that holds box name's GitHub token; the box mounts the folder, so a rename shows inside."""
    return os.path.join(root, "boxes", name, "github")


def docker_argv(image: str, name: str, seat: str, judge_sha: str, mount_list: list, command: list,
                identity: tuple, tty: bool = False) -> list:
    """identity is (name, address) of the App's bot; the entrypoint makes it the box's git identity."""
    argv = ["docker", "run", "--rm", "--init", "--name", f"agent-box-{name}", "--hostname", f"box-{name}",
            "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW", "--security-opt", "no-new-privileges"]
    argv += ["-it"] if tty else ["-i"]
    for key, value in (("BOX_NAME", name), ("BOX_SEAT", seat), ("BOX_IMAGE", image.split(":", 1)[1]),
                       ("BOX_JUDGE", judge_sha), ("BOX_HOST_HOME", os.path.expanduser("~")),
                       ("CLAUDE_CONFIG_DIR", "/box-home"), ("KZ_TELEMETRY_DIR", "/box-home/telemetry"),
                       ("BOX_GIT_NAME", identity[0]), ("BOX_GIT_EMAIL", identity[1])):
        argv += ["-e", f"{key}={value}"]
    for var in TOKEN_ENV.values():
        argv += ["-e", var]  # by name: the value comes from the docker process's environment
    for src, dst, ro in mount_list:
        argv += ["--mount", f"type=bind,src={src},dst={dst}{',readonly' if ro else ''}"]
    return argv + [image] + command


def check_mounts(mount_list: list) -> None:
    """No mount of the owner's home folder itself, of a folder holding his credentials, or of a Docker socket."""
    home = os.path.realpath(os.path.expanduser("~"))
    for src, _, _ in mount_list:
        real = os.path.realpath(src)
        if real == home or real.endswith(".sock") or "docker.sock" in real:
            raise BoxError(f"refused mount {src}")
        for secret in (".ssh", ".claude", ".config/gh", ".aws", ".kube", ".docker", ".gnupg"):
            path = os.path.join(home, secret)
            if real == path or real.startswith(path + os.sep):
                raise BoxError(f"refused mount {src}: it is under {path}")


# At every start, so a clone made by an older wrapper gets it too (item #85); a clone without the hook is left alone.
HOOKS_PATH = "if [ -f /work/.githooks/commit-msg ]; then git -C /work config core.hooksPath .githooks; fi"


def set_hooks_path(image: str, clone: str, name: str) -> None:
    """core.hooksPath in the box's clone, set by git inside a throwaway container as clone_facts reads it: no
    network, no token and no entrypoint, so no firewall start spends a fetch of GitHub's ranges on it."""
    argv = ["docker", "run", "--rm", "--network", "none", "--user", "1000:1000", "--entrypoint", "sh",
            "--security-opt", "no-new-privileges", "--mount", f"type=bind,src={clone},dst=/work",
            image, "-c", HOOKS_PATH]
    r = subprocess.run(argv, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise BoxError(f"setting core.hooksPath in the clone of box {name} failed (exit {r.returncode})")


def prepare(name: str, seat: str) -> tuple:
    """Gate, folders, judge, managed settings, image, tokens and the App's identity for box name; (image, judge SHA,
    mounts, env, identity, feed). The feed renews the box's GitHub token until its stop(), which the caller owes."""
    if not NAME.fullmatch(name):
        raise BoxError(f"not a box name: {name!r} (lower-case letters, digits and dashes, at most 40)")
    if not NAME.fullmatch(seat):
        raise BoxError(f"not a seat: {seat!r}")
    probe_gate(read_pins())
    root = box_root()
    slug = repo_slug(git("remote", "get-url", "origin"))
    identity_tool = app_token()
    identity = bot_identity(identity_tool)
    env = token_env()
    image = clean_image()
    judge_sha, judge = take_judge(root)
    program = judge_program(image, root, judge_sha, judge)
    box = os.path.join(root, "boxes", name)
    for folder in (os.path.join(box, "clone"), os.path.join(box, "results"), os.path.join(root, "claude-home")):
        os.makedirs(folder, exist_ok=True)
    managed = os.path.join(box, "managed-settings.json")
    with open(managed + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(managed_settings(judge), fh, indent=2)
    os.replace(managed + ".tmp", managed)
    mount_list = mounts(root, name, judge, managed, program)
    check_mounts(mount_list)
    feed = TokenFeed(token_folder(root, name), app_minter(identity_tool), app_revoker(identity_tool),
                     os.path.join(box, "token.log"))
    feed.start()
    try:
        clone = os.path.join(box, "clone")
        if not os.path.isdir(os.path.join(clone, ".git")):
            if os.listdir(clone):
                raise BoxError(f"{clone} is not empty and not a clone; look at it, nothing is deleted")
            r = subprocess.run(docker_argv(image, name, seat, judge_sha, mount_list,
                                           ["git", "clone", "--quiet", f"https://github.com/{slug}.git", "/work"],
                                           identity),
                               env=env, stdin=subprocess.DEVNULL)
            if r.returncode != 0:
                raise BoxError(f"the clone inside the box failed (exit {r.returncode}); the log of the App's token "
                               f"is {feed.log_path}")
        own_or_refuse(clone_facts(image, clone)["boundary"], f"the clone of box {name}")
        set_hooks_path(image, clone, name)
    except BaseException:
        feed.stop()
        raise
    return image, judge_sha, mount_list, env, identity, feed


# The CLI's JSON goes to the container's stdout, which the host captures into a folder no container sees.
HEADLESS = ["claude", "-p", "--dangerously-skip-permissions", "--model", MODEL, "--output-format", "json"]


def write_new(path: str, data: dict) -> None:
    """Create path with data; never follows a link and never replaces a file."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")


def run(name: str, seat: str, brief=None, out=None) -> int:
    out = out or sys.stdout
    if brief is None and not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise BoxError("a terminal session needs a terminal; without one, give --brief FILE")
    if brief is not None and not os.path.isfile(brief):
        raise BoxError(f"no brief at {brief}")
    image, judge_sha, mount_list, env, identity, feed = prepare(name, seat)
    try:
        return session(name, seat, brief, out, image, judge_sha, mount_list, env, identity)
    finally:
        feed.stop()


def session(name: str, seat: str, brief, out, image: str, judge_sha: str, mount_list: list, env: dict,
            identity: tuple) -> int:
    """The container of run(), while the feed keeps its token fresh."""
    clone = mount_list[0][0]
    if brief is None:
        argv = docker_argv(image, name, seat, judge_sha, mount_list,
                           ["claude", "--dangerously-skip-permissions", "--model", MODEL], identity, tty=True)
        return subprocess.run(argv, env=env).returncode
    started = _dt.datetime.now(_dt.timezone.utc)
    results = os.path.join(box_root(), "boxes", name, "results", started.strftime("%Y%m%dT%H%M%SZ"))
    os.makedirs(results)
    with open(brief, "rb") as fh:
        brief_bytes = fh.read()
    brief_copy = os.path.join(results, "brief.md")
    with open(brief_copy, "wb") as fh:
        fh.write(brief_bytes)
    before = clone_facts(image, clone)
    argv = docker_argv(image, name, seat, judge_sha, mount_list, HEADLESS, identity)  # the brief goes in on stdin
    with open(brief_copy, "rb") as stdin, open(os.path.join(results, "out.json"), "wb") as stdout, \
            open(os.path.join(results, "stderr.txt"), "wb") as stderr:
        code = subprocess.run(argv, env=env, stdin=stdin, stdout=stdout, stderr=stderr).returncode
    try:
        with open(os.path.join(results, "out.json"), encoding="utf-8") as fh:
            cli = json.loads(fh.read().strip().splitlines()[-1])
    except (OSError, ValueError, IndexError):
        cli = None
    try:
        after = clone_facts(image, clone)
    except BoxError as exc:
        after = {"head": None, "branch": None, "error": str(exc)}
    record = {"schema": "agent-box-result/1", "name": name, "seat": seat, "image": image, "judge": judge_sha,
              "model": MODEL, "brief_sha256": hashlib.sha256(brief_bytes).hexdigest(),
              "started": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
              "ended": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "exit": code,
              "head_before": before["head"], "head_after": after.get("head"), "branch_after": after.get("branch"),
              "result": ({k: cli.get(k) for k in ("subtype", "is_error", "total_cost_usd", "num_turns", "session_id",
                                                  "result")} if isinstance(cli, dict) else None),
              "_about": "result comes from inside the box: the session's word, not evidence against it"}
    path = os.path.join(results, "result.json")
    write_new(path, record)
    out.write(f"box: result {path}\n")
    ok = code == 0 and isinstance(cli, dict) and not cli.get("is_error")
    return 0 if ok else 1


def doctor(out=None) -> int:
    """Start a box with no tokens and run doctor.py inside, on a fresh clone of HEAD."""
    out = out or sys.stdout
    image = clean_image()
    sha = image.split(":", 1)[1]
    kit = os.path.join(box_root(), "doctor", sha)
    if not os.path.isdir(kit):
        os.makedirs(os.path.dirname(kit), exist_ok=True)
        git("clone", "--quiet", "--no-hardlinks", REPO, kit, cwd=os.path.dirname(kit))
        git("checkout", "--quiet", "--detach", sha, cwd=kit)
    check_mounts([(kit, "/kit", False)])
    argv = ["docker", "run", "--rm", "--init", "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW",
            "--security-opt", "no-new-privileges", "-e", "BOX_NAME=doctor", "-e", "BOX_SEAT=doctor",
            "-e", f"BOX_IMAGE={sha}", "-e", f"BOX_JUDGE={sha}", "-e", f"BOX_HOST_HOME={os.path.expanduser('~')}",
            "--mount", f"type=bind,src={kit},dst=/kit", image,
            "python3", "/usr/local/share/agent-box/doctor.py", "--kit", "/kit"]
    out.write(f"box: doctor on {image}, kit at {kit}\n")
    out.flush()
    return subprocess.run(argv, stdin=subprocess.DEVNULL).returncode


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(prog="box", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="verb", required=True)
    sub.add_parser("build")
    p_run = sub.add_parser("run")
    p_run.add_argument("name")
    p_run.add_argument("--brief")
    p_run.add_argument("--seat", help="defaults to the box name")
    sub.add_parser("doctor")
    ns = ap.parse_args(argv)
    try:
        if ns.verb == "build":
            tag = image_tag()
            build(tag)
            print(f"box: built {tag}")
            return 0
        if ns.verb == "run":
            return run(ns.name, ns.seat or ns.name, ns.brief)
        return doctor()
    except BoxError as exc:
        sys.stderr.write(f"box: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
