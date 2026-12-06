#!/usr/bin/env python3
"""secret-scan — secrets in the lines a range of commits adds (plan rev 4, row 4.6; item #146).

The patterns are the egress screen's table `SECRET_RES` (tools/egress/egress_screen.py), imported and not copied,
and the kit's canary: `acc-canary-` and 32 lower-case hexadecimal digits, a shape no provider issues. One narrowing,
the calibration's, for `openai-anthropic-key` only: no finding where a letter or a digit stands directly before the
match (`risk-assessment-...` holds `sk-` inside a word), unless it ends an escape written as text (`\\n`, `\\r`, `\\t`
as two characters, a backslash-u and four hexadecimal digits, a backslash-x and two) or a percent sign and two
hexadecimal digits (`%20`, `%3D`). There is no allow list. A finding is one line: commit, path, line, pattern
and the match's shape (each lower-case letter as `a`, each capital as `A`, each digit as `0`, other characters as
they are), one line for each place. The value, a part of it or a hash of it is never printed: the job's log is public.

  secret_scan.py range A..B   each commit of A..B, its message and the lines it adds; for a merge, the lines its tree
                              adds to git's own merge of its two parents (`--remerge-diff`); an octopus merge's own
                              lines are not read: the rest is, its findings are printed, then a line for the octopus,
                              and the exit is 2. Then the lines the range adds as a whole (the merge base of A and B
                              to B), for
                              a value no commit's read found in that path. One line per finding on stdout, a summary
                              on stderr; exit 0 clean, 1 on a finding, 2 when the range or a part of it (an
                              octopus merge's own lines) cannot be read; 2 wins over 1, so read the findings
                              from stdout, not from the exit code alone
  secret_scan.py ci           the range of the CI event, from EVENT, PR_BASE, PR_HEAD, PUSH_BEFORE and PUSH_AFTER:
                              pull_request reads PR_BASE..PR_HEAD, push reads PUSH_BEFORE..PUSH_AFTER; any other
                              event, a missing value or one that is not 40 hexadecimal digits (or is forty zeros)
                              exits 2
  secret_scan.py plant PATH   write one line with a fresh canary to the new file PATH; refuses a path that exists
  secret_scan.py forge        read back the forge's secret scanning and push protection (`gh api repos/{owner}/{repo}`):
                              exit 0 when both are enabled; a FAIL (one is not) or a GAP (the token cannot see them,
                              or no answer) exits 1

Not read: history before the range, binary files (a NUL byte in an added line; counted), a value split over lines or
encoded, Terraform state.
"""
import importlib.util
import json
import os
import pathlib
import re
import secrets
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent


def _egress():
    spec = importlib.util.spec_from_file_location("egress_screen", HERE.parent / "egress" / "egress_screen.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CANARY_PREFIX = "acc-canary-"
# The one pattern the calibration narrowed (`sk-` inside a word): no letter or digit directly before the match,
# unless it ends an escape written as text (`\n`, `\r`, `\t`, a backslash-u and four hexadecimal digits, a
# backslash-x and two) or a percent code (`%20`, `%3D`).
NARROWED = "openai-anthropic-key"
_AT_A_BOUNDARY = (r"(?:(?<![^\W_])|(?<=\\[nrt])|(?<=\\u[0-9A-Fa-f]{4})|(?<=\\x[0-9A-Fa-f]{2})"
                  r"|(?<=%[0-9A-Fa-f]{2}))")


def _narrow(name: str, rx: "re.Pattern") -> "re.Pattern":
    return re.compile(_AT_A_BOUNDARY + "(?:" + rx.pattern + ")", rx.flags) if name == NARROWED else rx


PATTERNS = [(name, _narrow(name, rx)) for name, rx in _egress().SECRET_RES]
PATTERNS.append(("canary", re.compile(re.escape(CANARY_PREFIX) + "[0-9a-f]{32}")))

GIT = ["git", "--no-pager", "-c", "core.quotePath=false"]
DIFF = ["diff-tree", "-r", "-p", "-M", "-U0", "--text", "--no-color", "--no-ext-diff", "--no-textconv",
        "--no-commit-id", "--src-prefix=a/", "--dst-prefix=b/"]
_HUNK = re.compile(rb"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
HEX40 = re.compile(r"[0-9a-f]{40}")
MESSAGE = "(message)"
FORGE_KEYS = ("secret_scanning", "secret_scanning_push_protection")


class Unread(Exception):
    """The range, or a part of it, could not be read: exit 2, never 0."""


def hits(text: str) -> list:
    """[(pattern, matched text)] of a line; the matched text stays in memory and is never printed."""
    return [(name, m.group(0)) for name, rx in PATTERNS for m in rx.finditer(text)]


def shape(value: str) -> str:
    return "".join("a" if c.islower() else "A" if c.isupper() else "0" if c.isdigit() else c for c in value)


def git(*args: str) -> bytes:
    """git's standard output; started with a list of words, no shell, no pager."""
    try:
        r = subprocess.run([*GIT, *args], capture_output=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as e:
        raise Unread(f"git {args[0]} could not run ({type(e).__name__})") from e
    if r.returncode != 0:
        first = (r.stderr.decode("utf-8", errors="replace").strip().splitlines() or [""])[0]
        raise Unread(f"git {args[0]} exited {r.returncode}: {first}")
    return r.stdout


def _path(raw: bytes) -> str:
    """The path of a `+++ b/...` line, without the prefix; git quotes a name with a control character C-style."""
    raw = raw[:-1] if raw.endswith(b"\t") else raw
    if raw.startswith(b'"') and raw.endswith(b'"'):
        raw = raw[1:-1].decode("unicode_escape").encode("latin-1")
    return raw.decode("utf-8", errors="replace")[2:]


def added_lines(patch: bytes) -> tuple:
    """([(path, line number in the new file, text)], [binary paths]) of a `diff-tree -p -U0 --text` output.
    A file with a NUL byte in an added line is binary: its lines are not read."""
    files, path, n, old_left, new_left = [], None, 0, 0, 0
    for raw in patch.split(b"\n"):
        if old_left > 0 or new_left > 0:
            tag = raw[:1]
            if tag == b"\\":  # "\ No newline at end of file"
                continue
            if tag == b"+" and new_left > 0:
                files[-1][1].append((n, raw[1:]))
                n, new_left = n + 1, new_left - 1
            elif tag == b"-" and old_left > 0:
                old_left -= 1
            elif tag == b" " and old_left > 0 and new_left > 0:
                n, old_left, new_left = n + 1, old_left - 1, new_left - 1
            else:
                raise Unread("a diff line this reader cannot place")
            continue
        if raw.startswith(b"diff --git "):
            path = None
        elif raw.startswith(b"+++ "):
            path = None if raw == b"+++ /dev/null" else _path(raw[4:])
            files.append((path, []))
        elif raw.startswith(b"@@ "):
            m = _HUNK.match(raw)
            if not m or not files:
                raise Unread("a hunk this reader cannot place")
            old_left = int(m.group(1) or 1)
            n, new_left = int(m.group(2)), int(m.group(3) or 1)
    lines, binary = [], []
    for p, added in files:
        if any(b"\0" in text for _, text in added):
            binary.append(p)
            continue
        lines += [(p, ln, text.decode("utf-8", errors="replace")) for ln, text in added]
    return lines, binary


def _verify(rev: str) -> str:
    if not rev or rev.startswith("-"):
        raise Unread(f"no commit named {rev!r}")
    try:
        return git("rev-parse", "--verify", "--quiet", "--end-of-options", rev + "^{commit}").decode().strip()
    except Unread as e:
        raise Unread(f"no commit named {rev!r}") from e


def scan_range(spec: str) -> tuple:
    """(findings [(commit, path, line, pattern, value)], stats) of a range A..B; raises Unread.

    An octopus merge raises nothing: it lands in stats["octopus"], and the caller must turn that into exit 2
    (cmd_range does; every verb reads a range through it)."""
    a, sep, b = spec.partition("..")
    if not sep or b.startswith("."):
        raise Unread(f"{spec!r} is no range A..B")
    a, b = _verify(a), _verify(b)
    stats = {"commits": 0, "lines": 0, "message_lines": 0, "binary": 0, "octopus": []}
    findings = []

    def read(commit: str, lines: list, skip=frozenset()) -> None:
        for path, n, text in lines:
            findings.extend((commit, path, n, name, value) for name, value in hits(text)
                            if (path, name, value) not in skip)

    for c in git("rev-list", "--reverse", f"{a}..{b}").decode().split():
        stats["commits"] += 1
        header, _, message = git("cat-file", "commit", c).partition(b"\n\n")
        parents = sum(1 for line in header.split(b"\n") if line.startswith(b"parent "))
        message_lines = message.decode("utf-8", errors="replace").splitlines()
        stats["message_lines"] += len(message_lines)
        read(c, [(MESSAGE, i, text) for i, text in enumerate(message_lines, 1)])
        if parents > 2:  # git skips the remerge of an octopus, with a warning and exit 0: read on, exit 2 at the end
            stats["octopus"].append((c, parents))
            continue
        # a merge: the lines its tree adds to git's own merge of its two parents (conflict resolution or more)
        lines, binary = added_lines(git(*DIFF, "--remerge-diff" if parents == 2 else "--root", c))
        stats["lines"] += len(lines)
        stats["binary"] += len(binary)
        read(c, lines)
    # the net: what the range adds as a whole, for a value no commit's read found in that path
    found = {(path, name, value) for _, path, _, name, value in findings}
    base = git("merge-base", a, b).decode().strip()
    lines, binary = added_lines(git(*DIFF, base, b))
    stats["lines"] += len(lines)
    stats["binary"] += len(binary)
    read(b, lines, found)
    return findings, stats


def _printable(path: str) -> str:
    return "".join(c if c.isprintable() else "?" for c in path)


def cmd_range(spec: str, out, err) -> int:
    try:
        findings, stats = scan_range(spec)
    except Unread as e:
        err.write(f"secret-scan: {e}; the range was not read (exit 2)\n")
        return 2
    for commit, path, n, name, value in findings:
        out.write(f"{commit} {_printable(path)}:{n}: {name}: {shape(value)}\n")
    for commit, parents in stats["octopus"]:
        out.write(f"{commit} (octopus merge, {parents} parents): its own lines were not read\n")
    err.write(f"secret-scan: {len(findings)} finding(s) in {spec}: {stats['commits']} commit(s), "
              f"{stats['lines']} added line(s) and {stats['message_lines']} message line(s) read, "
              f"{stats['binary']} binary file(s) skipped\n")
    if findings:
        err.write("secret-scan: a value pushed to the forge is exposed: revoke it first, then remove it\n")
    if stats["octopus"]:
        names = " ".join(c for c, _ in stats["octopus"])
        err.write(f"secret-scan: {len(stats['octopus'])} octopus merge(s) in {spec} ({names}): their own lines were "
                  "not read, the rest of the range was; exit 2, "
                  + ("the findings above stand\n" if findings else "no finding in the lines read\n"))
        return 2
    return 1 if findings else 0


EVENTS = {"pull_request": ("PR_BASE", "PR_HEAD"), "push": ("PUSH_BEFORE", "PUSH_AFTER")}


def cmd_ci(env: dict, out, err) -> int:
    event = env.get("EVENT") or ""
    if event not in EVENTS:
        why = "EVENT is missing" if not event else f"the event {event!r} is neither pull_request nor push"
        err.write(f"secret-scan: {why}; nothing was read (exit 2)\n")
        return 2
    revs = []
    for var in EVENTS[event]:
        value = env.get(var) or ""
        why = ("is missing" if not value else "is not 40 hexadecimal digits" if not HEX40.fullmatch(value)
               else "is forty zeros (no commit)" if value == "0" * 40 else "")
        if why:
            err.write(f"secret-scan: {var} {why}; nothing was read (exit 2)\n")
            return 2
        revs.append(value)
    return cmd_range("..".join(revs), out, err)


def cmd_plant(path: str, out, err) -> int:
    value = CANARY_PREFIX + secrets.token_hex(16)
    try:
        with open(path, "x", encoding="utf-8") as fh:
            fh.write(f"a canary of the kit, planted to turn the secret scan red (it opens nothing): {value}\n")
    except FileExistsError:
        err.write(f"secret-scan: {path} exists; plant writes a new file only (exit 2)\n")
        return 2
    except OSError as e:
        err.write(f"secret-scan: cannot write {path} ({type(e).__name__}) (exit 2)\n")
        return 2
    out.write(f"secret-scan: planted a canary in {path}, shape {shape(value)}\n")
    return 0


GAP_HIDDEN = ("GAP security_and_analysis is not in the forge's answer: this token cannot see the setting; "
              "run it under the owner's login\n")


def cmd_forge(out, err) -> int:
    try:
        r = subprocess.run(["gh", "api", "repos/{owner}/{repo}"], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        out.write(f"GAP gh could not run ({type(e).__name__}): the settings were not read\n")
        return 1
    if r.returncode != 0:
        out.write(f"GAP gh exited {r.returncode}: the settings were not read\n")
        return 1
    try:
        answer = json.loads(r.stdout)
    except ValueError:
        out.write("GAP the forge's answer is no JSON: the settings were not read\n")
        return 1
    sa = answer.get("security_and_analysis") if isinstance(answer, dict) else None
    if not isinstance(sa, dict):
        out.write(GAP_HIDDEN)
        return 1
    code = 0
    for key in FORGE_KEYS:
        status = sa.get(key, {}).get("status") if isinstance(sa.get(key), dict) else None
        if status == "enabled":
            out.write(f"OK {key}: enabled\n")
        else:
            out.write(f"FAIL {key}: {status or 'missing'}\n")
            code = 1
    return code


def main(argv: list, out=None, err=None, env=None) -> int:
    out, err = out or sys.stdout, err or sys.stderr
    env = os.environ if env is None else env
    verb, args = (argv[0], argv[1:]) if argv else ("", [])
    if verb == "range" and len(args) == 1:
        return cmd_range(args[0], out, err)
    if verb == "ci" and not args:
        return cmd_ci(env, out, err)
    if verb == "plant" and len(args) == 1:
        return cmd_plant(args[0], out, err)
    if verb == "forge" and not args:
        return cmd_forge(out, err)
    if verb in ("help", "-h", "--help"):
        out.write(__doc__.strip() + "\n")
        return 0
    err.write(__doc__.strip() + "\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
