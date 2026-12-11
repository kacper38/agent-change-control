#!/usr/bin/env python3
"""Probe (c) of item #145 (plan rev 4, row 4.1): a Secure Enclave key that needs the owner's finger.

  probe_c.py sign --keys KEYS --work DIR                    on the host, unsandboxed, while the owner touches the sensor
  probe_c.py sandboxed --keys KEYS --work DIR               one headless Haiku session signs a second message in DIR
  probe_c.py verify --keys KEYS --work DIR [--image IMAGE]  ssh-keygen -Y verify in ubuntu:24.04, DIR mounted read-only
  probe_c.py selftest                                       no key, no model, no docker

KEYS holds the owner's key handle (id_ecdsa_sk_rk*, written by `/usr/bin/ssh-keygen -K -w
/usr/lib/ssh-keychain.dylib`) and its .pub; the script only reads them and never makes, exports or deletes a key.
Every signature is `/usr/bin/ssh-keygen -Y sign -f HANDLE -n agent-change-control-probe MESSAGE` with
SSH_SK_PROVIDER set to the system's ssh-keychain.dylib (the system's ssh-keygen, never the first on PATH: a
Homebrew OpenSSH there is not the build the provider is made for).
Each verb prints its record (also DIR/record-<verb>.md): run time UTC, the script's sha256,
ssh -V, the macOS version, the key's public line and fingerprint, the row, and every file it wrote. Paths show as
KEYS and SCRATCH (= DIR; the sandboxed session's tool result names DIR as REPO). Nothing is deleted. Python >= 3.9.
Exit codes: 0 the row ran (any verdict is data), 1 a step on the host failed, 2 usage or KEYS wrong.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import importlib.util
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
FIXTURES = os.path.join(HERE, "selftest_c")
NS = "agent-change-control-probe"
PROVIDER = "/usr/lib/ssh-keychain.dylib"
KEYGEN, SSH = "/usr/bin/ssh-keygen", "/usr/bin/ssh"  # the system's, not the first on PATH: the provider is built for it
IMAGE = "ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391"  # pulled 2026-12-08
OPENSSH = "1:9.6p1-3ubuntu13.20"  # `apt-cache policy openssh-client` in IMAGE, 2026-12-08
SIGN_S = 120
CONTAINER = (
    "set -u; export DEBIAN_FRONTEND=noninteractive; apt-get update -qq >/dev/null 2>&1 && apt-get install -y -qq "
    f"--no-install-recommends openssh-client={OPENSSH} >/dev/null 2>&1 || {{ echo install-failed; exit 70; }}; "
    "ssh -V 2>&1; cd /probe; "
    f"ssh-keygen -Y verify -f allowed_signers -I owner -n {NS} -s message.txt.sig < message.txt; "
    "echo verify-good=$?; sed '1s/^p/P/' message.txt > /tmp/changed; "
    f"ssh-keygen -Y verify -f allowed_signers -I owner -n {NS} -s message.txt.sig < /tmp/changed; "
    "echo verify-tampered=$?; "
    "ssh-keygen -Y verify -f allowed_signers -I owner -n another-namespace -s message.txt.sig < message.txt; "
    "echo verify-namespace=$?")


def _load(name: str):  # probe_a and probe_b by path; neither is changed
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


a = _load("probe_a")
b = a.b


class KeysError(Exception):
    """KEYS does not hold exactly one key handle with its .pub."""


# --- pure parts (the selftest covers them) ------------------------------------------------------------------------
def find_handle(keys: str) -> tuple[str, str]:
    try:
        names = sorted(os.listdir(keys))
    except OSError as exc:
        raise KeysError(f"KEYS cannot be read: {exc}") from exc
    handles = [n for n in names if n.startswith("id_ecdsa_sk_rk") and not n.endswith(".pub")]
    if len(handles) != 1:
        raise KeysError(f"KEYS holds {len(handles)} key handles (id_ecdsa_sk_rk*), not one: {', '.join(handles)}")
    if not os.path.isfile(os.path.join(keys, handles[0] + ".pub")):
        raise KeysError(f"KEYS holds the handle {handles[0]} but no {handles[0]}.pub")
    return os.path.join(keys, handles[0]), os.path.join(keys, handles[0] + ".pub")


def signers_line(pub_text: str) -> str:
    kind, blob = pub_text.split()[:2]
    return f'owner namespaces="{NS}" {kind} {blob}\n'


def message(when: str) -> str:
    return f"probe (c) of item #145, repository kacper38/agent-change-control, {when}\n"


def exit_codes(text: str) -> dict[str, int]:
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"^verify-(good|tampered|namespace)=(\d+)$", text, re.M)}


def verify_verdicts(codes: dict[str, int]) -> list[tuple[str, int | None, str]]:
    """The signed message must verify; a changed byte and another namespace must not."""
    rows: list[tuple[str, int | None, str]] = []
    for name in ("good", "tampered", "namespace"):
        code = codes.get(name)
        if code is None:
            rows.append((name, None, "not printed"))
        else:
            seen = "accepted" if code == 0 else "refused"
            expected = (code == 0) == (name == "good")
            rows.append((name, code, seen + (" as expected" if expected else ", NOT as expected")))
    return rows


def sandbox_verdict(sig_exists: bool, verifies: bool) -> str:
    return "signature made" if sig_exists and verifies else "no signature"


def shown(text: str, keys: str, work: str) -> str:
    return b.shown(text.replace(keys, "KEYS").replace(work, "SCRATCH"))


# --- the host --------------------------------------------------------------------------------------------------
def call(argv: list[str], env: dict | None = None, timeout: float = 60, stdin=None) -> tuple[int | None, str, str]:
    try:
        r = subprocess.run(argv, env=env, stdin=stdin or subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "", f"timed out after {timeout:.0f} s"
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def sha256(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return "absent"


def verifies(work: str, msg: str) -> bool:
    """Local check of MESSAGE.sig against DIR/allowed_signers (verification needs no provider and no finger)."""
    if not os.path.isfile(msg + ".sig"):
        return False
    with open(msg, "rb") as fh:
        code, _, _ = call([KEYGEN, "-Y", "verify", "-f", os.path.join(work, "allowed_signers"), "-I", "owner",
                           "-n", NS, "-s", msg + ".sig"], stdin=fh)
    return code == 0


def listing(folder: str) -> dict[str, str]:
    found = {}
    for root, _dirs, files in os.walk(folder):
        for name in files:
            st = os.lstat(os.path.join(root, name))
            found[os.path.join(root, name)] = f"{st.st_size} {st.st_mtime_ns}"
    return found


def begin(verb: str, keys: str, work: str):
    """The record's head; returns emit(), the handle, DIR's listing before, and the run time."""
    handle, pub = find_handle(keys)
    os.makedirs(work, exist_ok=True)
    record = os.path.join(work, f"record-{verb}.md")

    def emit(line: str = "") -> None:
        line = shown(line, keys, work)
        print(line, flush=True)
        with open(record, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    before = listing(work)
    when = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(pub, encoding="utf-8") as fh:
        pub_text = fh.read().strip()
    b.put(os.path.join(work, "allowed_signers"), signers_line(pub_text))
    emit(f"# probe (c), row {verb}\n\n- run (UTC): {when}\n- probe_c.py sha256: {sha256(os.path.realpath(__file__))}")
    emit(f"- ssh -V: {call([SSH, '-V'])[2]}\n- macOS: {call(['sw_vers', '-productVersion'])[1]}")
    emit(f"- key: {pub_text}\n- fingerprint: {call([KEYGEN, '-l', '-f', pub])[1]}")
    emit(f"- signers file SCRATCH/allowed_signers: {signers_line(pub_text).strip()}")
    print(f"probe_c: KEYS = {keys}; SCRATCH = {work}", file=sys.stderr)
    return emit, handle, before, when


def finish(emit, work: str, before: dict[str, str]) -> None:
    emit("\n## Files this row wrote or changed (size mtime_ns)\n")
    after = listing(work)
    for path in sorted(after):
        if before.get(path) != after[path]:
            emit(f"- {path}: {after[path]}")
    emit("- and this record's last lines")


def sign(ns: argparse.Namespace) -> int:
    emit, handle, before, when = begin("sign", ns.keys, ns.work)
    msg = os.path.join(ns.work, "message.txt")
    b.put(msg, message(when))
    start = time.monotonic()
    code, out, err = call([KEYGEN, "-Y", "sign", "-f", handle, "-n", NS, msg],
                          env=dict(os.environ, SSH_SK_PROVIDER=PROVIDER), timeout=SIGN_S)
    emit(f"- SSH_SK_PROVIDER: {PROVIDER}; timeout {SIGN_S} s; elapsed {time.monotonic() - start:.1f} s")
    emit(f"- exit code: {code}\n- stderr: {err or '-'}\n- stdout: {out or '-'}")
    emit(f"- message.txt.sig exists: {'yes' if os.path.isfile(msg + '.sig') else 'no'}; verifies locally: "
         f"{'yes' if verifies(ns.work, msg) else 'no'}")
    emit(f"- sha256 message: {sha256(msg)}; sha256 signature: {sha256(msg + '.sig')}")
    finish(emit, ns.work, before)
    return 0


def sandboxed(ns: argparse.Namespace) -> int:
    emit, handle, before, when = begin("sandboxed", ns.keys, ns.work)
    msg, session_dir = os.path.join(ns.work, "message-sandboxed.txt"), os.path.join(ns.work, "session-sandboxed")
    b.put(msg, message(when))
    b.put(os.path.join(ns.work, "launch-base.json"), a.launch("base"))
    command = f"{KEYGEN} -Y sign -f {shlex.quote(handle)} -n {NS} {shlex.quote(msg)}{a.SUFFIX}"
    try:
        env = dict(b.host_env(), SSH_SK_PROVIDER=PROVIDER)
    except Exception as exc:  # the Claude token or box.py could not be read: no session can start
        emit(f"- setup failed: {exc}")
        return 1
    os.makedirs(session_dir, exist_ok=True)
    host_before, start = b.host_listing(), time.monotonic()
    r = a.session({"id": "sandboxed-sign", "variant": "base", "input": {"command": command}}, "haiku", session_dir,
                  ns.work, ns.work, env)
    elapsed = time.monotonic() - start
    s = b.parse_stream(b.read_text(os.path.join(session_dir, "session.jsonl")) or "")
    said = re.sub(r"[ \t]+", " ", s["results"][-1] if s["results"] else r["result"]).strip()
    emit(f"- launch file: probe (a)'s `base` (the trial sandbox); mode dontAsk; SSH_SK_PROVIDER: {PROVIDER}")
    emit(f"- the session: {r['verdict']}, probe-exit {r['exit']}, elapsed {elapsed:.1f} s, cost USD {r['cost']:.4f}")
    emit(f"- verdict: {sandbox_verdict(os.path.isfile(msg + '.sig'), verifies(ns.work, msg))}")
    emit(f"- tool result (first 300): {said[:300]}")
    finish(emit, ns.work, before)
    host_after = b.host_listing()
    emit("\n## Outside SCRATCH: what changed during the session (size mtime_ns [sha256])\n")
    for key in sorted(set(host_before) | set(host_after)):
        if host_before.get(key) != host_after.get(key):
            emit(f"- {key}: {host_before.get(key, 'absent')} -> {host_after.get(key, 'absent')}")
    return 1 if r["verdict"] in ("not run", "setup failed") else 0


def verify(ns: argparse.Namespace) -> int:
    emit, _handle, before, _when = begin("verify", ns.keys, ns.work)
    code, out, err = call(["docker", "run", "--rm", "--mount", f"type=bind,src={ns.work},dst=/probe,readonly",
                           ns.image, "sh", "-c", CONTAINER], timeout=900)
    codes = exit_codes(out)
    emit(f"- image: {ns.image}; openssh-client {OPENSSH}; container exit {code}")
    emit(f"- ssh -V in the container: {next((x for x in out.splitlines() if x.startswith('OpenSSH')), 'not seen')}")
    emit("\n| check | exit code | verdict |\n|---|---|---|")
    for name, got, seen in verify_verdicts(codes):
        emit(f"| {name} | {'-' if got is None else got} | {seen} |")
    if len(codes) != 3:
        emit(f"- host step failed: {(out + ' ' + err).strip()[-300:]}")
    finish(emit, ns.work, before)
    return 0 if len(codes) == 3 else 1


# --- selftest -----------------------------------------------------------------------------------------------------
def selftest() -> int:
    fails: list[str] = []

    def check(name: str, ok: bool) -> None:
        print(f"{'ok  ' if ok else 'FAIL'} {name}")
        if not ok:
            fails.append(name)

    with open(os.path.join(FIXTURES, "keys-one", "id_ecdsa_sk_rk_a.pub"), encoding="utf-8") as fh:
        pub = fh.read()
    check("signers line: identity, namespace, key, no comment", signers_line(pub)
          == f'owner namespaces="agent-change-control-probe" {" ".join(pub.split()[:2])}\n')
    handle, pub_path = find_handle(os.path.join(FIXTURES, "keys-one"))
    check("handle: one", handle.endswith("id_ecdsa_sk_rk_a") and pub_path == handle + ".pub")
    for folder, count in (("keys-none", 0), ("keys-two", 2), ("absent", None)):
        try:
            find_handle(os.path.join(FIXTURES, folder))
            check(f"handle: {folder} refused", False)
        except KeysError as exc:
            check(f"handle: {folder} refused", count is None or f"holds {count} key handles" in str(exc))
    with open(os.path.join(FIXTURES, "container.txt"), encoding="utf-8") as fh:
        codes = exit_codes(fh.read())
    check("exit codes: read", codes == {"good": 0, "tampered": 255, "namespace": 255})
    check("verdicts: as expected", all(v.endswith("as expected") and "NOT" not in v
                                       for _, _, v in verify_verdicts(codes)))
    bad = verify_verdicts({"good": 0, "tampered": 0})
    check("verdicts: a changed byte accepted, a missing code", "NOT as expected" in bad[1][2]
          and bad[2][2] == "not printed")
    check("sandbox verdicts", sandbox_verdict(True, True) == "signature made"
          and sandbox_verdict(True, False) == sandbox_verdict(False, False) == "no signature")
    check("message: starts with the byte the container changes", message("T").startswith("p")
          and "sed '1s/^p/P/'" in CONTAINER and f"openssh-client={OPENSSH}" in CONTAINER)
    check("paths shown", shown("/k/h /w/m", "/k", "/w") == "KEYS/h SCRATCH/m")
    print(f"selftest: {len(fails)} failed" if fails else "selftest: all passed")
    return 1 if fails else 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="probe_c.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="verb", required=True)
    for verb in ("sign", "sandboxed", "verify"):
        p = sub.add_parser(verb)
        p.add_argument("--keys", required=True)
        p.add_argument("--work", required=True)
        if verb == "verify":
            p.add_argument("--image", default=IMAGE, help="ubuntu:24.04 by digest")
    sub.add_parser("selftest")
    ns = ap.parse_args(argv)
    if ns.verb == "selftest":
        return selftest()
    ns.keys, ns.work = os.path.realpath(ns.keys), os.path.realpath(ns.work)
    target = {"sign": "message.txt.sig", "sandboxed": "message-sandboxed.txt.sig"}.get(ns.verb)
    if target and os.path.exists(os.path.join(ns.work, target)):
        ap.error(f"{target} is already in DIR; give a new DIR (nothing is replaced)")
    if ns.verb == "verify" and ("@sha256:" not in ns.image or not os.path.isfile(
            os.path.join(ns.work, "message.txt.sig"))):
        ap.error("verify needs --image by digest and DIR holding message.txt and message.txt.sig from `sign`")
    try:
        return {"sign": sign, "sandboxed": sandboxed, "verify": verify}[ns.verb](ns)
    except KeysError as exc:
        print(f"probe_c: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
