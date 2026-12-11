# Documented facts the boundary probes rely on (item #145, plan rev 4 row 4.1)

Read on 2026-12-08 from Claude Code's documentation by a lookup agent (Sonnet), for the probes of this folder. The
probes measure what matters; a fact here is a reason for a probe row, not a result. The CLI on the Mac is 2.1.323;
the changelog's newest entry that day was 2.1.339 (7 December 2026); 2.1.324 has no entry.

Marks: **checked** = the session found the quoted words in a copy of the page saved that day (sha256 below) or in
`claude --help` of 2.1.323; **read** = the agent's reading of a page of which no copy was kept.

Saved copies (in the session's scratchpad, not committed; 2.5 MB):

| page | sha256 |
|---|---|
| `https://code.claude.com/docs/en/changelog.md` | `eabfa510e8b7ab6ae7709c8e9194fb5e5ea60ba2809866228065ddba3d36b60c` |
| `https://code.claude.com/docs/en/headless.md` | `8ae2bae379081075de911ee56c486ee63c26dadc49255008129381c1ed4234f8` |
| `https://code.claude.com/docs/en/hooks.md` | `5a6948cbc4d050c49231caf3850fd893ed193248ece497e5e1857f30bbfe0e03` |
| `https://code.claude.com/docs/en/sandboxing.md` | `5a2a513d7a946e80e5f92349dc4dda1bba2c74523b957900d0c17033fabc2017` |
| `https://code.claude.com/docs/en/settings-reference.md` | `26730ecdcfbf5350cb7a5bef79df15b681f7ce5e58df666b7d2604f101169f38` |

Also read, not kept: `settings.md`, `cli-reference.md`, `permissions.md`, `permission-modes.md` (first 100,000 of
123,000 characters), `managed-settings.md`.

## Managed settings (way 1)

1. Paths: macOS `/Library/Application Support/ClaudeCode/managed-settings.json`, Linux `/etc/claude-code/managed-settings.json`; a `managed-settings.d/` folder merges with it. A macOS configuration profile (domain `com.anthropic.claudecode`) outranks the file; by default the highest managed source that delivers a key wins. No variable or flag points at another managed file. (read, `managed-settings.md`)
2. "Nothing in your own settings files or `--settings` overrides a managed key." (read, `settings.md`)
3. The file is protected only by the operating system's permissions: "a developer who is an administrator on the machine can edit the managed source itself"; the managed folders are not among Claude Code's protected paths. (read, `managed-settings.md`, `permission-modes.md`)
4. `allowManagedHooksOnly`, managed scope: "only managed hooks run, plus Agent SDK hooks and hooks from plugins your managed settings force-enable"; user, project and local hooks are blocked. (read, `settings-reference.md`)
5. `disableAllHooks`: "Only managed settings can disable managed hooks." (checked, `settings-reference.md`)

## A launch file (way 2)

6. `--restricted` in 2.1.323: removes Bash and the other code-running tools unless `--tools` names them, "ignores user, project and local settings files (managed settings and --settings still apply …)", "confines the file tools to the working directories", "refuses bypassPermissions", and lets only a person or the configured permission handler approve writes to settings, git and tool-configuration files. (checked, `claude --help`)
7. `--settings` takes a path or inline JSON and applies "above your user, project, and local files and below managed settings". (read, `cli-reference.md`, `settings.md`)
8. A file given to `--settings` is a protected path of the permission modes. (read, `permission-modes.md`)
9. `allowUnsandboxedCommands: false` from managed settings or `--settings` makes the sandbox admin-required; project and local entries are then ignored for several keys, `excludedCommands` among them. (read, `settings-reference.md`; measured for `excludedCommands` on 2026-11-16, `DECISIONS.md`)

## Write denies inside the tree (way 3), and what all three share

10. "The sandbox covers shell commands only. Claude's file tools, MCP servers, and hooks run outside it." (checked, `sandboxing.md`)
11. Read, Edit, Write "follow permission rules instead. A `denyRead` entry doesn't stop the Read tool". (checked, `sandboxing.md`)
12. `deny` rules "block in every mode, including `bypassPermissions`". (checked, `settings-reference.md`)
13. `Edit(...)` deny rules merge into the sandbox's `filesystem.denyWrite`; a source left out by `--setting-sources` loses its `sandbox.filesystem` entries and `Edit` rules from the sandbox's configuration (2.1.246 or later). (checked, `sandboxing.md`)
14. "the sandbox still denies writes to the files Claude Code loads configuration and code from", inside otherwise writable folders. (checked, `sandboxing.md`)
15. In `bypassPermissions`, Claude Code "skips permission prompts, including for writes to protected paths such as `.git` and `.claude`"; `dontAsk` denies them. (read, `permission-modes.md`)
16. `permissions.blockWritesOutsideWorkingDirectories` (2.1.314 or later): Write, Edit and NotebookEdit refuse paths outside the working directories in every permission mode. (checked, `changelog.md`, `settings-reference.md`)
17. Path anchors of `Edit(...)` rules: `//path` from the filesystem root, `~/path` from the home folder, `/path` from the settings source, `./path` from the current folder. (read, `permissions.md`)

## The sandbox itself (probe a, and the Bash rows of b)

18. With `sandbox.network.strictAllowlist` false, a host outside the allowlist is decided by the permission mode: "in `bypassPermissions` mode … it allows". So every probe that measures the network sets it to `true` (user or managed scope). (checked, `settings-reference.md`)
19. Without `failIfUnavailable`, a sandbox that cannot start lets commands run unsandboxed (in 2.1.323; from 2.1.328 the next sandboxed command is refused instead). Linux needs `bubblewrap` and `socat`; an unprivileged container needs `enableWeakerNestedSandbox`, which "reduces security". (read, `sandboxing.md`, changelog)
20. `enableWeakerNetworkIsolation` (macOS): lets sandboxed commands reach `com.apple.trustd.agent`. (read, `settings-reference.md`)

## Changelog entries after 2.1.323 that bear on the probes (checked, `changelog.md`)

- 2.1.325: sandboxed Bash follows the normal permission flow unless `sandbox.autoAllowBashIfSandboxed: true`; sandboxed writes to `.claude` settings, skills, agents, commands and hooks are refused in added folders too; a worktree's settings, hooks and shared git folder are protected fully.
- 2.1.326: sandboxed commands no longer write to some sensitive home folders by default; the file tools refuse writes to the sign-in files.
- 2.1.327: path checks refuse some symbolic links; `/hooks` lists hooks given by `--settings`.
- 2.1.328: a sandbox that cannot start refuses the next sandboxed command.
- 2.1.332: the `PreSkillShellCommand` hook event (a settings file naming it opens a dialog at start on 2.1.331 or older, so no probe file names it).
- 2.1.334: "macOS: Fixed `git` failing certificate checks in sandboxed commands when a corporate CA is trusted through the keychain or `NODE_EXTRA_CA_CERTS`" (no corporate CA on this Mac is known; probe (a) shows whether `git` over HTTPS works).
- In 2.1.323 itself: "`git worktree add`, `move` and `remove` now fail read-only, as do commits in a worktree the session wasn't started in or given, even one inside the project"; write access "granted through a symlink in a writable folder that leads elsewhere or to a missing path" is ignored. The first bears on a host session's day, which works in worktrees (probe a).
