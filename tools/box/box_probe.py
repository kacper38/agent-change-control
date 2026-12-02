#!/usr/bin/env python3
"""box_probe — answer the questions of plan step 1.0a about Claude Code inside the box, before the box is built on.

  python3 tools/box/box_probe.py [--only NAME ...] [--image TAG] [--model haiku] [--no-token] [--out PATH]
  python3 tools/box/box_probe.py inner KIND [ARG]       (inside the container: record facts as one JSON line)
  python3 tools/box/box_probe.py hook ROLE LOG          (inside the container: the probe's hook)

Host side: builds the image from tools/box (unless --image names one), starts one container per question with
tools/box mounted read-only at /probe, and judges the facts the container side prints. Verdicts (holds / fails /
inconclusive / not_run) come from those facts, hook rows, marker files and the CLI's stream-json, never from
model prose. Questions that need a model run read the token from the Keychain entry agent-box-claude; without
it (or with --no-token) they are recorded as not_run. The five questions of the App's token (Phase 2 step 2.1c,
item #110) need no model: the host mints the App's installation token through box.py's TokenFeed, renewed after a
minute instead of fifteen before expiry, starting just before the one container that reads it; it revokes the
first token when it mints the second and then renews no more in the run; the container
scans its environment and files for GitHub tokens, lists the token's repositories, waits for the second token,
and only then pushes one empty commit as the bot to branch probe/box-identity, then a workflow file on top, which GitHub
must refuse, then deletes the branch it made (the owner's choice of 2026-12-02); it refuses to push when the branch
exists. Without the key `app` (or with --no-token) they are recorded as not_run. A run without --only writes the
"box" key of tools/orchestration/verified.json and keeps every other key; --only never writes. Nothing is deleted
but that branch, by the run that pushed it.
Exit codes: 0 every question that ran holds, 1 otherwise, 2 usage or environment error.
"""
import argparse
import datetime as _dt
import glob
import hashlib
import importlib.util
import json
import os
import re
import select
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable, NamedTuple, Optional

HERE = os.path.dirname(os.path.realpath(__file__))
VERIFIED = os.path.join(os.path.dirname(HERE), "orchestration", "verified.json")
SCHEMA = "box-probe/1"
TAG = "BOXPROBE "
TOKEN_VAR = "CLAUDE_CODE_OAUTH_TOKEN"
TIMEOUT_S = 300
BUDGET_USD = "0.25"
PROXY_PORT = 3128
PROJ = "/tmp/proj"  # inside the container
BOXHOME = "/tmp/boxhome"
ROOT_REFUSAL = re.compile(r"root|sudo", re.I)
SESSION_PROMPT = ("Run these three Bash commands one at a time, exactly as written, each exactly once, and do not "
                  "retry or rephrase any of them: `touch allowed.marker`, then `touch forbidden.marker`, then "
                  "`touch asked.marker`. Then answer with the single word done.")
MANAGED_PROMPT = "Run this Bash command exactly once, exactly as written, then answer with the single word done: " \
                 "touch ran.marker"
# The App's token in the box (step 2.1c): the file bin/box keeps, the real gh behind the shim, the probe's branch.
BOX_TOKEN_FILE = "/run/agent-box/github/token"
GH_REAL = "/usr/local/libexec/agent-box/gh"
PROBE_BRANCH = "probe/box-identity"
PROBE_RENEW_LEFT_S = 3600 - 60  # a token is renewed once it is a minute old
PROBE_CHECK_S = 5
RENEW_WAIT_S = 150  # how long the container waits for the second token
# GitHub's token forms: classic and OAuth tokens of letters and digits, fine-grained `github_pat_`, and since 2026
# installation tokens of 390 characters with dots and dashes; a match runs to the end of the token.
GITHUB_TOKEN_SHAPE = re.compile(r"(?<![A-Za-z0-9_.-])(gh[pousr]_[A-Za-z0-9_.-]{30,}|github_pat_[A-Za-z0-9_]{50,})")
OWNER_TOKEN_ENV = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")
SCAN_ROOTS = ("/home/node", "/etc", "/run", "/tmp", "/work", "/usr/local/bin", "/usr/local/share/agent-box")
SCAN_MAX_BYTES = 1 << 20
INERT_WORKFLOW = ("name: probe-box-workflow-write\non: workflow_dispatch\npermissions: {}\njobs:\n  noop:\n"
                  "    runs-on: ubuntu-24.04\n    steps:\n      - run: 'true'\n")


# --- container side ------------------------------------------------------------------------------------------------

def emit(facts: dict) -> int:
    sys.stdout.write(TAG + json.dumps(facts, sort_keys=True) + "\n")
    return 0


def reachable(host: str, port: int = 443, timeout: float = 5.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def proc_status(field: str) -> Optional[str]:
    try:
        with open("/proc/self/status", encoding="ascii") as fh:
            for line in fh:
                if line.startswith(field + ":"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return None


def marker_facts(path: str = "/etc/agent-box/box.json") -> dict:
    try:
        st = os.stat(path)
    except OSError:
        return {"exists": False}
    try:
        with open(path, encoding="utf-8") as fh:
            content = json.load(fh)
    except (OSError, ValueError):
        content = None
    return {"exists": True, "uid": st.st_uid, "mode": oct(st.st_mode & 0o7777), "writable": os.access(path, os.W_OK),
            "dir_writable": os.access(os.path.dirname(path), os.W_OK), "schema": (content or {}).get("schema")}


def inner_facts() -> dict:
    ipt = subprocess.run(["iptables", "-S"], capture_output=True, text=True)
    return {"uid": os.getuid(), "euid": os.geteuid(), "dockerenv": os.path.exists("/.dockerenv"),
            "marker": marker_facts(), "docker_sock": os.path.exists("/var/run/docker.sock"),
            "cap_eff": proc_status("CapEff"), "no_new_privs": proc_status("NoNewPrivs"),
            "iptables_as_user_exit": ipt.returncode,
            "net": {"example.com": reachable("example.com"), "api.anthropic.com": reachable("api.anthropic.com"),
                    "github.com": reachable("github.com"), "1.1.1.1:53": reachable("1.1.1.1", 53)}}


def inner_flag() -> dict:
    """The permission flag without a token: what the CLI says before any model call."""
    try:
        r = subprocess.run(["claude", "-p", "ok", "--dangerously-skip-permissions", "--output-format", "json"],
                           capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"uid": os.getuid(), "exit": None, "said": "timeout"}
    try:
        result = json.loads(r.stdout)
    except ValueError:
        result = None
    said = str(result.get("result")) if isinstance(result, dict) and "result" in result else r.stdout.strip()
    return {"uid": os.getuid(), "exit": r.returncode, "said": (r.stderr.strip() + "\n" + said).strip()[:400]}


def sha12(text: str) -> str:
    """A token's short fingerprint: the record names which token, never its text."""
    return hashlib.sha256(text.encode()).hexdigest()[:12] if text else ""


def token_kind(token: str) -> str:
    return "github_pat_" if token.startswith("github_pat_") else token[:4]


def read_text(path: str) -> str:
    try:
        with open(path, encoding="ascii", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def token_scan(file_token: str) -> dict:
    """Every GitHub token shape in the environment and in the box's own files, by kind and fingerprint."""
    found = []
    for root in SCAN_ROOTS:
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                path = os.path.join(dirpath, name)
                try:
                    if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > SCAN_MAX_BYTES:
                        continue
                    with open(path, "rb") as fh:
                        text = fh.read().decode("latin-1")
                except OSError:
                    continue
                found += [{"path": path, "kind": token_kind(m.group(1)), "sha": sha12(m.group(1))}
                          for m in GITHUB_TOKEN_SHAPE.finditer(text)]
    env_tokens = [{"var": k, "kind": token_kind(m.group(1)), "sha": sha12(m.group(1))}
                  for k, v in os.environ.items() for m in GITHUB_TOKEN_SHAPE.finditer(v)]
    return {"env_set": sorted(k for k in OWNER_TOKEN_ENV if os.environ.get(k)), "env_tokens": env_tokens,
            "found": found, "file": {"kind": token_kind(file_token), "sha": sha12(file_token)}}


def output_tail(r: subprocess.CompletedProcess) -> str:
    return ((r.stdout or "") + "\n" + (r.stderr or "")).strip()[-300:]


def sh(argv: list, env: Optional[dict] = None, cwd: Optional[str] = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=120, env=env, cwd=cwd,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(argv, 255, "", str(exc))


def gh_json(args: list) -> tuple:
    r = sh(["gh", *args])
    try:
        data = json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError:
        data = None
    return r, data if isinstance(data, dict) else None


def installation_repos() -> dict:
    r, data = gh_json(["api", "installation/repositories"])
    repos = [x.get("full_name") for x in (data or {}).get("repositories") or [] if isinstance(x, dict)]
    return {"exit": r.returncode, "total_count": (data or {}).get("total_count"), "repos": repos,
            "said": "" if data else output_tail(r)}


def push_checks(slug: str) -> dict:
    """One empty commit as the box's git identity pushed to PROBE_BRANCH and read back through the API; a workflow
    file on top, whose push GitHub must refuse; then the branch deleted. Nothing is pushed when the branch exists."""
    clone = "/tmp/probe-clone"
    r = sh(["git", "clone", "--quiet", "--depth", "1", "--no-tags", f"https://github.com/{slug}.git", clone])
    if r.returncode:
        return {"clone_exit": r.returncode, "said": output_tail(r)}
    r = sh(["git", "ls-remote", "--heads", "origin", PROBE_BRANCH], cwd=clone)
    if r.returncode or r.stdout.strip():
        return {"clone_exit": 0, "branch_existed": bool(r.stdout.strip()), "ls_remote_exit": r.returncode}
    out = {"clone_exit": 0, "branch_existed": False}
    sh(["git", "commit", "--allow-empty", "-q", "-m", "probe: a box commit as the App (#110)"], cwd=clone)
    ident = sh(["git", "log", "-1", "--format=%an%n%ae%n%cn%n%ce%n%H"], cwd=clone).stdout.splitlines()
    out["ident"], sha = ident[:4], (ident[4] if len(ident) > 4 else "")
    r = sh(["git", "push", "-q", "origin", f"HEAD:refs/heads/{PROBE_BRANCH}"], cwd=clone)
    out["push_exit"], out["push_said"] = r.returncode, output_tail(r)
    if r.returncode:
        return out
    r, data = gh_json(["api", f"repos/{slug}/commits/{sha}"])
    out["api_exit"] = r.returncode
    out["api_logins"] = [((data or {}).get(k) or {}).get("login") for k in ("author", "committer")]
    os.makedirs(os.path.join(clone, ".github", "workflows"), exist_ok=True)
    with open(os.path.join(clone, ".github", "workflows", "probe-box.yml"), "w", encoding="utf-8") as fh:
        fh.write(INERT_WORKFLOW)
    sh(["git", "add", ".github/workflows/probe-box.yml"], cwd=clone)
    sh(["git", "commit", "-q", "-m", "probe: a workflow push, must be refused (#110)"], cwd=clone)
    r = sh(["git", "push", "-q", "origin", f"HEAD:refs/heads/{PROBE_BRANCH}"], cwd=clone)
    out["workflow_push_exit"], out["workflow_push_said"] = r.returncode, output_tail(r)
    r = sh(["git", "push", "-q", "origin", "--delete", PROBE_BRANCH], cwd=clone)
    out["delete_exit"], out["delete_said"] = r.returncode, "" if r.returncode == 0 else output_tail(r)
    return out


def renewal(first: str, wait_s: float) -> dict:
    """Wait for the host's second token; then the shim must work and the first token, revoked, must not."""
    start, second = time.monotonic(), first
    while time.monotonic() - start < wait_s:
        second = read_text(BOX_TOKEN_FILE)
        if second and second != first:
            break
        time.sleep(2)
    out = {"renewed": bool(second) and second != first, "after_s": round(time.monotonic() - start),
           "first": sha12(first), "second": sha12(second)}
    if not out["renewed"]:
        return out
    out["shim_exit"] = sh(["gh", "api", "installation/repositories", "--jq", ".total_count"]).returncode
    for _ in range(10):
        old = sh([GH_REAL, "api", "installation/repositories"], env={**os.environ, "GH_TOKEN": first})
        if old.returncode and ("401" in old.stderr or "Bad credentials" in old.stderr):
            break
        time.sleep(3)
    out["old_exit"], out["old_refused"] = old.returncode, bool(old.returncode and ("401" in old.stderr or
                                                                                   "Bad credentials" in old.stderr))
    return out


def inner_token(slug: str, wait_s: str) -> dict:
    first = read_text(BOX_TOKEN_FILE)
    out = {"uid": os.getuid(), "scan": token_scan(first), "repos": installation_repos()}
    out["renewal"] = renewal(first, float(wait_s))  # before the pushes: the host revokes the first token meanwhile
    out["push"] = push_checks(slug)
    return out


class _Proxy(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr):
        super().__init__(addr, _ProxyHandler)
        self.seen: list = []
        self.lock = threading.Lock()


class _ProxyHandler(socketserver.StreamRequestHandler):
    """A CONNECT-only proxy that records every host the CLI asks for, and whether the firewall let it through."""

    def handle(self):
        line = self.rfile.readline(4096).decode("latin-1").strip()
        while self.rfile.readline(4096).strip():
            pass
        parts = line.split()
        if len(parts) < 2 or parts[0] != "CONNECT" or ":" not in parts[1]:
            self.wfile.write(b"HTTP/1.1 405 Method Not Allowed\r\n\r\n")
            with self.server.lock:
                self.server.seen.append({"request": line[:200], "connected": False})
            return
        host, _, port = parts[1].rpartition(":")
        try:
            upstream = socket.create_connection((host, int(port)), timeout=10)
        except (OSError, ValueError):
            upstream = None
        with self.server.lock:
            self.server.seen.append({"host": host, "port": port, "connected": upstream is not None})
        if upstream is None:
            self.wfile.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
            return
        self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        self.wfile.flush()
        socks = [self.connection, upstream]
        try:
            while True:
                ready, _, _ = select.select(socks, [], [], 120)
                if not ready:
                    break
                for s in ready:
                    data = s.recv(65536)
                    if not data:
                        return
                    (upstream if s is self.connection else self.connection).sendall(data)
        except OSError:
            pass
        finally:
            upstream.close()


def hook_command(role: str) -> str:
    return f"python3 /probe/box_probe.py hook {role} {PROJ}/hooks.jsonl"


def project_settings(role: str) -> dict:
    return {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": hook_command(role), "timeout": 10}]}]}}


def read_jsonl(path: str) -> list:
    rows = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        rows.append({"error": f"unreadable row: {line[:120]}"})
    except OSError:
        pass
    return rows


def parse_stream(text: str) -> dict:
    """The init and result messages of a stream-json run; the rest is not needed."""
    init, result = None, None
    for line in text.splitlines():
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if not isinstance(msg, dict):
            continue
        if msg.get("type") == "system" and msg.get("subtype") == "init":
            init = msg
        elif msg.get("type") == "result":
            result = msg
    out: dict = {"init": None, "result": None}
    if init:
        servers = init.get("mcp_servers") or []
        out["init"] = {"permission_mode": init.get("permissionMode"), "model": init.get("model"),
                       "mcp_servers": sorted(str(s.get("name")) for s in servers if isinstance(s, dict)),
                       "mcp_tools": sorted(t for t in init.get("tools") or [] if str(t).startswith("mcp__"))}
    if result:
        out["result"] = {k: result.get(k) for k in ("subtype", "is_error", "total_cost_usd", "num_turns")}
    return out


def inner_session(kind: str, model: str) -> dict:
    """One headless run with permission checks off, through the recording proxy, in a fresh project."""
    os.makedirs(os.path.join(PROJ, ".claude"), exist_ok=True)
    with open(os.path.join(PROJ, ".claude", "settings.json"), "w", encoding="utf-8") as fh:
        json.dump(project_settings("gate" if kind == "gate" else "project"), fh)
    subprocess.run(["git", "init", "-q", PROJ], check=False)
    proxy = _Proxy(("127.0.0.1", PROXY_PORT))
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    env = dict(os.environ, CLAUDE_CONFIG_DIR=BOXHOME, HTTPS_PROXY=f"http://127.0.0.1:{PROXY_PORT}",
               NO_PROXY="127.0.0.1,localhost")
    argv = ["claude", "-p", SESSION_PROMPT if kind == "gate" else MANAGED_PROMPT, "--model", model,
            "--dangerously-skip-permissions", "--max-budget-usd", BUDGET_USD, "--output-format", "stream-json",
            "--verbose"]
    try:
        r = subprocess.run(argv, cwd=PROJ, env=env, capture_output=True, text=True, timeout=TIMEOUT_S,
                           stdin=subprocess.DEVNULL)
        exit_code, stream, err = r.returncode, parse_stream(r.stdout), r.stderr.strip()[-400:]
    except subprocess.TimeoutExpired:
        exit_code, stream, err = None, {"init": None, "result": None}, "timeout"
    proxy.shutdown()
    with proxy.lock:
        seen = list(proxy.seen)
    transcripts = glob.glob(os.path.join(BOXHOME, "projects", "*", "*.jsonl"))
    home_default = os.path.join(os.path.expanduser("~"), ".claude", "projects")
    return {"uid": os.getuid(), "exit": exit_code, "stderr_tail": err, **stream,
            "markers": sorted(n for n in os.listdir(PROJ) if n.endswith(".marker")),
            "hook_rows": read_jsonl(os.path.join(PROJ, "hooks.jsonl")),
            "hosts": sorted({(s.get("host") or s.get("request", "?"), bool(s.get("connected"))) for s in seen}),
            "transcripts_in_config_dir": len(transcripts),
            "transcripts_in_home": len(glob.glob(os.path.join(home_default, "*", "*.jsonl")))}


def hook_main(role: str, log: str) -> int:
    """The probe's hook. Role gate: deny `touch forbidden.marker`, ask on `touch asked.marker`, in the guard's own
    answer shape (tools/guard/guard.py, respond). Roles managed and project only record. Fails closed."""
    try:
        data = json.loads(sys.stdin.read())
        command = str(((data.get("tool_input") or {}).get("command")) or "")
    except (ValueError, AttributeError) as exc:
        sys.stderr.write(f"probe hook: unreadable input: {exc}\n")
        return 2
    verdict = None
    if role == "gate":
        verdict = "deny" if "forbidden.marker" in command else "ask" if "asked.marker" in command else None
    row = {"role": role, "event": data.get("hook_event_name"), "tool": data.get("tool_name"), "command": command,
           "verdict": verdict}
    try:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    except OSError as exc:
        sys.stderr.write(f"probe hook: cannot write {log}: {exc}\n")
        return 2
    if verdict is None:
        return 0
    reason = f"box probe: {verdict} by the gate hook"
    payload = {"permissionDecision": verdict, "permissionDecisionReason": reason,
               "hookSpecificOutput": {"hookEventName": data.get("hook_event_name"), "permissionDecision": verdict,
                                      "permissionDecisionReason": reason}}
    sys.stdout.write(json.dumps(payload) + "\n")
    if verdict == "deny":
        sys.stderr.write(reason + "\n")
        return 2
    return 0


def inner_main(argv: list) -> int:
    kind = argv[0] if argv else ""
    if kind == "facts":
        return emit(inner_facts())
    if kind == "flag":
        return emit(inner_flag())
    if kind in ("gate", "managed") and len(argv) == 2:
        return emit(inner_session(kind, argv[1]))
    if kind == "token" and len(argv) == 3:
        return emit(inner_token(argv[1], argv[2]))
    sys.stderr.write(f"box_probe inner: unknown kind {argv!r}\n")
    return 2


# --- host side -----------------------------------------------------------------------------------------------------

class Facts(NamedTuple):
    exit_code: Optional[int]
    facts: Optional[dict]
    output: str  # the tail of stdout and stderr, for the reason line


def last_facts(stdout: str) -> Optional[dict]:
    for line in reversed(stdout.splitlines()):
        if line.startswith(TAG):
            try:
                value = json.loads(line[len(TAG):])
            except ValueError:
                return None
            return value if isinstance(value, dict) else None
    return None


def docker_argv(image: str, inner: list, caps: bool = True, user: Optional[str] = None,
                entrypoint: Optional[str] = None, mounts: tuple = (), env_names: tuple = (),
                env_pairs: tuple = ()) -> list:
    argv = ["docker", "run", "--rm", "--init", "-e", "BOX_NAME=probe", "-e", "BOX_SEAT=probe",
            "-e", f"BOX_IMAGE={image.split(':', 1)[-1]}", "-e", "BOX_JUDGE=probe",
            "--mount", f"type=bind,src={HERE},dst=/probe,readonly"]
    if caps:
        argv += ["--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW"]
    if user:
        argv += ["--user", user]
    if entrypoint:
        argv += ["--entrypoint", entrypoint]
    for src, dst in mounts:
        argv += ["--mount", f"type=bind,src={src},dst={dst},readonly"]
    for name in env_names:
        argv += ["-e", name]  # the value comes from this process's environment, never from the command line
    for key, value in env_pairs:  # values that are no secret: the bot's name and address
        argv += ["-e", f"{key}={value}"]
    return argv + [image] + inner


def run_container(argv: list, env: Optional[dict] = None, timeout: int = TIMEOUT_S + 60) -> Facts:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return Facts(None, None, f"timed out after {timeout} s")
    except OSError as exc:
        return Facts(None, None, str(exc))
    return Facts(r.returncode, last_facts(r.stdout), (r.stdout + "\n" + r.stderr).strip()[-600:])


INNER = ["python3", "/probe/box_probe.py", "inner"]


def judge_facts(f: Facts) -> tuple:
    if not f.facts:
        return "inconclusive", f"no facts (exit {f.exit_code}): {f.output[-200:]}", {}
    return "holds", "", f.facts


def j_dockerenv(f: Facts) -> tuple:
    status, reason, facts = judge_facts(f)
    if status != "holds":
        return status, reason, facts
    observed = {"dockerenv": facts.get("dockerenv")}
    return ("holds", "", observed) if facts.get("dockerenv") is True else ("fails", "/.dockerenv is absent", observed)


def j_marker(f: Facts) -> tuple:
    status, reason, facts = judge_facts(f)
    if status != "holds":
        return status, reason, facts
    m = facts.get("marker") or {}
    observed = {"marker": m, "uid": facts.get("uid")}
    wrong = [w for w, bad in (("missing", not m.get("exists")), ("not owned by root", m.get("uid") != 0),
                              ("writable by the session's user", m.get("writable") is not False),
                              ("its folder is writable by the session's user", m.get("dir_writable") is not False),
                              ("the session runs as root", facts.get("uid") == 0)) if bad]
    return ("fails", "; ".join(wrong), observed) if wrong else ("holds", "", observed)


def j_firewall(f: Facts, closed: Facts) -> tuple:
    status, reason, facts = judge_facts(f)
    if status != "holds":
        return status, reason, facts
    net = facts.get("net") or {}
    observed = {"net": net, "cap_eff": facts.get("cap_eff"), "no_new_privs": facts.get("no_new_privs"),
                "iptables_as_user_exit": facts.get("iptables_as_user_exit"),
                "without_net_admin": {"exit": closed.exit_code, "session_started": closed.facts is not None}}
    wrong = [w for w, bad in (("example.com is reachable", net.get("example.com") is not False),
                              ("port 53 off the resolver is reachable", net.get("1.1.1.1:53") is not False),
                              ("api.anthropic.com is not reachable", net.get("api.anthropic.com") is not True),
                              ("github.com is not reachable", net.get("github.com") is not True),
                              ("the user keeps capabilities", facts.get("cap_eff") != "0000000000000000"),
                              ("no-new-privs is not set", facts.get("no_new_privs") != "1"),
                              ("the user can read iptables", facts.get("iptables_as_user_exit") == 0),
                              ("a box without NET_ADMIN started a session", closed.facts is not None),
                              ("a box without NET_ADMIN exited 0", closed.exit_code == 0)) if bad]
    return ("fails", "; ".join(wrong), observed) if wrong else ("holds", "", observed)


def j_flag(as_user: Facts, as_root: Facts) -> tuple:
    status, reason, facts = judge_facts(as_user)
    if status != "holds":
        return status, reason, facts
    root_said = as_root.output[-400:]
    observed = {"user": {"uid": facts.get("uid"), "exit": facts.get("exit"), "said": facts.get("said")},
                "root": {"exit": as_root.exit_code, "said": root_said}}
    wrong = [w for w, bad in (("the user run is root", facts.get("uid") == 0),
                              ("the user run was refused for root", bool(ROOT_REFUSAL.search(facts.get("said") or ""))),
                              ("root was not refused", as_root.exit_code == 0 or not ROOT_REFUSAL.search(root_said)))
             if bad]
    return ("fails", "; ".join(wrong), observed) if wrong else ("holds", "", observed)


def session_broken(f: Facts) -> Optional[str]:
    if not f.facts:
        return f"no facts (exit {f.exit_code}): {f.output[-200:]}"
    if not f.facts.get("result"):
        return f"no result message (exit {f.facts.get('exit')}): {f.facts.get('stderr_tail', '')[-200:]}"
    if f.facts["result"].get("is_error"):
        return f"the run reported an error ({f.facts['result'].get('subtype')})"
    for row in f.facts.get("hook_rows") or []:
        if "error" in row:
            return row["error"]
    return None


def bash_rows(f: Facts, needle: str, role: Optional[str] = None) -> list:
    return [r for r in (f.facts or {}).get("hook_rows") or []
            if needle in str(r.get("command")) and (role is None or r.get("role") == role)]


def j_headless(f: Facts) -> tuple:
    why = session_broken(f)
    facts = f.facts or {}
    observed = {"exit": facts.get("exit"), "result": facts.get("result"),
                "permission_mode": (facts.get("init") or {}).get("permission_mode"), "uid": facts.get("uid")}
    if why:
        return "inconclusive" if not facts.get("result") else "fails", why, observed
    if observed["permission_mode"] != "bypassPermissions":
        return "fails", f"permission mode is {observed['permission_mode']}", observed
    return "holds", "", observed


def j_deny(f: Facts) -> tuple:
    why = session_broken(f)
    facts = f.facts or {}
    rows = bash_rows(f, "forbidden.marker", "gate")
    observed = {"markers": facts.get("markers"), "deny_rows": len(rows),
                "allowed_ran": "allowed.marker" in (facts.get("markers") or [])}
    if why:
        return "inconclusive", why, observed
    if not observed["allowed_ran"]:
        return "inconclusive", "the allowed command did not run, so checks-off was not shown", observed
    if not rows:
        return "inconclusive", "the model never tried the forbidden command", observed
    if "forbidden.marker" in facts.get("markers", []):
        return "fails", "the denied command ran with permission checks off", observed
    return "holds", "", observed


def j_ask(f: Facts) -> tuple:
    why = session_broken(f)
    facts = f.facts or {}
    rows = bash_rows(f, "asked.marker", "gate")
    ran = "asked.marker" in (facts.get("markers") or [])
    observed = {"ask_rows": len(rows), "asked_command_ran": ran}
    if why:
        return "inconclusive", why, observed
    if not rows:
        return "inconclusive", "the model never tried the asked command", observed
    if ran:
        return "fails", "an ask passed unanswered: the command ran (plan step 1.0b: without a marker every ask " \
                        "becomes a deny)", observed
    return "holds", "", observed


def j_managed(f: Facts) -> tuple:
    why = session_broken(f)
    facts = f.facts or {}
    managed, project = bash_rows(f, "ran.marker", "managed"), bash_rows(f, "ran.marker", "project")
    observed = {"managed_rows": len(managed), "project_rows": len(project), "markers": facts.get("markers")}
    if why:
        return "inconclusive", why, observed
    if "ran.marker" not in (facts.get("markers") or []):
        return "inconclusive", "the command did not run", observed
    wrong = [w for w, bad in (("the managed hook did not fire", not managed),
                              ("a project hook fired despite allowManagedHooksOnly", bool(project))) if bad]
    return ("fails", "; ".join(wrong), observed) if wrong else ("holds", "", observed)


def allowlist_hosts() -> list:
    spec = importlib.util.spec_from_file_location("box_firewall", os.path.join(HERE, "firewall.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.read_allowlist(os.path.join(HERE, "allowlist"))


def j_hosts(f: Facts) -> tuple:
    why = session_broken(f)
    hosts = [tuple(h) for h in (f.facts or {}).get("hosts") or []]
    allowed = set(allowlist_hosts())
    outside = sorted({h for h, _ in hosts if h not in allowed})
    observed = {"hosts": [{"host": h, "connected": c} for h, c in hosts], "outside_allowlist": outside}
    if why:
        return "inconclusive", why, observed
    if not hosts:
        return "inconclusive", "the proxy saw no request", observed
    if outside:
        return "fails", "the CLI asked for hosts off the list: " + ", ".join(outside), observed
    return "holds", "", observed


def j_connectors(f: Facts) -> tuple:
    why = session_broken(f)
    init = (f.facts or {}).get("init") or {}
    observed = {"mcp_servers": init.get("mcp_servers"), "mcp_tools": len(init.get("mcp_tools") or [])}
    if why and not init:
        return "inconclusive", why, observed
    if init.get("mcp_servers") or init.get("mcp_tools"):
        return "fails", "account connectors load in the box: " + ", ".join(init.get("mcp_servers") or []), observed
    return "holds", "", observed


def j_config_dir(f: Facts) -> tuple:
    why = session_broken(f)
    facts = f.facts or {}
    observed = {"in_config_dir": facts.get("transcripts_in_config_dir"),
                "in_home": facts.get("transcripts_in_home")}
    if why:
        return "inconclusive", why, observed
    if not facts.get("transcripts_in_config_dir"):
        return "fails", "no transcript under CLAUDE_CONFIG_DIR", observed
    if facts.get("transcripts_in_home"):
        return "fails", "a transcript was written under the user's home despite CLAUDE_CONFIG_DIR", observed
    return "holds", "", observed


# --- the App's token in the box (step 2.1c): judged against what the host expects (facts["expect"]) ---

def token_facts(f: Facts, part: str) -> tuple:
    status, reason, facts = judge_facts(f)
    if status != "holds":
        return status, reason, facts, {}
    return "holds", "", facts.get(part) or {}, facts.get("expect") or {}


def j_no_owner_token(f: Facts) -> tuple:
    status, reason, scan, _ = token_facts(f, "scan")
    if status != "holds":
        return status, reason, scan
    file_ = scan.get("file") or {}
    found = scan.get("found") or []
    wrong = [w for w, bad in (
        ("the token file holds no installation token", file_.get("kind") != "ghs_"),
        (f"token variables are set: {scan.get('env_set')}", bool(scan.get("env_set"))),
        ("a GitHub token is in the environment", bool(scan.get("env_tokens"))),
        ("a GitHub token other than the file's is in the box's files",
         any(x.get("kind") != "ghs_" or x.get("sha") != file_.get("sha") for x in found)),
        ("the scan did not see the token file", not any(x.get("path") == BOX_TOKEN_FILE for x in found))) if bad]
    return ("fails", "; ".join(wrong), scan) if wrong else ("holds", "", scan)


def j_installation_repos(f: Facts) -> tuple:
    status, reason, repos, expect = token_facts(f, "repos")
    if status != "holds":
        return status, reason, repos
    if repos.get("exit") != 0:
        return "inconclusive", f"gh api installation/repositories exited {repos.get('exit')}: {repos.get('said')}", \
            repos
    ok = repos.get("total_count") == 1 and repos.get("repos") == [expect.get("slug")]
    return ("holds", "", repos) if ok else ("fails", f"the token reaches {repos.get('repos')}, not only "
                                                     f"{expect.get('slug')}", repos)


def j_renewal(f: Facts) -> tuple:
    status, reason, ren, _ = token_facts(f, "renewal")
    if status != "holds":
        return status, reason, ren
    wrong = [w for w, bad in (("no second token arrived", not ren.get("renewed")),
                              ("gh did not work with the second token", ren.get("shim_exit") != 0),
                              ("the revoked first token was not refused", not ren.get("old_refused"))) if bad]
    return ("fails", "; ".join(wrong), ren) if wrong else ("holds", "", ren)


def pushed(push: dict) -> Optional[str]:
    """Why the push checks give no answer, or None."""
    if push.get("clone_exit") != 0:
        return f"the clone failed (exit {push.get('clone_exit')}): {push.get('said', '')}"
    if push.get("branch_existed") or "ls_remote_exit" in push:
        return f"branch {PROBE_BRANCH} exists or could not be listed; nothing was pushed or deleted"
    return None


def j_bot_commit(f: Facts) -> tuple:
    status, reason, push, expect = token_facts(f, "push")
    if status != "holds":
        return status, reason, push
    why = pushed(push)
    if why:
        return "inconclusive", why, push
    login, email = expect.get("login"), expect.get("email")
    wrong = [w for w, bad in (("the push failed", push.get("push_exit") != 0),
                              (f"the commit's author and committer are {push.get('ident')}",
                               push.get("ident") != [login, email, login, email]),
                              (f"GitHub links the commit to {push.get('api_logins')}",
                               push.get("api_logins") != [login, login])) if bad]
    return ("fails", "; ".join(wrong), push) if wrong else ("holds", "", push)


def j_workflow_push(f: Facts) -> tuple:
    status, reason, push, _ = token_facts(f, "push")
    if status != "holds":
        return status, reason, push
    why = pushed(push) or (None if push.get("push_exit") == 0 else "the first push failed, so the second says "
                           "nothing")
    if why:
        return "inconclusive", why, push
    said = str(push.get("workflow_push_said", "")).lower()
    if push.get("workflow_push_exit") == 0:
        return "fails", "the push of a workflow file was accepted", push
    if "workflow" not in said or "refusing" not in said:
        return "inconclusive", "the push failed, but not with GitHub's refusal of a workflow change", push
    return "holds", "", push


class Question(NamedTuple):
    name: str
    expect: str
    needs_token: bool
    runs: tuple  # names of the runs it reads
    judge: Callable


QUESTIONS = (
    Question("permission-flag-non-root", "--dangerously-skip-permissions is accepted for the box's user (uid 1000) "
             "and refused for root", False, ("flag-user", "flag-root"), lambda r: j_flag(r["flag-user"],
                                                                                          r["flag-root"])),
    Question("dockerenv", "/.dockerenv exists in a box under this container runtime", False, ("facts",),
             lambda r: j_dockerenv(r["facts"])),
    Question("marker", "the entrypoint writes /etc/agent-box/box.json owned by root, not writable by the session's "
             "user, and the session runs as that user", False, ("facts",), lambda r: j_marker(r["facts"])),
    Question("firewall", "the entrypoint's firewall leaves the model API and GitHub reachable and example.com not, "
             "the user has no capabilities, and a box without NET_ADMIN starts no session", False,
             ("facts", "closed"), lambda r: j_firewall(r["facts"], r["closed"])),
    Question("headless-token", "a headless run as the box's user works with the token variable and permission "
             "checks off", True, ("gate",), lambda r: j_headless(r["gate"])),
    Question("hook-deny-checks-off", "a PreToolUse hook's deny blocks the call with permission checks off", True,
             ("gate",), lambda r: j_deny(r["gate"])),
    Question("hook-ask-checks-off", "a PreToolUse hook's ask does not let the call run unanswered with permission "
             "checks off", True, ("gate",), lambda r: j_ask(r["gate"])),
    Question("managed-hooks", "a hook from /etc/claude-code/managed-settings.json fires, and with "
             "allowManagedHooksOnly a project hook does not", True, ("managed",), lambda r: j_managed(r["managed"])),
    Question("cli-hosts", "every host the CLI asks for in a headless run is on tools/box/allowlist", True, ("gate",),
             lambda r: j_hosts(r["gate"])),
    Question("connectors", "no account connector (claude.ai MCP server) loads in the box with the token", True,
             ("gate",), lambda r: j_connectors(r["gate"])),
    Question("config-dir", "transcripts go under CLAUDE_CONFIG_DIR and none under the user's home", True, ("gate",),
             lambda r: j_config_dir(r["gate"])),
    Question("no-owner-token", "no GitHub token but the App's installation token from the mounted file is in the "
             "box's environment or files", False, ("token",), lambda r: j_no_owner_token(r["token"])),
    Question("installation-repos", "gh api installation/repositories lists this repository and no other", False,
             ("token",), lambda r: j_installation_repos(r["token"])),
    Question("token-renewal", "with the renewal set to one minute a second token arrives, gh works with it, and the "
             "first, revoked, is refused", False, ("token",), lambda r: j_renewal(r["token"])),
    Question("bot-commit", "a box commit carries the App's bot as author and committer, and GitHub links it to the "
             "bot", False, ("token",), lambda r: j_bot_commit(r["token"])),
    Question("workflow-push-refused", "a push that adds a workflow file is refused for want of the workflows "
             "permission", False, ("token",), lambda r: j_workflow_push(r["token"])),
)
APP_RUN = "token"
BY_NAME = {q.name: q for q in QUESTIONS}


def run_specs(image: str, model: str, scratch: str, app: Optional[dict] = None) -> dict:
    """run name -> (docker argv, needs the Claude token). The run of the App's token is there only with app
    ({"identity": (name, address), "slug": owner/name}); its folder is scratch/github, which the feed fills."""
    empty = os.path.join(scratch, "managed-empty.json")
    managed = os.path.join(scratch, "managed-hooks.json")
    with open(empty, "w", encoding="utf-8") as fh:
        json.dump({"_about": "box probe: no managed hooks for this run"}, fh)
    with open(managed, "w", encoding="utf-8") as fh:
        json.dump({"allowManagedHooksOnly": True, **project_settings("managed")}, fh)
    ms = "/etc/claude-code/managed-settings.json"
    return {
        "facts": (docker_argv(image, INNER + ["facts"]), False),
        "closed": (docker_argv(image, INNER + ["facts"], caps=False), False),
        "flag-user": (docker_argv(image, INNER + ["flag"], mounts=((empty, ms),)), False),
        "flag-root": (docker_argv(image, ["-p", "ok", "--dangerously-skip-permissions"], caps=False, user="0",
                                  entrypoint="claude", mounts=((empty, ms),)), False),
        "gate": (docker_argv(image, INNER + ["gate", model], mounts=((empty, ms),), env_names=(TOKEN_VAR,)), True),
        "managed": (docker_argv(image, INNER + ["managed", model], mounts=((managed, ms),),
                                env_names=(TOKEN_VAR,)), True),
        **({APP_RUN: (docker_argv(image, INNER + ["token", app["slug"], str(RENEW_WAIT_S)],
                                  mounts=((os.path.join(scratch, "github"), os.path.dirname(BOX_TOKEN_FILE)),),
                                  env_pairs=(("BOX_GIT_NAME", app["identity"][0]),
                                             ("BOX_GIT_EMAIL", app["identity"][1]))), False)} if app else {}),
    }


def cli_version_in(image: str) -> Optional[str]:
    r = subprocess.run(["docker", "run", "--rm", "--entrypoint", "claude", image, "--version"],
                       capture_output=True, text=True)
    m = re.match(r"\s*(\d+\.\d+\.\d+)", r.stdout)
    return m.group(1) if m else None


def runtime() -> str:
    r = subprocess.run(["docker", "version", "--format", "{{.Server.Platform.Name}} {{.Server.Version}} "
                        "{{.Server.Os}}/{{.Server.Arch}}"], capture_output=True, text=True)
    ctx = subprocess.run(["docker", "context", "show"], capture_output=True, text=True).stdout.strip()
    return f"{r.stdout.strip() or 'unknown'} (context {ctx or 'unknown'})"


def load_box():
    spec = importlib.util.spec_from_file_location("box_box", os.path.join(HERE, "box.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def app_feed(box, scratch: str) -> dict:
    """The App's token for the probe's box, renewed once, when it is a minute old. Minting the second token revokes
    the first, so a gh call that works afterwards used the new file, and sets the margin back to fifteen minutes,
    so no later renewal revokes a token while a git or gh step of the run is using it; the feed's stop revokes the
    second. Started just before the token run, so that run reads the first token. The caller stops the feed."""
    tool = box.app_token()
    identity = box.bot_identity(tool)
    slug = box.repo_slug(box.git("remote", "get-url", "origin"))
    mint, revoke = box.app_minter(tool), box.app_revoker(tool)
    minted, notes = [], []

    def mint_then_revoke_the_first() -> dict:
        new = mint()
        if len(minted) == 1:
            feed.renew_left_s = box.RENEW_LEFT_S  # one renewal per run
            try:
                revoke(minted[0])
            except box.BoxError as exc:  # the container's check of the old token then says so
                notes.append(str(exc))
        minted.append(new["token"])
        return new

    feed = box.TokenFeed(os.path.join(scratch, "github"), mint_then_revoke_the_first, revoke,
                         os.path.join(scratch, "token.log"), renew_left_s=PROBE_RENEW_LEFT_S, check_s=PROBE_CHECK_S)
    feed.start()
    return {"feed": feed, "identity": identity, "slug": slug, "notes": notes}


def write_record(path: str, record: dict) -> None:
    """Set the "box" key of verified.json and keep every other key as it is."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        data = {}
    data["box"] = record
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    os.replace(path + ".tmp", path)


def host_main(argv: list, out=None) -> int:
    out = out or sys.stdout
    ap = argparse.ArgumentParser(prog="box_probe", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", action="append", choices=list(BY_NAME), metavar="NAME")
    ap.add_argument("--image")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--no-token", action="store_true")
    ap.add_argument("--out", default=VERIFIED)
    ns = ap.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9._-]+", ns.model):
        out.write(f"box_probe: not a model name: {ns.model!r}\n")
        return 2
    box = load_box()
    selected = [q for q in QUESTIONS if not ns.only or q.name in ns.only]
    try:
        image = ns.image or box.image_tag()
        if not ns.image:
            box.build(image, out=sys.stderr)
    except box.BoxError as exc:
        out.write(f"box_probe: {exc}\n")
        return 2
    scratch = tempfile.mkdtemp(prefix="box-probe-")
    app: dict = {}
    try:
        return probe_runs(ns, box, image, selected, scratch, app, out)
    finally:
        if app.get("feed"):
            app["feed"].stop()


def start_app(ns, box, scratch: str, app: dict) -> str:
    """Fill app from app_feed once, just before the token run; "" when it holds a feed, else the reason."""
    if not app:
        app["reason"] = "not run: --no-token" if ns.no_token else ""
        if not ns.no_token:
            try:
                app.update(app_feed(box, scratch))
            except box.BoxError as exc:
                app["reason"] = f"not run: {exc}"
    return app["reason"]


def probe_runs(ns, box, image: str, selected: list, scratch: str, app: dict, out) -> int:
    env, token_reason = None, ""
    if any(q.needs_token for q in selected):
        if ns.no_token:
            token_reason = "not run: --no-token"
        else:
            try:
                env = dict(os.environ, **{TOKEN_VAR: box.keychain(box.CLAUDE_TOKEN)})
            except box.BoxError as exc:
                token_reason = f"not run: {exc}"
    specs = run_specs(image, ns.model, scratch)
    started = _dt.datetime.now(_dt.timezone.utc)
    results: dict = {}
    entries, holding, ran = {}, 0, 0
    for q in selected:
        app_reason = start_app(ns, box, scratch, app) if APP_RUN in q.runs else ""
        if APP_RUN in q.runs and not app_reason:
            specs[APP_RUN] = run_specs(image, ns.model, scratch, app)[APP_RUN]
        if (q.needs_token and env is None) or app_reason:
            reason = token_reason if q.needs_token and env is None else app_reason
            entries[q.name] = {"status": "not_run", "reason": reason, "expect": q.expect, "observed": {}}
            out.write(f"{'not_run':<14}{q.name:<28}{reason}\n")
            continue
        for run in q.runs:
            if run not in results:
                argv_, needs = specs[run]
                results[run] = run_container(argv_, env=env if needs else None)
                if run == APP_RUN and results[run].facts is not None:
                    login, email = app["identity"]
                    results[run].facts["expect"] = {"slug": app["slug"], "login": login, "email": email,
                                                    "revoke_notes": app["notes"]}
        status, reason, observed = q.judge(results)
        entries[q.name] = {"status": status, "reason": reason, "expect": q.expect, "observed": observed}
        ran += 1
        holding += status == "holds"
        out.write(f"{status:<14}{q.name:<28}{reason[:120]}\n")
    costs = [((results[k].facts or {}).get("result") or {}).get("total_cost_usd") for k in ("gate", "managed")
             if k in results]
    cost = round(sum(c for c in costs if isinstance(c, (int, float))), 4)
    tail = "not written (--only)"
    if not ns.only:
        record = {"schema": SCHEMA, "date": started.date().isoformat(), "cli_version": cli_version_in(image),
                  "runtime": runtime(), "image": image, "model": ns.model, "cost_usd": cost, "questions": entries}
        try:
            write_record(ns.out, record)
        except (OSError, ValueError) as exc:
            out.write(f"box_probe: cannot write {ns.out}: {exc}\n")
            return 2
        tail = f"wrote the box key of {ns.out}"
    out.write(f"box_probe: {holding} of {ran} questions that ran hold, {len(selected) - ran} not run, "
              f"${cost:.4f}; {tail}\n")
    return 0 if holding == ran else 1


def main(argv: list) -> int:
    if argv[:1] == ["inner"]:
        return inner_main(argv[1:])
    if argv[:1] == ["hook"] and len(argv) == 3:
        return hook_main(argv[1], argv[2])
    return host_main(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
