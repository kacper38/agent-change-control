# The host's reading of Claude Code 2.1.325 to 2.1.328, and of what issue #170 cut from 2.1.329 (item #173)

Read on 2026-12-08 by host session agent-change-control-c7, because the box's source (issue #170) is cut at 60,000
characters and its reading starts in 2.1.329.

- Source: `anthropics/claude-code` `CHANGELOG.md`, fetched 2026-12-08 about 12:20 UTC with
  `gh api -H 'Accept: application/vnd.github.raw' repos/anthropics/claude-code/contents/CHANGELOG.md`;
  1,576,483 bytes, sha256 `43bc2676173a403d7aad23018d7d49c31fc2ddb721c5dc29e1d556c33d770ccd`. Its text is
  upstream's, read as data.
- 2.1.324 has no section in that file (2.1.325 follows 2.1.323).
- Method. For 2.1.325 to 2.1.328, an entry is tagged when its text holds `hook`, `bare`, `permission` or `sandbox` in
  any letter case: the four of the job `stay-current`'s six keywords (`tools/orchestration/watch.json`) that the box's
  brief named. For the comparison of 2.1.329 with issue #170, all six (`subagent` and `workflow` too), since the issue
  lists entries under all six. Each tagged entry is read; set aside are only the entries listed at the end, each about
  a surface a box does not have.
- 2.1.325 to 2.1.328: 147 tagged entries, all read: 11 set aside after reading (listed at the end), 136 judged
  against what the box relies on, 3 rows below. (Counts worded again after review 2 of pull request #174; the
  earlier "136 read" meant the 136 judged.) The four keywords leave out `subagent` and `workflow`; the search
  of every entry of 2.1.324 to 2.1.339 for the change in `permission_denials` is
  `denial-search-2.1.324-2.1.339.txt`.
- 2.1.329: the changelog holds 21 entries with the six keywords, issue #170 shows 14; of the 7 cut, 5 are
  VS Code only, and 2 (the `/tasks` header's count; Stop and SubagentStop hooks listing a Monitor's script as
  `monitor`) touch nothing the box relies on: the judge wires no Stop or SubagentStop hook.

What the box relies on, for this reading: the headless run `claude -p --dangerously-skip-permissions --model ...
--output-format json` (`box.py` `HEADLESS`); managed settings with `allowManagedHooksOnly` and the judge's command
hooks; no Claude Code sandbox setting; `CLAUDE_CONFIG_DIR`; the firewall's allowlist; the token by variable name.

| Version, tag | Entry, in short | What it touches | What the host's run looks at |
|---|---|---|---|
| 2.1.326 permission (with 2.1.326 "Bash permission checks ... ask first, or are refused where no one can answer", "ask before more commands reach Claude Code's sign-in files", "very long values"; 2.1.325 "some compound commands ... now ask") | Some tool calls in bypass permissions mode now ask, or are denied where no one can be asked | Every headless box run (`--dangerously-skip-permissions`, nobody to answer): such a call is refused by the CLI, not by the guard, and the guard's log has no line for it; questions `hook-ask-checks-off`, `headless-token` | The probe's answers hold at 2.1.337, with their verdicts from hook rows and marker files as before |
| 2.1.328 hook | Managed `PostToolUse` hooks no longer fire for calls refused before they ran | The judge's `hook post` (the decision log's `ran` line after an `ask`): a refused call leaves no `ran` line, which matches what happened; no probe question reads post-hook rows | Nothing beyond the probe |
| 2.1.326 hook | A hook's `"decision": "block"` holds in more cases | `testguard.py` and `latest_tag.py` print it on `PostToolUse`, on a finding only (a deleted test, a `latest` tag), never always | Nothing beyond the probe; a box run whose PostToolUse feedback now blocks is reported |

None of the three needs a change to the Dockerfile, `box.py`, `box_probe.py`, the allowlist or the managed settings.

## The 11 entries of 2.1.325 to 2.1.328 set aside (added after review 1 of pull request #174)

Each was read; none reaches a box, which has no VS Code panel, no Chrome extension, no Remote Control, no self-hosted
runner, no mods and no Claude Code sandbox.

1. 2.1.328 permission: Claude in Chrome's welcome screen and `/chrome` wording. Chrome only.
2. 2.1.328 permission: [VSCode] the permission prompt cutting off its buttons. VS Code only.
3. 2.1.327 hook: a long managed PostToolUse hook output given twice when a mod added context. Needs a mod.
4. 2.1.327 hook: Code Mode no longer refuses to start when an installed mod hooks tool calls. Needs a mod.
5. 2.1.327 hook, permission: [VSCode] the permission prompt not showing a PreToolUse hook's ask reason. VS Code only.
6. 2.1.327 permission: [VSCode] long tool names cut off in a permission prompt. VS Code only.
7. 2.1.326 sandbox: edits in a session's mods folder ask more often; sandboxed commands write to fewer folders. Mods and
   the Claude Code sandbox, neither in a box.
8. 2.1.326 permission: Claude in Chrome requests over Remote Control name the site. Chrome and Remote Control only.
9. 2.1.326 permission: "always allow" answers over Remote Control and on self-hosted runners. Neither in a box.
10. 2.1.326 sandbox: [VSCode] the Sandbox dialog creating empty files. VS Code only.
11. 2.1.325 permission: [VSCode] the MCP tool prompt not saying why it asks. VS Code only.
