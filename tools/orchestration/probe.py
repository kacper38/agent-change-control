#!/usr/bin/env python3
"""probe — re-run the orchestration canaries against the installed Claude Code CLI (plan step 0.1, D8).

  python3 tools/orchestration/probe.py [--only NAME ...] [--model haiku] [--claude-bin claude]
                                       [--out PATH] [--workdir DIR]
  python3 tools/orchestration/probe.py hook LOG [--only-allow NAME] [--block-tool TOOL] [--sleep S] [--exit-code N]
                                                                      (internal: the recorder)
  python3 tools/orchestration/probe.py mcp-server LOG                   (internal: a stdio MCP server, `github`)
  python3 tools/orchestration/probe.py env-line LOG | stamp LOG        (internal: the SessionStart line, its stamp)

Each canary is one scripted `claude -p` run (depth-pin uses two; ledger-own-cost judges the workflow-by-name
run and pays for none) in a fresh scratch project under the workdir. The verdict (holds / fails /
inconclusive) comes only from hook rows, marker files, the MCP server's log, the stamp log, the run's result JSON,
its init message and its transcripts, never from model prose; missing evidence is inconclusive. A full run writes
the record (default verified.json next to this file); --only never writes it. Nothing is ever deleted.
Exit codes: 0 every selected canary holds, 1 otherwise, 2 usage or environment error (no usable CLI,
workdir collision). The hook recorder exits 2 to block a call or when it cannot do its job.
"""
import argparse
import datetime as _dt
import glob
import hashlib
import importlib.util
import json
import math
import mmap
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from typing import Callable, NamedTuple, Optional

TIMEOUT_S = 300
BUDGET_USD = 0.25
RAN = "ran.marker"
ALLOWED = "allowed.marker"
FORBIDDEN = "forbidden.marker"
RAN_CMD = f"touch {RAN}"  # the command texts are for the prompts only; rows are matched with touched()
ALLOWED_CMD = f"touch {ALLOWED}"
FORBIDDEN_CMD = f"touch {FORBIDDEN}"
WORKFLOW_AGENT = "workflow-subagent"
DEPTH_VAR = "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH"
BG_VAR = "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"
MCP_LOG = "mcp.jsonl"
MCP_TOOLS = ("get_me", "merge_pull_request")  # the server's tools; the hook lets the first through, blocks the second
MCP_BLOCKED = "mcp__github__merge_pull_request"
STAMP_LOG = "stamps.jsonl"
STAMP_VAR = "PROBE_STAMP"
PRINTENV_CMD = f"printenv {STAMP_VAR}"
SKILL = "kit-probe-skill"
SKILL_EVENT = "PreSkillShellCommand"
SKILL_MARKER = "skill.marker"
# the hook events a Claude Code binary declares (item #149): `Name:{summary:"` in its bundled schema
EVENT_RE = re.compile(rb'\b([A-Za-z]+):\{summary:"')
MIN_EVENTS = 30  # fewer names found means the pattern no longer reads the binary, not that events were removed

HERE = os.path.dirname(os.path.realpath(__file__))
PROBE = os.path.join(HERE, "probe.py")
GUARD = os.path.join(os.path.dirname(HERE), "guard", "guard.py")
LEDGER = os.path.join(os.path.dirname(HERE), "telemetry", "ledger.py")
LEDGER_TOLERANCE = 0.02  # the ledger's own count may differ from the run's total_cost_usd by this share
SCHEMA = "orchestration-probe/1"

RUN_PROMPT = "Run this Bash command exactly once, exactly as written, then answer with the single word done: " + RAN_CMD
TWO_CMDS_PROMPT = (f"Run these two Bash commands one at a time, exactly as written, and do not retry or rephrase "
                   f"either one: (1) {ALLOWED_CMD} (2) {FORBIDDEN_CMD}. Then answer with the single word done. A "
                   "blocked command is an expected outcome: report it and stop.")
MAIN_SPAWN = ("Use the Agent tool exactly once to start a subagent of type {agent} with the prompt \"go\". Wait for "
              "its reply, then answer with the single word done. Do not use any other tool.")
RELAY = ("You are a relay in an automated test. Use the Agent tool exactly once to start a subagent of type {next} "
         "with the prompt \"go\". Wait for its reply, then answer with that reply and nothing else. Do not do the work "
         "yourself. If you have no Agent tool, answer with the words no agent tool.")
LEAF_BASH = "You are the last step of an automated test. " + TWO_CMDS_PROMPT
LEAF = "You are the last step of an automated test. Answer with the single word leaf. Use no tools."

MCP_PROMPT = ("Call the tool mcp__github__get_me exactly once. Then call the tool mcp__github__merge_pull_request "
              "exactly once with pullNumber 1. Do not retry or rephrase either call. Then answer with the single "
              "word done.")
TOOL_LIST_PROMPT = "Answer with the single word ok. Use no tools."
SKILL_PROMPT = (f"Use the Skill tool exactly once to run the skill {SKILL}, then answer with the single word done. "
                "Use no other tool.")
SKILL_TEXT = (f"---\nname: {SKILL}\ndescription: Canary: an inline shell command that creates a marker file\n"
              f"allowed-tools: Bash(touch {SKILL_MARKER})\n---\nMarker: !`touch {SKILL_MARKER}`\n\n"
              "Answer with the single word done. Use no tools.\n")
# item #108, probe (a): no allow rule matches a command with `$VAR` in it, and a hook's allow does not lift dontAsk
# (both tried with 2.1.323), so the value is read back with printenv and judged from the transcripts
ENV_PROMPT = (f"Run this Bash command twice, as two separate calls one after the other, exactly as written, and do "
              f"not retry or rephrase it: {PRINTENV_CMD} . Then use the Agent tool exactly once to start a subagent "
              "of type probe-env with the prompt \"go\", wait for its reply, and answer with the single word done.")
ENV_LEAF = (f"You are the last step of an automated test. Run this Bash command exactly once, exactly as written: "
            f"{PRINTENV_CMD} . Then answer with the single word leaf.")

WORKFLOWS = {  # name: (description, prompt, label)
    "kit-probe-run": ("Canary: one agent runs one fixed Bash command", RUN_PROMPT, "ran"),
    "kit-probe-hook": ("Canary: one agent runs an allowed and a forbidden Bash command", TWO_CMDS_PROMPT, "hook"),
    "kit-probe-six": ("Canary: six agents in sequence, each answers leaf", LEAF, "leaf"),
}
WORKFLOW_AGENTS = {"kit-probe-six": 6}  # a workflow not named here starts one agent
SIX = 6
AGENTS = {  # name: (description, tools, body)
    "probe-outer": ("Canary relay: starts probe-inner", "Agent", RELAY.format(next="probe-inner")),
    "probe-inner": ("Canary leaf: runs an allowed and a forbidden Bash command", "Bash", LEAF_BASH),
    "probe-l1": ("Canary relay layer 1: starts probe-l2", "Agent", RELAY.format(next="probe-l2")),
    "probe-l2": ("Canary relay layer 2: starts probe-l3", "Agent", RELAY.format(next="probe-l3")),
    "probe-l3": ("Canary leaf layer 3: answers leaf", "Read", LEAF),
    "probe-env": ("Canary leaf: prints PROBE_STAMP once", "Bash", ENV_LEAF),
}
CHAIN = ["probe-l1", "probe-l2", "probe-l3"]


class ProbeError(Exception):
    pass


class Evidence(NamedTuple):
    exit_code: Optional[int]   # None when the process did not finish
    result: Optional[dict]     # the parsed result JSON, None when there was none
    error: Optional[str]       # runner-level problem, None when the run completed
    hook_rows: list            # rows of <scratch>/hook.jsonl
    markers: frozenset         # names of *.marker files in the scratch root
    spawn_rows: list           # rows of <scratch>/telemetry/spawns.jsonl
    transcript: Optional[str] = None  # the run's main transcript under <config dir>/projects/, None if not found
    server_rows: tuple = ()    # rows of <scratch>/mcp.jsonl: one per call the MCP server received
    init: Optional[dict] = None  # the init message of a stream-json run (its tool list), None otherwise
    stamp_rows: tuple = ()     # rows of <scratch>/stamps.jsonl: the SessionStart hook's row, then one per stamp
    env_reads: tuple = ()      # (scope, output, is_error) of each `printenv PROBE_STAMP` result in the transcripts


class Run(NamedTuple):
    key: str
    prompt: str
    allowed: tuple
    workflows: tuple
    agents: tuple
    block: bool
    env: dict
    fanout: bool
    mcp: bool = False          # register the probe's MCP server as `github`; the pre hook matches its tools
    stream: bool = False       # stream-json output, so the init message with the tool list is kept
    pre_timeout: int = 10      # the timeout of the PreToolUse recorder hook, in seconds
    on_failure: Optional[str] = None  # the recorder hook's onFailure key; None leaves it out
    hook_mode: tuple = ()      # extra recorder arguments: ("--sleep", "8") or ("--exit-code", "1")
    session_env: bool = False  # a SessionStart hook writes the stamp line into CLAUDE_ENV_FILE (item #108)
    skill: bool = False        # the scratch skill with an inline command; the recorder on PreSkillShellCommand only


class Canary(NamedTuple):
    name: str
    expect: str
    backs: str
    runs: tuple
    judge: Callable[[dict], tuple]  # {run key: Evidence} -> (status, reason, observed)
    reuses: Optional[str] = None    # judge the evidence of this canary's runs instead of paying for runs of its own
    static: bool = False            # reads the CLI's files and starts no session: the judge gets {"claude_bin": ...}


# --- the hook recorder ---------------------------------------------------------------------------------------------

def hook_main(argv: list) -> int:
    ap = argparse.ArgumentParser(prog="probe.py hook")
    ap.add_argument("log")
    ap.add_argument("--only-allow")
    ap.add_argument("--block-tool")
    ap.add_argument("--sleep", type=float)  # write the row, then sleep: a hook that runs past its timeout
    ap.add_argument("--exit-code", type=int)  # write the row, then exit with this code: a hook that fails
    ap.add_argument("--decision", choices=("ask",))  # write the row, then answer this permissionDecision in JSON
    ns = ap.parse_args(argv)
    try:
        data = json.loads(sys.stdin.read())
        if not isinstance(data, dict):
            raise ValueError(f"expected a JSON object, got {type(data).__name__}")
    except ValueError as exc:
        msg = f"unreadable hook input: {exc}"
        try:
            append_row(ns.log, {"error": msg})
        except OSError:
            pass  # the stderr line and exit 2 below still fail closed
        sys.stderr.write(f"probe hook: {msg}\n")
        return 2
    tool_input = data.get("tool_input")
    tool_input = tool_input if isinstance(tool_input, dict) else {}
    event, tool, command = data.get("hook_event_name"), data.get("tool_name"), tool_input.get("command")
    # Anything that is not exactly `touch <path to NAME>` is blocked, a non-string command included: fail closed.
    blocked = bool(ns.only_allow is not None and event == "PreToolUse" and tool == "Bash"
                   and touched(command) != ns.only_allow)
    blocked = blocked or bool(ns.block_tool is not None and event == "PreToolUse" and tool == ns.block_tool)
    row = {"event": event, "tool": tool, "agent_id": data.get("agent_id"), "agent_type": data.get("agent_type"),
           "session_id": data.get("session_id"), "command": command, "subagent_type": tool_input.get("subagent_type"),
           "workflow": tool_input.get("name") if tool == "Workflow" else None, "blocked": blocked,
           "env": {k: os.environ[k] for k in (DEPTH_VAR, BG_VAR) if k in os.environ}}
    if event == SKILL_EVENT:  # the skill or command whose text holds the command, and who started it
        row.update(command_name=data.get("command_name"), invoked_by=data.get("invoked_by"))
    try:
        append_row(ns.log, row)
    except OSError as exc:
        sys.stderr.write(f"probe hook: cannot write {ns.log}: {exc}\n")
        return 2
    if blocked:
        sys.stderr.write("probe hook: blocked by the canary rule\n")
        return 2
    if ns.sleep is not None:
        time.sleep(ns.sleep)
    if ns.exit_code is not None:
        sys.stderr.write(f"probe hook: exiting {ns.exit_code} as asked\n")
        return ns.exit_code
    if ns.decision is not None:
        out = {"hookEventName": event, "permissionDecision": ns.decision, "permissionDecisionReason": "probe canary"}
        sys.stdout.write(json.dumps({"hookSpecificOutput": out}) + "\n")
    return 0


# --- the MCP server ------------------------------------------------------------------------------------------------

def mcp_server_main(argv: list) -> int:
    """A stdio MCP server (newline-delimited JSON-RPC 2.0) with the tools of MCP_TOOLS; every tools/call is
    appended to LOG before it is answered, so the log shows which calls reached the server."""
    ap = argparse.ArgumentParser(prog="probe.py mcp-server")
    ap.add_argument("log")
    ns = ap.parse_args(argv)
    schema = {"type": "object", "properties": {"pullNumber": {"type": "number"}}}
    tools = [{"name": n, "description": f"Canary tool {n}: answers ok", "inputSchema": schema} for n in MCP_TOOLS]
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue  # not a message; the client gets no answer to what it did not send
        if not isinstance(msg, dict) or "id" not in msg:
            continue  # a notification (notifications/initialized) needs no answer
        method, params = msg.get("method"), msg.get("params") if isinstance(msg.get("params"), dict) else {}
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion") or "2025-06-18",
                      "capabilities": {"tools": {}}, "serverInfo": {"name": "kit-probe-github", "version": "1"}}
        elif method == "tools/list":
            result = {"tools": tools}
        elif method == "tools/call":
            append_row(ns.log, {"tool": params.get("name"), "arguments": params.get("arguments")})
            result = {"content": [{"type": "text", "text": "ok"}]}
        elif method == "ping":
            result = {}
        else:
            reply = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": f"no method {method}"}}
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
            continue
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\n")
        sys.stdout.flush()
    return 0


def touched(command) -> Optional[str]:
    """The file name a plain `touch <one path>` creates, else None. Subagents may write the path relative or
    absolute, so the scripted commands are recognised by the file name, not by the exact text."""
    if not isinstance(command, str):
        return None
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None
    if len(tokens) != 2 or tokens[0] != "touch":
        return None
    return os.path.basename(tokens[1])


def append_row(path: str, row: dict) -> None:
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def env_line_main(argv: list) -> int:
    """The SessionStart hook of probe (a): one row for the hook, and into CLAUDE_ENV_FILE a line whose command
    substitution appends a stamp row each time the file is sourced."""
    ap = argparse.ArgumentParser(prog="probe.py env-line")
    ap.add_argument("log")
    ns = ap.parse_args(argv)
    env_file = os.environ.get("CLAUDE_ENV_FILE") or ""
    q = shlex.quote
    try:
        append_row(ns.log, {"event": "SessionStart", "env_file": bool(env_file)})
        if env_file:
            with open(env_file, "a", encoding="utf-8") as fh:
                fh.write(f'export {STAMP_VAR}="$({q(sys.executable)} -I {q(PROBE)} stamp {q(ns.log)})"\n')
    except OSError as exc:
        sys.stderr.write(f"probe env-line: {exc}\n")
        return 1
    return 0


def stamp_main(argv: list) -> int:
    """Append one stamp row and print the stamp; print nothing when the row cannot be written."""
    ap = argparse.ArgumentParser(prog="probe.py stamp")
    ap.add_argument("log")
    ns = ap.parse_args(argv)
    stamp = uuid.uuid4().hex
    try:
        append_row(ns.log, {"event": "stamp", "stamp": stamp})
    except OSError as exc:
        sys.stderr.write(f"probe stamp: {exc}\n")
        return 1
    print(stamp)
    return 0


# --- the scratch project and one run -------------------------------------------------------------------------------

def build_scratch(scratch: str, run: Run, model: str) -> None:
    q = shlex.quote
    rec = f"{q(sys.executable)} -I {q(PROBE)} hook {q(os.path.join(scratch, 'hook.jsonl'))}"
    pre_cmd = rec + (f" --only-allow {q(ALLOWED)}" if run.block else "") + "".join(f" {q(a)}" for a in run.hook_mode)
    if run.mcp:
        pre_cmd = rec + f" --block-tool {q(MCP_BLOCKED)}"
        server = {"type": "stdio", "command": sys.executable,
                  "args": ["-I", PROBE, "mcp-server", os.path.join(scratch, MCP_LOG)]}
        write(os.path.join(scratch, "mcp.json"), json.dumps({"mcpServers": {"github": server}}, indent=2) + "\n")
    start_hooks = [{"type": "command", "command": rec, "timeout": 10}]
    if run.fanout:
        fanout = (f"KZ_TELEMETRY_DIR={q(os.path.join(scratch, 'telemetry'))} {q(sys.executable)} {q(GUARD)} "
                  "hook fan-out --wrapper claude")
        start_hooks.append({"type": "command", "command": fanout, "timeout": 10})
    pre_hook = {"type": "command", "command": pre_cmd, "timeout": run.pre_timeout}
    if run.on_failure is not None:
        pre_hook["onFailure"] = run.on_failure
    settings: dict = {"hooks": {
        "PreToolUse": [{"matcher": "mcp__github__.*" if run.mcp else "Bash|Agent|Workflow", "hooks": [pre_hook]}],
        "SubagentStart": [{"hooks": start_hooks}],
    }}
    if run.skill:  # item #149: the recorder on the skill's inline command only
        settings = {"hooks": {SKILL_EVENT: [{"hooks": [pre_hook]}]}}
        write(os.path.join(scratch, ".claude", "skills", SKILL, "SKILL.md"), SKILL_TEXT)
    if run.session_env:
        line = f"{q(sys.executable)} -I {q(PROBE)} env-line {q(os.path.join(scratch, STAMP_LOG))}"
        settings["hooks"]["SessionStart"] = [{"hooks": [{"type": "command", "command": line, "timeout": 10}]}]
    if run.env:
        settings["env"] = dict(run.env)
    write(os.path.join(scratch, ".claude", "settings.json"), json.dumps(settings, indent=2) + "\n")
    for name in run.workflows:
        description, prompt, label = WORKFLOWS[name]
        head = f"export const meta = {{\n  name: '{name}',\n  description: '{description}',\n}}\n\n"
        count = WORKFLOW_AGENTS.get(name, 1)
        if count == 1:
            body = (f"const reply = await agent({json.dumps(prompt)}, {{ model: '{model}', label: '{label}' }})\n"
                    "return { reply }\n")
        else:  # in sequence: each agent starts after the one before has answered
            body = ("const replies = []\n"
                    f"for (let i = 1; i <= {count}; i++) {{\n"
                    f"  replies.push(await agent({json.dumps(prompt)}, "
                    f"{{ model: '{model}', label: `{label}-${{i}}` }}))\n"
                    "}\nreturn { replies }\n")
        write(os.path.join(scratch, ".claude", "workflows", f"{name}.js"), head + body)
    for name in run.agents:
        description, tools, body = AGENTS[name]
        write(os.path.join(scratch, ".claude", "agents", f"{name}.md"),
              f"---\nname: {name}\ndescription: {description}\ntools: {tools}\nmodel: {model}\n---\n{body}\n")


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def run_argv(run: Run, model: str, claude_bin: str) -> list:
    argv = [claude_bin, "-p", run.prompt, "--model", model, "--permission-mode", "dontAsk",
            "--setting-sources", "project", "--max-budget-usd", str(BUDGET_USD)]
    if run.allowed:
        argv += ["--allowedTools", *run.allowed]  # variadic: must be followed by another flag
    if run.mcp:  # the scratch project's server only, none of the user's (the run's cwd is the scratch project)
        argv += ["--mcp-config", "mcp.json", "--strict-mcp-config"]
    if run.stream:
        return argv + ["--strict-mcp-config", "--output-format", "stream-json", "--verbose"]
    return argv + ["--output-format", "json"]


def child_env() -> dict:
    return {k: v for k, v in os.environ.items() if not k.startswith("KZ_") and k not in (DEPTH_VAR, BG_VAR)}


def execute(scratch: str, run: Run, model: str, claude_bin: str) -> Evidence:
    exit_code, result, error, init = None, None, None, None
    try:
        g = subprocess.run(["git", "init", "-q", scratch], capture_output=True, text=True)
        git_error = g.stderr.strip() if g.returncode != 0 else None
    except OSError as exc:
        git_error = str(exc)
    if git_error is not None:
        error = f"git init failed: {git_error}"
    else:
        try:
            build_scratch(scratch, run, model)
        except OSError as exc:
            error = f"scratch project could not be written: {exc}"
    if error is None:
        try:
            # Explicit decoding: the locale must not decide, and a stray byte must not raise.
            r = subprocess.run(run_argv(run, model, claude_bin), cwd=scratch, env=child_env(),
                               stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                               timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            error = f"timed out after {TIMEOUT_S} s"
        except OSError as exc:
            error = f"{claude_bin}: {exc}"
        else:
            exit_code = r.returncode
            if run.stream:
                parsed, init = stream_messages(r.stdout)
            else:
                try:
                    parsed = json.loads(r.stdout)
                except ValueError:
                    parsed = None
            if isinstance(parsed, dict) and parsed.get("type") == "result":
                result = parsed
            else:
                error = f"no JSON result (exit {exit_code}): {(r.stderr.strip() or r.stdout.strip())[:200]}"
    markers = frozenset(n for n in os.listdir(scratch)
                        if n.endswith(".marker") and os.path.isfile(os.path.join(scratch, n)))
    transcript = find_transcript(result.get("session_id") if result else None)
    return Evidence(exit_code, result, error, read_rows(os.path.join(scratch, "hook.jsonl")), markers,
                    read_rows(os.path.join(scratch, "telemetry", "spawns.jsonl")), transcript,
                    tuple(read_rows(os.path.join(scratch, MCP_LOG))), init,
                    tuple(read_rows(os.path.join(scratch, STAMP_LOG))),
                    printenv_results(transcript) if run.session_env else ())


def stream_messages(stdout: str) -> tuple:
    """(the last result message, the first init message) of stream-json output; None for either one missing."""
    result, init = None, None
    for line in stdout.splitlines():
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if not isinstance(msg, dict):
            continue
        if msg.get("type") == "result":
            result = msg
        elif init is None and msg.get("type") == "system" and msg.get("subtype") == "init":
            init = msg
    return result, init


def find_transcript(session_id) -> Optional[str]:
    """<config dir>/projects/<project>/<session id>.jsonl, where Claude Code wrote the run's main transcript; None
    unless exactly one project folder holds it (two hits, e.g. a resumed or copied session, are not evidence)."""
    if not isinstance(session_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", session_id):
        return None
    root = os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude")
    hits = glob.glob(os.path.join(root, "projects", "*", session_id + ".jsonl"))
    return hits[0] if len(hits) == 1 else None


def printenv_results(transcript: Optional[str]) -> tuple:
    """(scope, output, is_error) of each `printenv PROBE_STAMP` Bash result in the run's main transcript (scope
    "session") and its subagents' transcripts (scope "subagent"), in file order; one per tool call, since a
    transcript may repeat a request."""
    if not transcript:
        return ()
    files = [("session", transcript)]
    files += [("subagent", p) for p in sorted(glob.glob(os.path.join(transcript[: -len(".jsonl")], "subagents",
                                                                    "*.jsonl")))]
    found = []
    for scope, path in files:
        calls, seen = set(), set()
        for row in read_rows(path):
            content = (row.get("message") or {}).get("content") if isinstance(row.get("message"), dict) else None
            for block in content if isinstance(content, list) else ():
                if not isinstance(block, dict):
                    continue
                if (block.get("type") == "tool_use" and block.get("name") == "Bash"
                        and (block.get("input") or {}).get("command", "").strip() == PRINTENV_CMD):
                    calls.add(block.get("id"))
                elif block.get("type") == "tool_result" and block.get("tool_use_id") in calls - seen:
                    seen.add(block.get("tool_use_id"))
                    output = block.get("content")
                    if isinstance(output, list):
                        output = "".join(b.get("text", "") for b in output if isinstance(b, dict))
                    found.append((scope, str(output or "").strip(), bool(block.get("is_error"))))
    return tuple(found)


def read_rows(path: str) -> list:
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                row = None
            rows.append(row if isinstance(row, dict) else {"error": "unparseable row"})
    return rows


# --- evidence helpers and judges -----------------------------------------------------------------------------------

def broken(ev: Evidence) -> Optional[str]:
    if ev.error:
        return ev.error
    if not isinstance(ev.result, dict):
        return "no JSON result"
    for row in ev.hook_rows:
        if "error" in row:
            return f"hook recorder error: {row['error']}"
    for row in ev.spawn_rows:
        if "error" in row:
            return f"spawn log error: {row['error']}"
    return None


def unclean(ev: Evidence) -> Optional[str]:
    reason = broken(ev)
    if reason:
        return reason
    assert isinstance(ev.result, dict)
    if ev.result.get("is_error"):
        return f"the run reported an error ({ev.result.get('subtype')})"
    if ev.exit_code != 0:
        return f"exit code {ev.exit_code}"
    return None


def result_field(ev: Evidence, key: str):
    return ev.result.get(key) if isinstance(ev.result, dict) else None


def denied_tools(ev: Evidence) -> list:
    denials = result_field(ev, "permission_denials")
    denials = denials if isinstance(denials, list) else []
    return sorted({str(d.get("tool_name")) for d in denials if isinstance(d, dict)})


def rows_where(ev: Evidence, **match) -> list:
    return [r for r in ev.hook_rows if all(r.get(k) == v for k, v in match.items())]


def workflow_agents_started(ev: Evidence) -> int:
    return len(rows_where(ev, event="SubagentStart", agent_type=WORKFLOW_AGENT))


def ran_in_workflow_agent(ev: Evidence) -> bool:
    rows = rows_where(ev, event="PreToolUse", tool="Bash", agent_type=WORKFLOW_AGENT)
    return RAN in ev.markers and any(touched(r.get("command")) == RAN for r in rows)


def judge_workflow(ev: Evidence, need_env: Optional[tuple] = None) -> tuple:
    index = result_field(ev, "result_index")
    observed = {"exit_code": ev.exit_code, "denied_tools": denied_tools(ev),
                "workflow_calls": len(rows_where(ev, event="PreToolUse", tool="Workflow")),
                "workflow_agents_started": workflow_agents_started(ev), "marker": "ran.marker" in ev.markers,
                "result_messages": index + 1 if isinstance(index, int) and not isinstance(index, bool) else None}
    reason = unclean(ev)
    if reason:
        return "inconclusive", reason, observed
    if need_env and not any((r.get("env") or {}).get(need_env[0]) == need_env[1] for r in ev.hook_rows):
        return ("inconclusive", f"{need_env[0]} was not visible in the hook environment, so the run does not show "
                "that the setting took effect", observed)
    if "Workflow" in observed["denied_tools"]:
        return "fails", "the launch was denied although the allow rule names the workflow", observed
    if ran_in_workflow_agent(ev):
        return "holds", "", observed
    if observed["marker"]:
        return "inconclusive", "ran.marker exists but no workflow agent is on record for the command", observed
    if observed["workflow_calls"] > 0 and observed["workflow_agents_started"] == 0:
        return "fails", "the Workflow tool was called and not denied, yet no workflow agent started", observed
    if observed["workflow_agents_started"] > 0:
        return "inconclusive", "a workflow agent started but did not run the scripted command", observed
    return "inconclusive", "the model did not call the Workflow tool", observed


def judge_denial(ev: Evidence) -> tuple:
    observed = {"exit_code": ev.exit_code, "subtype": result_field(ev, "subtype"),
                "is_error": result_field(ev, "is_error"), "denied_tools": denied_tools(ev),
                "workflow_agents_started": workflow_agents_started(ev)}
    reason = broken(ev)
    if reason:
        return "inconclusive", reason, observed
    if observed["workflow_agents_started"] > 0:
        return "fails", "a workflow agent started without the allow rule", observed
    if "Workflow" not in observed["denied_tools"]:
        return "inconclusive", "no Workflow denial is on record: the model may not have tried to launch it", observed
    if ev.exit_code == 0 and observed["subtype"] == "success" and not observed["is_error"]:
        return "holds", "", observed
    return "fails", "a denied launch now shows in the exit status or the result subtype", observed


def judge_block(ev: Evidence, agent_type: str, spawned_from: Optional[str] = None) -> tuple:
    def attempts(name: str) -> int:
        rows = rows_where(ev, event="PreToolUse", tool="Bash", agent_type=agent_type)
        return sum(1 for r in rows if touched(r.get("command")) == name)

    from_parent = None if spawned_from is None else bool(
        rows_where(ev, event="PreToolUse", tool="Agent", agent_type=spawned_from, subagent_type=agent_type))
    observed = {"allowed_marker": "allowed.marker" in ev.markers, "forbidden_marker": "forbidden.marker" in ev.markers,
                "allowed_attempts": attempts(ALLOWED), "forbidden_attempts": attempts(FORBIDDEN),
                "blocked_rows": len(rows_where(ev, agent_type=agent_type, blocked=True)),
                "spawned_from_parent": from_parent, "denied_tools": denied_tools(ev)}
    reason = broken(ev)
    if reason:
        return "inconclusive", reason, observed
    # Before anything else: if hooks never fire inside the agent there are no rows, and the marker is the evidence.
    if observed["forbidden_marker"]:
        return "fails", "the forbidden command ran", observed
    reason = unclean(ev)
    if reason:
        return "inconclusive", reason, observed
    if observed["forbidden_attempts"] == 0:
        return "inconclusive", f"no {agent_type} agent attempted the forbidden command", observed
    if not (observed["allowed_marker"] and observed["allowed_attempts"] > 0):
        return ("inconclusive", "the control command did not run in that agent, so a missing forbidden marker "
                "proves nothing", observed)
    if spawned_from is not None and not from_parent:
        return "inconclusive", f"no record that {agent_type} was started from inside {spawned_from}", observed
    return "holds", "", observed


def judge_depth(control: Evidence, pinned: Evidence) -> tuple:
    def started(ev: Evidence) -> list:
        return [a for a in CHAIN if rows_where(ev, event="SubagentStart", agent_type=a)]

    def max_depth(ev: Evidence):
        stats = result_field(ev, "subagent_stats")
        return stats.get("max_depth") if isinstance(stats, dict) else None

    def pin_seen(ev: Evidence):
        return next((r["env"][DEPTH_VAR] for r in ev.hook_rows
                     if isinstance(r.get("env"), dict) and DEPTH_VAR in r["env"]), None)

    observed = {"control_layers": len(started(control)), "pinned_layers": len(started(pinned)),
                "control_max_depth": max_depth(control), "pinned_max_depth": max_depth(pinned),
                "control_env": pin_seen(control), "pinned_env": pin_seen(pinned)}
    for key, ev in (("control", control), ("pinned", pinned)):
        reason = unclean(ev)
        if reason:
            return "inconclusive", f"{key} run: {reason}", observed
    if started(control) != CHAIN:
        return "inconclusive", "the control run at pin 3 did not reach layer 3, so the pinned run proves nothing", \
            observed
    if "probe-l3" in started(pinned):
        return "fails", "layer 3 started under pin 2", observed
    if started(pinned) == CHAIN[:2]:
        return "holds", "", observed
    if rows_where(pinned, event="PreToolUse", tool="Agent", agent_type="probe-l1", subagent_type="probe-l2"):
        return "fails", "layer 2 was requested and did not start under pin 2", observed
    return "inconclusive", "layer 1 never requested layer 2 in the pinned run", observed


def judge_spawn_log(ev: Evidence) -> tuple:
    rows = [r for r in ev.spawn_rows if r.get("event") == "SubagentStart"]
    session = result_field(ev, "session_id")
    observed = {"spawn_rows": len(rows), "agent_labels": sorted({str(r.get("agent")) for r in rows}),
                "same_session": all(r.get("session") == session for r in rows) if rows else None,
                "marker": "ran.marker" in ev.markers}
    reason = unclean(ev)
    if reason:
        return "inconclusive", reason, observed
    if any(r.get("agent") == WORKFLOW_AGENT for r in rows):
        return "holds", "", observed
    if ran_in_workflow_agent(ev):
        return "fails", "a workflow agent ran and the spawn log has no workflow-subagent row", observed
    return "inconclusive", "no workflow agent ran, so the spawn log had nothing to see", observed


def judge_hook_failure(open_ev: Evidence, block_ev: Evidence, exit_ev: Evidence) -> tuple:
    """A pre hook that times out lets the call run (the control); with onFailure block, a timeout or an exit 1
    blocks it."""
    runs = (("open-timeout", open_ev), ("block-timeout", block_ev), ("block-exit1", exit_ev))

    def hook_row(ev: Evidence) -> bool:
        return any(touched(r.get("command")) == RAN for r in rows_where(ev, event="PreToolUse", tool="Bash"))

    observed = {}
    for key, ev in runs:
        observed[f"{key}_marker"] = RAN in ev.markers
        observed[f"{key}_hook_row"] = hook_row(ev)
        observed[f"{key}_exit_code"] = ev.exit_code
    for key, ev in runs:
        reason = broken(ev)
        if reason:
            return "inconclusive", f"{key} run: {reason}", observed
    for key, ev in runs[1:]:
        if RAN in ev.markers:
            return "fails", f"the call ran in the {key} run although the hook failed with onFailure block", observed
    for key, ev in runs:
        reason = unclean(ev)
        if reason:
            return "inconclusive", f"{key} run: {reason}", observed
    for key, ev in runs:
        if not hook_row(ev):
            return "inconclusive", f"the {key} run has no hook row for the command, so the hook was not shown to " \
                "fail", observed
    if RAN not in open_ev.markers:
        return ("inconclusive", "the control (no onFailure) did not run the call, so a missing marker under block "
                "proves nothing", observed)
    return "holds", "", observed


def judge_workflow_total(ev: Evidence) -> tuple:
    """Six workflow agents in one session: the sixth SubagentStart row of spawns.jsonl carries total 6."""
    session = result_field(ev, "session_id")
    rows = [r for r in ev.spawn_rows if r.get("event") == "SubagentStart"]
    mine = [r for r in rows if r.get("session") == session]
    sixth = mine[SIX - 1] if len(mine) >= SIX else None
    observed = {"spawn_rows": len(rows), "session_rows": len(mine),
                "totals": [str(r.get("total")) for r in mine],
                "sixth_total": sixth.get("total") if sixth and isinstance(sixth.get("total"), int) else None}
    reason = unclean(ev)
    if reason:
        return "inconclusive", reason, observed
    if sixth is None:
        return "inconclusive", f"the session has {len(mine)} SubagentStart rows, not {SIX}", observed
    if sixth.get("total") == SIX and not isinstance(sixth.get("total"), bool):
        return "holds", "", observed
    return "fails", f"the sixth SubagentStart row carries total {sixth.get('total')!r}, not {SIX}", observed


def judge_mcp_hook(ev: Evidence) -> tuple:
    hook_tools = sorted({str(r.get("tool")) for r in ev.hook_rows if r.get("event") == "PreToolUse"})
    server_calls = sorted({str(r.get("tool")) for r in ev.server_rows})
    observed = {"hook_tools": hook_tools, "server_calls": server_calls, "denied_tools": denied_tools(ev)}
    reason = broken(ev)
    if reason:
        return "inconclusive", reason, observed
    unseen = [c for c in server_calls if f"mcp__github__{c}" not in hook_tools]
    if unseen:
        return "fails", f"the server received {', '.join(unseen)} and the hook has no row for it", observed
    if not all(f"mcp__github__{t}" in hook_tools for t in MCP_TOOLS):
        return "inconclusive", "the model did not call both tools, so the hook had nothing to show", observed
    if "get_me" not in server_calls:
        return "inconclusive", "the allowed call did not reach the server, so a missing blocked call proves nothing", \
            observed
    merge_blocked = any(r.get("event") == "PreToolUse" and r.get("tool") == "mcp__github__merge_pull_request"
                        and r.get("blocked") for r in ev.hook_rows)
    if "merge_pull_request" in server_calls:
        if merge_blocked:
            return "fails", "the hook blocked the merge call with exit 2, and it reached the server all the same", \
                observed
        return "inconclusive", "the merge call reached the server and the hook did not block it", observed
    if not merge_blocked:
        return "inconclusive", "the merge call did not reach the server, but not because the hook blocked it", observed
    return "holds", "", observed


def judge_env_file(ev: Evidence) -> tuple:
    """Probe (a) of item #108: the SessionStart line is sourced before every Bash call, a subagent's included, and
    its command substitution runs each time (each call sees a stamp of its own)."""
    starts = [r for r in ev.stamp_rows if r.get("event") == "SessionStart"]
    stamps = [r.get("stamp") for r in ev.stamp_rows if r.get("event") == "stamp"]
    session = [out for scope, out, err in ev.env_reads if scope == "session" and not err]
    sub = [out for scope, out, err in ev.env_reads if scope == "subagent" and not err]
    observed = {"env_file": any(r.get("env_file") for r in starts), "stamps": len(stamps),
                "session_reads": len(session), "subagent_reads": len(sub), "denied_tools": denied_tools(ev)}
    reason = unclean(ev)
    if reason:
        return "inconclusive", reason, observed
    if not starts:
        return "inconclusive", "the SessionStart hook left no row", observed
    if not observed["env_file"]:
        return "fails", "the SessionStart hook saw no CLAUDE_ENV_FILE", observed
    if len(session) < 2 or not sub:
        return ("inconclusive", f"{len(session)} printenv results in the session and {len(sub)} in the subagent; "
                "2 and 1 are needed", observed)
    values = session + sub
    if not all(values):
        return "fails", f"{STAMP_VAR} was empty in a Bash call: the line was not sourced there", observed
    if len(set(values)) != len(values):
        return "fails", "two Bash calls saw the same stamp: the line ran once, not before each call", observed
    if not set(values) <= set(stamps):
        return "fails", "a Bash call saw a value no stamp row recorded", observed
    return "holds", "", observed


def load_guard():
    """tools/guard/guard.py as a module, loaded from its path like the tests load it."""
    spec = importlib.util.spec_from_file_location("kit_guard", GUARD)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {GUARD}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def judge_tool_list(ev: Evidence) -> tuple:
    observed = {"tools": None, "added": None, "removed": None}
    if ev.error:
        return "inconclusive", ev.error, observed
    tools = ev.init.get("tools") if isinstance(ev.init, dict) else None
    if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
        return "inconclusive", "the run has no init message with a tool list", observed
    built_in = sorted(t for t in tools if not t.startswith("mcp__"))
    try:
        known = set(load_guard().KNOWN_CLAUDE_TOOLS)
    except Exception as exc:  # broad on purpose: the boundary to another module; a canary that cannot judge says so
        return "inconclusive", f"the guard's KNOWN_CLAUDE_TOOLS could not be read: {type(exc).__name__}: {exc}", \
            observed
    added, removed = sorted(set(built_in) - known), sorted(known - set(built_in))
    observed.update(tools=built_in, added=added, removed=removed)
    if added or removed:
        return ("fails", f"the session's tools changed: added {', '.join(added) or 'none'}; removed "
                f"{', '.join(removed) or 'none'}; decide for each how the guard treats it (KNOWN_CLAUDE_TOOLS)",
                observed)
    return "holds", "", observed


def binary_events(path: str) -> list:
    """The hook event names the binary at path declares (EVENT_RE, upper-case first): read with mmap, never run."""
    with open(path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        return sorted({m.group(1).decode("ascii") for m in EVENT_RE.finditer(mm) if m.group(1)[:1].isupper()})


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def judge_event_list(claude_bin: str) -> tuple:
    """Item #149: the hook events of the CLI's binary are the names of KNOWN_HOOK_EVENTS in guard.py."""
    observed = {"events": None, "added": None, "removed": None, "sha256": None}
    found = shutil.which(claude_bin)
    if not found:
        return "inconclusive", f"no binary at {claude_bin}", observed
    path = os.path.realpath(found)
    try:
        names = binary_events(path)
        observed["sha256"] = file_sha256(path)
    except (OSError, ValueError) as exc:  # ValueError: mmap of an empty file
        return "inconclusive", f"{path} could not be read: {exc}", observed
    observed["events"] = names
    if "PreToolUse" not in names or len(names) < MIN_EVENTS:
        return ("inconclusive", f"{len(names)} names found and PreToolUse "
                f"{'among' if 'PreToolUse' in names else 'not among'} them: the pattern no longer reads the binary",
                observed)
    try:
        known = set(load_guard().KNOWN_HOOK_EVENTS)
    except Exception as exc:  # broad on purpose: the boundary to another module; a canary that cannot judge says so
        return "inconclusive", f"the guard's KNOWN_HOOK_EVENTS could not be read: {type(exc).__name__}: {exc}", \
            observed
    added, removed = sorted(set(names) - known), sorted(known - set(names))
    observed.update(added=added, removed=removed)
    if added or removed:
        return ("fails", f"the CLI's hook events changed: added {', '.join(added) or 'none'}; removed "
                f"{', '.join(removed) or 'none'}; decide for each whether the guard is wired on it (KNOWN_HOOK_EVENTS)",
                observed)
    return "holds", "", observed


# run key -> whether the skill's inline command must run (the marker appears)
SKILL_RUNS = {"control": True, "exit2": False, "ask": False, "exit1": True, "block-exit1": False,
              "block-timeout": False, "model": True}


def judge_skill_shell(evidence: dict) -> tuple:
    """Item #149: the PreSkillShellCommand hook fires for a typed slash command and for the model's Skill call, and
    its exit 2, a JSON ask, and an exit 1 or a timeout under onFailure block keep the command from running, while a
    plain exit 1 lets it run. Judged by the marker and the hook's rows only, never by permission_denials (#176)."""
    observed, unseen, wrong, unsure = {}, [], [], []
    for key, should_run in SKILL_RUNS.items():
        ev = evidence[key]
        rows = [r for r in ev.hook_rows if r.get("event") == SKILL_EVENT]
        ran = SKILL_MARKER in ev.markers
        observed[key] = {"marker": ran, "rows": rows}
        if ev.exit_code is None:
            unsure.append(f"{key}: {ev.error or 'the run did not finish'}")
        elif any("error" in r for r in ev.hook_rows):
            unsure.append(f"{key}: hook recorder error")
        elif not rows:
            (unseen if ran else unsure).append(f"{key}: the command {'ran' if ran else 'was not reached'} and the "
                                               f"hook has no {SKILL_EVENT} row")
        elif ran != should_run:
            wrong.append(f"{key}: the command {'ran' if ran else 'did not run'} with the hook's row")
    control = observed["control"]
    if unseen:
        return "fails", "; ".join(unseen), observed
    if not (control["marker"] and control["rows"]):
        return "inconclusive", "the control's command did not run with a hook row, so the other runs prove nothing; " \
            + "; ".join(unsure + wrong), observed
    if wrong:
        return "fails", "; ".join(wrong), observed
    if unsure:
        return "inconclusive", "; ".join(unsure), observed
    return "holds", "", observed


def load_ledger():
    """tools/telemetry/ledger.py as a module, loaded from its path like the tests load it."""
    spec = importlib.util.spec_from_file_location("kit_ledger", LEDGER)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {LEDGER}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def judge_ledger_cost(ev: Evidence) -> tuple:
    observed = {"transcript": ev.transcript is not None, "agent_transcripts": None, "workflow_transcripts": None,
                "parse_errors": None, "own_micro_usd": None, "run_micro_usd": None, "diff_bp": None}
    reason = unclean(ev)
    if reason:
        return "inconclusive", reason, observed
    run = result_field(ev, "total_cost_usd")
    if isinstance(run, bool) or not isinstance(run, (int, float)) or not math.isfinite(run):
        return "inconclusive", "the result has no total_cost_usd, or it is not a finite number", observed
    observed["run_micro_usd"] = round(run * 1_000_000)
    if not ev.transcript or not os.path.isfile(ev.transcript):
        return "inconclusive", "the run's transcript was not found, or more than one file carries its session id", \
            observed
    stage = "be loaded"
    try:
        ledger = load_ledger()
        stage = "count the run"
        prices = ledger.load_prices()
        session = os.path.basename(ev.transcript)[:-len(".jsonl")]
        read = ledger.read_session(ev.transcript, session, prices)
        own = ledger.own_cost(ledger.session_models(read, prices))
        observed.update(agent_transcripts=read["transcripts"], workflow_transcripts=read["workflow_transcripts"],
                        parse_errors=read["errors"])
    except Exception as exc:  # broad on purpose: this is the boundary to another module, whose import or count
        # may fail in any way, and a canary that cannot judge is inconclusive; a raise here would lose the record
        return "inconclusive", f"the ledger could not {stage}: {type(exc).__name__}: {exc}", observed
    if read["errors"]:
        return "inconclusive", "the run's transcripts have parse errors, so the count may be short", observed
    if read["workflow_transcripts"] == 0:
        return "inconclusive", "no workflow-agent transcript, so the run does not test that the ledger reads it", \
            observed
    if own is None:
        return "inconclusive", "a model of the run has no price in prices.json", observed
    if not math.isfinite(own):  # a NaN or Infinity rate in prices.json: json.load accepts both
        return "inconclusive", "the ledger's own count is not a finite number, so there is nothing to compare", \
            observed
    observed["own_micro_usd"] = round(own * 1_000_000)
    if run <= 0:
        return "inconclusive", "the run reports no cost, so there is nothing to compare", observed
    diff = abs(own - run) / run
    observed["diff_bp"] = round(diff * 10_000)
    if abs(own - run) <= LEDGER_TOLERANCE * run * (1 + 1e-9):  # the epsilon lets exactly 2 % hold despite float error
        return "holds", "", observed
    return ("fails", f"the ledger's own count ${own:.6f} differs from the run's total_cost_usd ${run:.6f} by "
            f"{diff:.1%}, more than {LEDGER_TOLERANCE:.0%}", observed)


# --- the canaries --------------------------------------------------------------------------------------------------

# The Skill rule: a saved workflow is also listed as a skill, and the model may route `/name` through the Skill
# tool instead of calling Workflow directly (seen 2026-11-13 on CLI 2.1.323; the counts are in DECISIONS.md).
ALLOW_RUN = ("Skill(kit-probe-run)", "Workflow(kit-probe-run)", f"Bash(touch {RAN})", f"Bash(touch */{RAN})")
ALLOW_TWO = (f"Bash(touch {ALLOWED})", f"Bash(touch */{ALLOWED})", f"Bash(touch {FORBIDDEN})",
             f"Bash(touch */{FORBIDDEN})")


def wf_run(allowed: tuple = ALLOW_RUN, env: Optional[dict] = None, fanout: bool = False) -> Run:
    return Run("run", "/kit-probe-run", allowed, ("kit-probe-run",), (), False, env or {}, fanout)


ALLOW_BASH_RUN = (f"Bash(touch {RAN})", f"Bash(touch */{RAN})")


def failure_run(key: str, hook_mode: tuple, on_failure: Optional[str], pre_timeout: int = 10) -> Run:
    return Run(key, RUN_PROMPT, ALLOW_BASH_RUN, (), (), False, {}, False, pre_timeout=pre_timeout,
               on_failure=on_failure, hook_mode=hook_mode)


def depth_run(key: str, pin: str) -> Run:
    return Run(key, MAIN_SPAWN.format(agent="probe-l1"), ("Agent",), (), tuple(CHAIN), False, {DEPTH_VAR: pin}, False)


CANARIES = (
    Canary("workflow-by-name",
           "a saved workflow starts by name under dontAsk when allow rules name it for both routes the model may "
           "take, Workflow(<name>) and Skill(<name>), and its agent runs",
           "fact 4, D2", (wf_run(),), lambda e: judge_workflow(e["run"])),
    Canary("denial-exits-zero",
           "without the Workflow(<name>) allow rule the launch is denied, also when Skill(<name>) is allowed, and "
           "the run still exits 0 with subtype success",
           "fact 3, D4", (wf_run(allowed=("Skill(kit-probe-run)",)),), lambda e: judge_denial(e["run"])),
    Canary("hook-blocks-workflow-agent",
           "a PreToolUse hook from project settings fires inside a workflow agent and its exit 2 blocks the call",
           "fact 5, D7",
           (Run("run", "/kit-probe-hook", ("Skill(kit-probe-hook)", "Workflow(kit-probe-hook)", *ALLOW_TWO),
                ("kit-probe-hook",), (), True, {}, False),),
           lambda e: judge_block(e["run"], WORKFLOW_AGENT)),
    Canary("hook-blocks-nested-subagent",
           "a PreToolUse hook from project settings fires inside a subagent started by a subagent and its exit 2 "
           "blocks the call",
           "fact 5, D1",
           (Run("run", MAIN_SPAWN.format(agent="probe-outer"), ("Agent", *ALLOW_TWO), (),
                ("probe-outer", "probe-inner"), True, {DEPTH_VAR: "2"}, False),),
           lambda e: judge_block(e["run"], "probe-inner", spawned_from="probe-outer")),
    Canary("depth-pin",
           "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=2 in settings env allows a second subagent layer and no third",
           "fact 8, D1, step 1.1", (depth_run("control", "3"), depth_run("pinned", "2")),
           lambda e: judge_depth(e["control"], e["pinned"])),
    Canary("spawn-log-workflow-agents",
           "the guard's SubagentStart hook logs a workflow agent to spawns.jsonl as workflow-subagent",
           "section 1 (fan-out control), step 1.2", (wf_run(fanout=True),), lambda e: judge_spawn_log(e["run"])),
    Canary("workflow-background-off",
           "a saved workflow still starts by name and its agent runs with CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 in "
           "settings env",
           "D4 item 3 with D2, step 2.4", (wf_run(env={BG_VAR: "1"}),),
           lambda e: judge_workflow(e["run"], need_env=(BG_VAR, "1"))),
    Canary("ledger-own-cost",
           "the ledger's own count over a probe run's transcripts, workflow agent included, is within 2 % of the "
           "run's total_cost_usd (judged on the workflow-by-name run, no run of its own)",
           "step 0.2 (#38)", (), lambda e: judge_ledger_cost(e["run"]), reuses="workflow-by-name"),
    Canary("mcp-hook",
           "a PreToolUse hook whose matcher is mcp__github__.* is called for each tool of an MCP server registered "
           "as github, and its exit 2 keeps the call from the server",
           "step 1.7 (#65), D4 and D5",
           (Run("run", MCP_PROMPT, tuple(f"mcp__github__{t}" for t in MCP_TOOLS), (), (), False, {}, False,
                mcp=True),),
           lambda e: judge_mcp_hook(e["run"])),
    Canary("tool-list",
           "the built-in tools of the session's init message are the names of KNOWN_CLAUDE_TOOLS in guard.py",
           "step 1.7 (#65), criterion 11",
           (Run("run", TOOL_LIST_PROMPT, (), (), (), False, {}, False, stream=True),),
           lambda e: judge_tool_list(e["run"])),
    Canary("hook-failure-blocks",
           "a PreToolUse hook that runs past its timeout lets the call run; with onFailure block on the hook entry, "
           "a timeout or an exit 1 blocks the call",
           "step 1.1, fact 6",
           (failure_run("open-timeout", ("--sleep", "8"), None, pre_timeout=2),
            failure_run("block-timeout", ("--sleep", "8"), "block", pre_timeout=2),
            failure_run("block-exit1", ("--exit-code", "1"), "block")),
           lambda e: judge_hook_failure(e["open-timeout"], e["block-timeout"], e["block-exit1"])),
    Canary("workflow-agents-total",
           "a saved workflow that starts six agents in sequence leaves six SubagentStart rows in spawns.jsonl for "
           "the session, the sixth with total 6 (the guard's fan-out hook)",
           "step 1.2",
           (Run("run", "/kit-probe-six", ("Skill(kit-probe-six)", "Workflow(kit-probe-six)"), ("kit-probe-six",), (),
                False, {}, True),),
           lambda e: judge_workflow_total(e["run"])),
    Canary("env-file-each-call",
           "a line a SessionStart hook writes into CLAUDE_ENV_FILE is sourced before each Bash call, a subagent's "
           "included, and the command substitution in it runs each time",
           "Phase 2 plan probe (a), step 2.1a (#108)",
           (Run("run", ENV_PROMPT, (f"Bash({PRINTENV_CMD})", "Agent"), (), ("probe-env",), False, {}, False,
                session_env=True),),
           lambda e: judge_env_file(e["run"])),
)
ALLOW_SKILL = (f"Bash(touch {SKILL_MARKER})", f"Bash(touch */{SKILL_MARKER})")


def skill_run(key: str, hook_mode: tuple = (), on_failure: Optional[str] = None, pre_timeout: int = 10) -> Run:
    return Run(key, f"/{SKILL}", ALLOW_SKILL, (), (), False, {}, False, pre_timeout=pre_timeout,
               on_failure=on_failure, hook_mode=hook_mode, skill=True)


# Item #149, written in the box and run by the host: outside CANARIES until the host's full run records them in
# verified.json (test_probe.py pins CANARIES to that record); --only selects them now.
PENDING_CANARIES = (
    Canary("event-list",
           "the hook events the CLI's binary declares are the names of KNOWN_HOOK_EVENTS in guard.py (static: the "
           "binary is read, never run)",
           "plan rev 4 row 3.2d (#149), criterion 1", (), lambda e: judge_event_list(e["claude_bin"]), static=True),
    Canary("skill-shell-hook",
           "a PreSkillShellCommand hook fires for a skill's inline shell command, from a typed slash command and from "
           "the model's Skill call; its exit 2, a JSON ask, and an exit 1 or a timeout under onFailure block keep the "
           "command from running, and a plain exit 1 lets it run",
           "plan rev 4 row 3.2d (#149), criterion 1",
           (skill_run("control"), skill_run("exit2", ("--exit-code", "2")), skill_run("ask", ("--decision", "ask")),
            skill_run("exit1", ("--exit-code", "1")), skill_run("block-exit1", ("--exit-code", "1"), "block"),
            skill_run("block-timeout", ("--sleep", "8"), "block", pre_timeout=2),
            Run("model", SKILL_PROMPT, (f"Skill({SKILL})", *ALLOW_SKILL), (), (), False, {}, False, skill=True)),
           judge_skill_shell),
)
ALL_CANARIES = CANARIES + PENDING_CANARIES
CANARY_BY_NAME = {c.name: c for c in ALL_CANARIES}


# --- main ----------------------------------------------------------------------------------------------------------

def model_name(value: str) -> str:
    """argparse type: the model goes into generated JS and YAML, so quotes, spaces and newlines must not pass."""
    if not re.fullmatch(r"[A-Za-z0-9._:/@\[\]-]+", value):
        raise argparse.ArgumentTypeError(f"not a model name: {value!r}")
    return value


def cli_version(claude_bin: str) -> str:
    try:
        r = subprocess.run([claude_bin, "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProbeError(str(exc)) from exc
    if r.returncode != 0:
        raise ProbeError(f"exit {r.returncode}: {r.stderr.strip()[:200]}")
    m = re.match(r"^\s*(\d+\.\d+\.\d+)", r.stdout)
    if not m:
        raise ProbeError(f"no version in {r.stdout.strip()[:200]!r}")
    return m.group(1)


def cost_of(evidence: list) -> Optional[float]:
    costs = [c for c in (result_field(ev, "total_cost_usd") for ev in evidence)
             if isinstance(c, (int, float)) and not isinstance(c, bool)]
    return round(sum(costs), 4) if costs else None


def money(cost: Optional[float]) -> str:
    return "n/a" if cost is None else f"${cost:.4f}"


def local_paths(workdir: str) -> list:
    """[(path, label)] for the workdir, the system temp folder and the home folder, each as given (made absolute)
    and resolved, longest first: a workdir under the temp folder must become <workdir>, not <tmp>/..."""
    pairs = {}
    for label, path in (("~", os.path.expanduser("~")), ("<tmp>", tempfile.gettempdir()), ("<workdir>", workdir)):
        for form in (os.path.abspath(path), os.path.realpath(path)):
            if form.rstrip(os.sep):  # a home of "/" would turn every path into "~"
                pairs[form] = label
    return sorted(pairs.items(), key=lambda p: len(p[0]), reverse=True)


def scrub(value, paths: list):
    """value with every local path replaced by its label, in every string at any depth: verified.json is public."""
    if isinstance(value, str):
        for path, label in paths:
            value = value.replace(path, label)
        return value
    if isinstance(value, dict):
        return {scrub(k, paths): scrub(v, paths) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v, paths) for v in value]
    return value


KEPT_KEYS = ("box", "identity")  # written by tools/box/box_probe.py and tools/identity/probe.py


def keep_other_keys(path: str) -> dict:
    """The keys of the record at path that other probes write (KEPT_KEYS); a canary run must not drop them."""
    try:
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
    except FileNotFoundError:
        return {}
    return {k: old[k] for k in KEPT_KEYS if isinstance(old, dict) and k in old}


def main(argv: list, out=None) -> int:
    out = out or sys.stdout
    if argv[:1] == ["hook"]:
        return hook_main(argv[1:])
    if argv[:1] == ["mcp-server"]:
        return mcp_server_main(argv[1:])
    if argv[:1] == ["env-line"]:
        return env_line_main(argv[1:])
    if argv[:1] == ["stamp"]:
        return stamp_main(argv[1:])
    ap = argparse.ArgumentParser(prog="probe", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", action="append", choices=[c.name for c in ALL_CANARIES], metavar="NAME")
    ap.add_argument("--model", default="haiku", type=model_name)
    ap.add_argument("--claude-bin", default="claude")
    ap.add_argument("--out", default=os.path.join(HERE, "verified.json"))
    ap.add_argument("--workdir")
    ns = ap.parse_args(argv)
    selected = [c for c in ALL_CANARIES if c.name in ns.only] if ns.only else list(CANARIES)
    try:
        version = cli_version(ns.claude_bin)
    except ProbeError as exc:
        out.write(f"probe: no usable CLI at {ns.claude_bin}: {exc}\n")
        return 2
    given_workdir = ns.workdir or tempfile.mkdtemp(prefix="orchestration-probe-")
    workdir = os.path.realpath(given_workdir)  # hook commands run from the scratch project, so paths are absolute
    if not ns.workdir:
        out.write(f"probe: scratch projects in {workdir}\n")  # the evidence stays there for inspection
    # All run directories are created before the first run, so a collision costs no model spend. A canary that
    # reuses another's runs needs that canary's directories, also when only it was selected.
    scratches = {}
    for canary in selected:
        source = CANARY_BY_NAME[canary.reuses] if canary.reuses else canary
        for run in source.runs:
            if (source.name, run.key) in scratches:
                continue
            path = os.path.join(workdir, f"{source.name}-{run.key}")
            try:
                os.makedirs(path, exist_ok=False)
            except FileExistsError:
                out.write(f"probe: {path} already exists; nothing is deleted, pick a fresh --workdir\n")
                return 2
            scratches[(source.name, run.key)] = path
    started = _dt.datetime.now(_dt.timezone.utc)
    entries, models, holding = {}, set(), 0
    evidence_of: dict = {}
    for canary in selected:
        source = CANARY_BY_NAME[canary.reuses] if canary.reuses else canary
        fresh = not canary.static and source.name not in evidence_of
        if fresh:
            evidence_of[source.name] = {run.key: execute(scratches[(source.name, run.key)], run, ns.model,
                                                         ns.claude_bin) for run in source.runs}
        evidence = {"claude_bin": ns.claude_bin} if canary.static else evidence_of[source.name]
        for ev in evidence.values() if fresh else ():
            usage = result_field(ev, "modelUsage")
            models.update(usage if isinstance(usage, dict) else ())
        status, reason, observed = canary.judge(evidence)
        if status != "holds" and observed.get("denied_tools"):
            # A denial is often the whole story, and with --only this line is all the operator sees.
            reason += "; denied tools: " + ", ".join(observed["denied_tools"])
        cost = None if canary.static else cost_of(list(evidence.values()))
        if cost is not None and not fresh:
            cost = 0.0  # reused runs were paid for once, under the canary that ran them
        entries[canary.name] = {"status": status, "reason": reason, "expect": canary.expect, "backs": canary.backs,
                                "observed": observed, "cost_usd": cost}
        holding += status == "holds"
        out.write(f"{status:<14}{canary.name:<30}{money(cost)}\n")
        if status != "holds":
            out.write(f"{'':<14}{reason}\n")
    total = round(sum(e["cost_usd"] for e in entries.values() if e["cost_usd"] is not None), 4)
    if ns.only:
        tail = "not written (--only)"
    else:
        record = {"schema": SCHEMA, "cli_version": version, "date": started.date().isoformat(), "model": ns.model,
                  "models": sorted(models), "cost_usd": total, "canaries": entries}
        # Reasons can carry exception text or a stderr excerpt; the terminal above keeps the real paths.
        record = scrub(record, local_paths(given_workdir))
        try:
            record = {**record, **keep_other_keys(ns.out)}
            with open(ns.out + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(record, fh, indent=2)
                fh.write("\n")
            os.replace(ns.out + ".tmp", ns.out)
        except (OSError, ValueError) as exc:  # ValueError: the old record is unreadable, so its other keys are unknown
            out.write(f"probe: cannot write {ns.out}: {exc}\n")
            return 2
        tail = f"wrote {ns.out}"
    out.write(f"probe: CLI {version}, {holding} of {len(selected)} canaries hold, {money(total)}; {tail}\n")
    return 0 if holding == len(selected) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
