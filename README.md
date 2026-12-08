# agent-change-control

A change-control kit for **AI-assisted platform engineering in regulated
(GxP) environments**. It is a working agreement, deterministic hooks, a tracker
over GitHub Issues or Azure Boards, CI gates and an evidence export, shipped as
plain files that [Claude Code](https://claude.com/claude-code) and VS Code +
GitHub Copilot read the same way. Built for taking a service from ticket to
running, auditable infrastructure, with AI/RAG workloads as a first-class
concern.

The premise: the engineer decides, plans and verifies; the agent executes.
Every change must be defensible as validation evidence: plan first, one topic
per commit, external verification with shown output, decisions recorded.

Status 2026-11-03: the GitHub path is in daily use here; the Azure DevOps
path is verified offline only ([details](#status-and-verification)).

## What it is, and is not

It is:

- a working agreement, [`AGENTS.md`](AGENTS.md), that every harness loads;
- a guard hook that denies or asks before dangerous tool calls, in Claude Code
  and in Copilot, under two seconds and without network;
- one command, `tracker`, that is the only way an agent writes issues, work
  items or labels, with a transition table that says who may move what;
- CI gates (tests, commit messages, test-tampering, image tags) on GitHub
  Actions and on Azure Pipelines, with the same results;
- an evidence export that turns merged PRs, reviews, checks and tracker
  records into one JSON pack for a release;
- for this repository only, a box (`bin/box`, a skeleton): a local
  container in which a session builds with permission checks off, behind
  an egress list, with the hooks of a read-only copy of `main`; it works on
  GitHub as the App, with a token the host renews, never with the owner's.

It is not:

- an MCP server or a Claude plugin: everything is a committed file, so the
  policy version is a commit;
- an LLM judge inside hooks: every hook decision is a regular expression or a
  path rule with fixtures from both harnesses;
- a replacement for branch protection or for a human approval. The server
  settings it needs (rulesets on GitHub, branch policies and process rules on
  Azure DevOps) are documented with the API call that proves each one, not
  enforced by the kit;
- a bot identity. Until a GitHub App exists, PRs in this repository are
  authored and merged by the owner;
- support for Azure DevOps Server, Jira or Forgejo (deferred), service hooks,
  a token cache, or a dependency on GitHub Advanced Security.

Where the harness weakens a hook, the kit says so: Copilot hook timeouts fail
open, and the Copilot cloud agent turns every `ask` into `deny`.

## How a change flows

Issues are the system of record. State lives in two label families, `type/*`
and `status/*` (tags or work item states on Azure DevOps). An agent may create,
claim, block and submit for review. Promoting and closing are the owner's acts
at a terminal, unless the owner has delegated them in a committed file (below).

| State | Moved by | Verb | What is checked |
|---|---|---|---|
| backlog | agent | `tracker new` | title, acceptance criteria, scope, scope limit, source |
| ready | human, or a session by delegation | `tracker owner ready N [N ...]`, `tracker delegate ready …` | definition of ready; the body is frozen from here |
| in-progress | agent | `tracker claim N --branch B` | one item in progress per login and seat (a box's seat, or the host); the branch is recorded |
| blocked | agent | `tracker block N --question "…"` | the question names a path or a field |
| review | agent | `tracker review N --pr URL` | PR head is the claimed branch; the body carries `Refs #N` |
| done | human, or a session by delegation | `tracker owner done N [N ...]`, `tracker delegate done …` | merged by a human, green checks on the merge commit, every box ticked or waived (by delegation: an evidence line per criterion) |

Also `tracker list`, `show N`, `note N "…"` (no status change) and
`owner labels-sync`. Owner verbs refuse without a terminal.

For a phase, the owner runs two lines. When the phase's plan is approved:
`tracker owner ready 61 62 63`. When every pull request of the phase is
merged: `tracker owner done 61 62 63 --accept-all`, which prints per item the
title, the criteria, the pull request, the merge commit and the checks, asks
once for `accept 3`, ticks the boxes and writes into each done mark that the
criteria were accepted in one confirmation. Both verbs check every item
first and change none when one fails. Both refuse in an agent session and
inside a box (`/etc/agent-box/box.json` exists), even at a terminal. A claim
made in a box carries the box's seat from that marker, so the host and each
box hold one item in progress each.

`owner done` wants a human merger. Since tracker 0.4.0 (item #106) a merge
by a bot passes as well, on GitHub only, when the merged head carries the
owner's approval: a comment whose whole text is `/approve <40-hex SHA>`
naming that head, never edited, or an approving review of that commit; by a
login that is no bot and can write to the repository; written before the
merge; and not withdrawn, that is, its author wrote no review that requests
changes, and none that is now dismissed, after it and before the merge. The done mark names the approver, the form, the head and the bot that
merged. Any other bot merge is refused, and so is every bot merge on Azure
DevOps. `whoami` asks GraphQL `viewer.login` when `/user` is refused, which
an installation token gets. Since guard 0.13.0 (item #109) a session can
post neither such a comment nor an approving review itself; the forms it
still does not see are listed with that version below.

The owner can hand both acts to a session (tracker 0.3.0, GitHub only). One
committed line does it, `"owner_verbs": "delegated"` in `.claude/guard.json`.
In this repository that line left the file at step 2.7 on 2026-12-03 (item
#111), so here the owner runs both acts himself again.
It counts only as it stands on the default branch of the forge, never in a
working tree, and only where that file says `"boundary": "own"`. A session
then runs `tracker delegate ready N [N ...] --word "…"` and
`tracker delegate done N [N ...] --word "…" --evidence FILE`:

- `--word` quotes the owner's words the session acts on (one line).
- `delegate done` runs every check of `owner done`. In place of ticks it
  wants one evidence line for each acceptance criterion. A line has to name
  a file or folder that exists in the tree of the merge commit
  (`tools/box/box.py:313` counts as `tools/box/box.py`), or a URL under the
  repository's own address on the forge. A URL counts only as a plain link:
  that address, then path segments of letters, digits and `_.~-`, and an
  optional `#fragment` (no `%`, `?`, `\` or `@`). It is not fetched, so the
  tracker does not know that it leads anywhere. FILE is JSON,
  `{"N": {"1": "line"}}`. It ticks no box and waives nothing, and one
  criterion without such a line refuses the whole call.
- Each mark says `delegated: true` and carries the session id, the quoted
  words, the blob id of the file that delegated and, for done, the evidence
  lines. The comment names the session before anything else, so the record
  never shows a session's act as the owner's.
- The verbs refuse in a box, with `KZ_BOUNDARY` set to anything but `own`,
  without `CLAUDE_CODE_SESSION_ID`, and on Azure DevOps.

What the tracker cannot check: that the quoted words are the owner's, that
the session id is the real one, and that what an evidence line points at
proves its criterion. The transcript on the owner's machine and a read of
the record answer those.
With the line on the default branch, a change can be promoted, merged and
closed with no act of the owner on record. Here the delegation ended at the
switch on 2026-12-03 (step 2.7, item #111), and its row S-2 left
`docs/RULES.md` with the build's other relaxations at delivery (item #112).
`install.sh` leaves the line out of a new target's file, so no repository
inherits the delegation from the kit.

PR bodies say `Refs #N`, never `Fixes` or `Closes`: closing is the owner's
protocol, not the forge's. Before the PR, `bin/fresh-review` sends the diff to
a fresh model context and writes a receipt; the PR carries its verdict. The
`/pr-prep` skill does these steps in order.

## Install

Requirements: Python 3.9 or newer and git. On GitHub, `gh` signed in; on
Azure DevOps, the Azure CLI signed in (`az login`, Entra token, no PAT).
Claude Code, or VS Code with GitHub Copilot.

Into a task repository, for any harness:

```bash
git clone https://github.com/kacper38/agent-change-control.git
./agent-change-control/install.sh --into <your-task-repo>
```

The installer copies what [`kit.manifest`](kit.manifest) lists, keeps files
the target edited locally unless `--force`, sets `core.hooksPath` when it is
unset, and writes `.claude/kit-version` with the source commit and the forge.
The forge comes from the target's origin: `dev.azure.com` or
`*.visualstudio.com` selects Azure DevOps, anything else GitHub;
`--forge github|ado` overrides it. A GitHub target gets the workflows and
issue forms; an Azure DevOps target gets `azure-pipelines.yml`,
`azure-pipelines-label-lint.yml` and `docs/ADO-ADMIN.md` instead.

`--boundary own|client` sets the `boundary` line of a new target's
`.claude/guard.json`: new targets get `client` (the strict mode for client
work) unless you pass `--boundary own` for a repository of your own. Its
`workflows` list is empty: the kit's own list binds the kit's reviewed
files, and a target lists what it reviewed itself (item #69). An
existing `.claude/guard.json` is never touched, not even with `--force`; the
installer prints a note and the summary says `boundary: left as is`. Upgrade
note: a target installed before this change copied this repository's `own`
and keeps it; its owner should check that line.

Since item #112 every target also gets the identity helper
(`tools/identity/app_token.py`) and the scripts of the two checks
(`tools/guard/decision_line.py`, `tools/guard/approval_check.py`); a GitHub
target gets the workflow `agent-approval-check.yml` and, once, the ruleset
file `.github/rulesets/main.json`. None of it acts until the target names
its own: a new `.claude/guard.json` never carries the kit's `app`,
`identity`, `approval` or `owner_verbs`, so the helper's `SessionStart` hook
does nothing and `gh` stays as it is, both checks post no status and say
"not configured" in the job's log, and the ruleset file binds nothing until
the target's owner applies it to the forge. The file requires `ci`, the
kit's own CI job, which the kit does not ship: before applying it, put the
target's own required check in place of `ci` and name the target's agents
under `identity`, or every merge stays blocked (it fails closed). Upgrade
note: an install between items #108 and #112 copied the kit's own `app`
line into the target's `.claude/guard.json`; the installer never edits that
file, so it prints a note when the line is there, and the target's owner
removes the line unless the repository installed that App. Upgrade note:
`.claude/settings.json` is the target's own after its first install, so a
target installed before item #108 adds the hook by hand, as one more entry
of the `hooks` list under `SessionStart`:

```json
{
  "type": "command",
  "command": "python3 \"${CLAUDE_PROJECT_DIR:-.}\"/tools/identity/app_token.py session-env",
  "timeout": 10,
  "statusMessage": "identity"
}
```

Into the home account, Claude Code only (agents and skills under `~/.claude`):

```bash
./agent-change-control/install.sh      # backs up anything it would overwrite
cd <your-task-repo> && claude
/task-intake                           # paste the task; the rest follows
```

`./install.sh --uninstall` removes exactly what the manifest lists; backups
stay in `~/.claude/backups/`.

On a work machine with VS Code + GitHub Copilot, follow
[`docs/USING-AT-WORK.md`](docs/USING-AT-WORK.md): §1 has the hand-copy
commands for where the installer may not run (agreement, skills and agents
only, no hooks), §7 covers Azure DevOps, and
[`docs/ADO-ADMIN.md`](docs/ADO-ADMIN.md) is the project administrator's
checklist.

## What is enforced where

On the laptop, before a tool call runs:

- `tools/guard/guard.py` (PreToolUse in Claude Code through
  `.claude/settings.json`, in Copilot through `.github/hooks/guard.json`):
  asks before secret files are read, anything deploys, a command installs
  packages or runs a downloaded script on the host, or the Rust toolchain is
  called there; denies force-push and
  protected-branch commits, `gh issue …`, `gh label …`, `az boards work-item`
  writes, `az devops invoke`, any `bypassRules` and raw API writes, every
  cloud launch and a read of the stored GitHub login; gives the harness's
  GitHub tools the verdict of their shell twin; counts subagent spawns,
  a workflow's agents included; starts only a listed workflow unasked. A
  guard that times out or crashes blocks the call (`onFailure: block`, Claude
  Code only), and `env` pins the subagent spawn depth at 2. Every rule ships with allow, ask, deny and crash fixtures
  from both harnesses, except `workflow-launch`: Copilot has no Workflow tool, it never denies on its own (its deny
  is a row beside `cloud-launch`) and its crash cases ask.
- `.githooks/commit-msg`: `type(scope): imperative subject`, no closing keywords.
- `tools/egress/egress_screen.py --target <name> [--pass] [files]`: the last
  check before anything leaves the machine (secrets, gitleaks, client markers,
  size, the client boundary); held items are listed, never dropped, exit 3.

In the tracker, on every write: all guards first, then one comment, then one
label change (add the new status, then remove its siblings, so a crash leaves
two labels rather than none). Owner verbs refuse without a TTY; the delegated
ones refuse without the owner's committed line (above). Items outside
the configured repository or area path are refused.

On the server and in CI:

- GitHub: a ruleset on `main` with the required check `ci`; the `ci.yml`
  workflow runs tests on Python 3.9 and 3.13, the commit-msg check over the PR
  range and the guards (test tampering, image tags, and the secret scan of the
  added lines); `label-lint.yml` reports
  label mistakes on issue events and nightly, as a comment plus one tracking
  issue, and never edits.
- GitHub, since item #107 (Phase 2 steps 2.2 and 2.6):
  `agent-approval-check.yml` runs from `main`, after `ci` and on an
  `/approve` comment that is written, edited or deleted, and checks out
  `main` only. Its job `approval` (`tools/guard/approval_check.py`) posts the
  status `agent-approval-check`: `success` when neither the opener nor any
  commit's author or committer is in the key `identity` of
  `.claude/guard.json`; otherwise only once the owner's approval of the head
  counts by the tracker's own rule (above). Its job `decision-line`
  (`tools/guard/decision_line.py`) fails a change to a control (every path
  of the guard's `guard-config` rule, and `tools/orchestration/`,
  `tools/review/`, `tools/egress/`, `tools/box/`, `tools/identity/`,
  `.github/rulesets/`) without an added `DECISIONS.md` line. Without
  `identity` neither job posts a status. A pull request into another branch
  gets none either. `.github/rulesets/main.json` is the ruleset that
  requires both statuses and `ci`, pinned to GitHub Actions. The owner
  applied it on 2026-12-03 at step 2.7 (item #111); `assert_run.py ruleset`,
  run under his login, compares the live ruleset with it, and `merge-ready`
  compares its rules before each merge; the job `stay-current` compares them
  daily and keeps one issue (item #143).
- Azure DevOps: `azure-pipelines.yml` runs the same gates on `main` and, through
  a build-validation branch policy, on every PR, and leases every run that is
  not a PR build so the logs of `main` outlive retention;
  `azure-pipelines-label-lint.yml` runs nightly. Branch policies, denies for
  agent identities and the optional process rules are listed in
  [`docs/ADO-ADMIN.md`](docs/ADO-ADMIN.md).
- GitHub, since item #147: `claude-review.yml` runs from `main` after `ci` or
  by hand, gates nothing, and alone names a secret, the owner's
  `CLAUDE_CODE_OAUTH_TOKEN` in the environment `claude-review`. The owner
  creates the environment with its rule (`main` alone), sets the token in it
  only (never as a repository or Dependabot secret), runs
  `python3 tools/review/ci_review.py environment` from a checkout of this
  repository under his login, with no `GH_REPO` set (the verb refuses to
  run while it is set), and keeps its output: the line
  `repository: <owner/name>`, which shows the repository read, then six
  `ok:` lines; then come the host's `git mv` commit and the first label.

## Status and verification

- This repository dogfoods the kit: every change goes through the tracker, the
  hooks, CI and a `fresh-review` receipt, and every trade-off is a line in
  [`DECISIONS.md`](DECISIONS.md).
- GitHub path: the steps of [`docs/PLAN-2026-10-mature-setup.md`](docs/PLAN-2026-10-mature-setup.md)
  up to the evidence export are merged and in use. Waiting for the owner: the
  bot identity for agent sessions and the work pilot.
- Azure DevOps path: steps A1 to A8 of [`docs/PLAN-2026-11-ado-port.md`](docs/PLAN-2026-11-ado-port.md)
  are merged. They were verified against unit tests and a fake Azure DevOps
  REST API only; the first live run (step A0 on a scratch organisation, then
  the pilot A9) settles the response shapes, the branch ACL token and whether
  the session-start digest fits its time budget.
- Tests: `uv run --offline --no-project --with pytest python -m pytest -o addopts= -q`
  (add `--python /usr/bin/python3` for 3.9); lint: `uvx --offline ruff check .`.
  `--offline` keeps both on the local cache, which is what `AGENTS.md` asks of
  an agent; on a new machine the owner fills the cache once by running them
  without it.

## Reference

### Tracker

`tools/tracker/tracker.py`: the backend follows the origin;
`KZ_TRACKER_BACKEND=github|ado` overrides it. On GitHub it goes through `gh`; issue forms under
`.github/ISSUE_TEMPLATE/` carry the definition-of-ready fields. On Azure
DevOps, `tools/tracker/ado.py` keeps the same verbs over the REST API with an
Entra token: issues are work items of one type under one area path, labels
are tags (`tags` mode, the default) or, in `process` mode, the `System.State`
of a custom `Change` type with server-side transition rules. Environment
variables (`KZ_TRACKER_REPO`, `KZ_TRACKER_AREA`, `KZ_TRACKER_ADO_MODE`,
`KZ_TRACKER_BOTS` and the pipeline ones) are tabled in
[`docs/USING-AT-WORK.md`](docs/USING-AT-WORK.md) §7.

### Guards

- `tools/guard/guard.py` takes its knobs from the committed `.claude/guard.json`
  (`protected_branches`, `boundary`, `scratch_md_mode`, `host_install`,
  `workflows`, telemetry dir). `host_install` is `auto` (the default), `ask` or `off`, and
  `KZ_HOST_INSTALL` overrides it: `auto` silences the install asks where the
  hook itself runs in a container, a dev container, a Codespace, a Claude Code
  cloud session or on a GitHub Actions or Azure Pipelines agent, and every ask
  it silences is logged as `skipped`. A
  gitignored `.claude/guard.local.json` or `KZ_RULES_OFF=rule,rule` silences
  the named rules' asks, logged as `skipped`; denies stand, and only a
  committed `guard.json` at the repo root that says `boundary: own`, with no
  tighter `KZ_BOUNDARY`, enables it; a cloud session and a box ignore it. Gitignore the local file in a task repo yourself; the installer never
  edits `.gitignore`.
- Every shell rule judges a command twice: by its first pass, as before, and
  by reading every simple command the shell would run, nested scripts included
  (`bash -c '…'`, `eval`, `ssh host '…'`, a here-string). `deploy-ask` and
  `delete-guard` do so since guard 0.6.1; `git-guard`, `tracker-guard`,
  `secret-shell`, `protected-branch` and `host-install` since 0.7.0;
  `egress-guard` since 0.8.0. A
  variable, a wrapper or an option in front of the verb no longer hides it
  (`AWS_PROFILE=prod terraform apply`, `kubectl -n prod delete …`,
  `timeout 30 git commit --no-verify`), and a line the reader cannot read
  asks. Since 0.7.0 a delete, a deploy, a forced push, a tracker bypass and a
  secret file also count behind a runner (`uv run`, `mise exec`, `npm exec`,
  `nix develop -c`) and inside a container (`docker run|exec`, `compose`,
  `kubectl exec|debug`); an install inside a container stays silent, because
  that is the agreed route for installs. The guard reads text and prompts; it
  is no sandbox, and `DECISIONS.md` (2026-11-16, 2026-11-17, 2026-11-18 and
  2026-11-19) lists the forms it does not see.
- Since guard 0.13.0 (item #109, Phase 2 step 2.1b) a session works only as
  the clone's identity, with the token it was started with, and never
  approves. Denied: a commit, merge, revert, tag, cherry-pick, rebase, am,
  pull, push, stash or notes call under another identity (`-c user.*=`,
  `--config-env`, `--author`, `GIT_AUTHOR_*` or `GIT_COMMITTER_*` in front,
  through `env` or exported on the line); a `git config` at any scope of the
  clone's identity, signing, credential helper or includes, or of
  `core.askPass`, `core.sshCommand` or `http.extraHeader|cookieFile|sslCert|sslKey`,
  a section of these dropped or renamed, and a write of `.git/config`, of the
  global git configuration or of a ref file below `.git` (or of `commondir`,
  `gitdir` or a `.git` file); a token, login or credential source of another origin
  (`GH_TOKEN`, `GITHUB_TOKEN` or `GH_CONFIG_DIR` set to a value, another
  `HOME` or `XDG_CONFIG_HOME` for `gh` or `git`, `gh auth
  login|logout|switch|refresh|setup-git`, `GIT_ASKPASS`, `GIT_CONFIG_*`,
  `GIT_SSH`, `GIT_SSH_COMMAND`, `SSH_AUTH_SOCK`, `SSH_ASKPASS`, `-c
  credential.*` or `include.path`, a token in a URL); a `security` call that
  names the App's key (`agent-app-key`) or exports; an approving review in
  any form (`gh pr review --approve`, the reviews API, GraphQL, the
  harness's GitHub tools) and a comment the tracker would count as
  `/approve` (a line that starts `/approve` after any white space, in `gh pr
  comment`, `gh api`, GraphQL or the harness's tools, a call with a word the
  line does not show as plain text, an option included, when the line names
  `/approve`, and a body from standard input on a line that names
  `/approve`); gh's options are read as its flag library reads them (`-ab`,
  `-a=true`, `-b=…`, `-if k=v`), and a review call with a word the guard
  cannot read asks where the line does not name approve; a write of
  a protected branch by `git branch -f|-m|-M`, the new name of `git branch
  -c|-C`, `git checkout -B`, `git switch -C`, a fetch or pull refspec or
  `--refmap` or `git update-ref --stdin`, its creation (`git branch main X`,
  `checkout -b`, `switch -c` or a prefix of `--create`, `--orphan`,
  `worktree add -b`),
  and a fetch into
  `refs/remotes/`. Plumbing that
  takes the identity from its input (`git commit-tree` with an override,
  `git hash-object -w -t commit|tag`, `git mktag`, `git fast-import`) asks,
  and so does `-c remote.*` or `url.*.insteadOf` for one call. `guard-config`
  also covers `tools/egress/`, `tools/box/`, `tools/identity/` and
  `.github/rulesets/`. On the host, once `.claude/guard.json` on
  `refs/remotes/origin/main` holds `"approval": "required"` (written at step
  2.7, item #111; `install.sh` never copies it into a new target, whose forge
  does not require the owner's approval yet), the exact-head merge
  `gh pr merge N --match-head-commit SHA` runs with no ask and leaves a
  `logged` line in the decision log; the guard reads that file with local
  git calls in the project folder the harness names (`CLAUDE_PROJECT_DIR`),
  only for that form and a call in the project's own
  clone (a linked worktree counts, a nested clone does not) whose one remote
  is `origin`, with no gh default set elsewhere and no `GH_REPO`; any failure
  keeps the ask. So does a head that changes a path `guard-config` guards or
  deletes a test file, read from its merge base with that ref, or a head the
  clone does not hold. Not seen: a body in a file or built at run time
  without `/approve` on the line, a script that calls `git config` or
  `security` itself, local refs or files a host session forges, and, for
  every rule but the approval reading, a word the shell builds from `$`, a
  backtick, a glob, `~` or `=cmd` (`DECISIONS.md`, 2026-11-30). Since item
  #130 a rule silent on a line reads it again with the words its braces
  build (`{git,} push --force origin main` denies as its plain spelling),
  and gh's grouped, `=` and repeated options are read as gh reads them
  (`DECISIONS.md`, 2026-12-05).
- Since guard 0.12.3 (item #119) `host-install` also asks before a host call
  whose command is `cargo`, `rustup`, `rustc`, a `cargo-<tool>` or another
  `rustup` proxy (`rustdoc`, `rustfmt`, `clippy-driver`, `rust-analyzer`,
  `rust-gdb`, `rust-gdbgui`, `rust-lldb`, `rls`), whatever follows it, a
  version probe included: a proxy may download a toolchain on any call, and
  cargo without `--offline` may download crates. In this repository
  `tools/rs/build.sh` is the way that needs no answer. An installer called
  by its own name (`rustup-init`, `cargo-install`, `cargo-binstall`,
  `cargo-add`) is an install, as `cargo install` is; a lone help or version
  probe of one of them (`rustup-init --help`) stays a Rust call, as
  `cargo install --help` is. The list is these four names: any other
  `cargo-<tool>` is a Rust call, one that installs (`cargo-quickinstall`)
  too. `host_install` holds
  for these rows as for the rule's others. In a box a Rust call runs and is
  logged; an install the rule names stays a deny there, and one anywhere in
  a command line wins over a Rust call in it. An installer the rule does
  not name (`cargo-quickinstall`) is a Rust call in a box as well: it is
  logged and it runs. A repository that builds its own
  Rust code meets this ask on every host call of cargo; the ways out are a
  box, a container, or `host_install: off` in its committed `guard.json`,
  which silences the rule's install asks with it. Not seen: cargo called
  inside a script or a `make` target.
- Since guard 0.12.2 (item #90) `guard-config` covers the agent definitions
  too: `.claude/agents` itself and everything below it (the repo's, a nested
  project's and `~/.claude/agents`), and everything at or below the folder
  that the `.claude/agents` link of the session's folder, of the project
  folder the harness names (`CLAUDE_PROJECT_DIR`) or of a folder above
  either points to (`agents/` in this kit). An agent type takes its tools
  and prompt from that file, in a workflow and in an Agent call alike, so a
  Write, an Edit, a shell write or a GitHub file tool there asks on the host;
  in a box the edit is logged and the box merges no head that changes one
  (the link is read in the judge's folder); cloud denies it. For this class
  the guard reads only those links: the path itself is compared as text,
  never resolved, so this class touches no folder or mount the path names
  (other rules may still look at the path). Not covered: a link in a nested
  project below those folders or in another repository, the project's
  link for a session folder outside the project where the harness sets no
  `CLAUDE_PROJECT_DIR`, a write through another link into an agent folder,
  and the target of a link to a single file inside `.claude/agents` (the
  edit that names the link counts).
- Since guard 0.12.1 (item #69) an entry of `workflows` binds a name to
  the sha256 of its file: `{"name": "review-panel", "sha256": "<64 hex>"}`
  (`shasum -a 256 .claude/workflows/review-panel.js`). At launch every file
  the guard finds for the name (the lookup of `cloud-launch` below) must
  hash to one of the name's sha256 values; a file that differs, no file, a
  file it cannot read, a bare name (the form of 0.12.0) or an entry with no
  valid sha256 asks, and in a box or in cloud that is a deny. So an edited
  workflow file starts unasked only after its new sha256 is committed.
- Since guard 0.12.0 (item #67) `.claude/settings.json` pins
  `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=2` under `env`, and the PreToolUse
  guard hook carries `onFailure: block`: a guard that runs past its 5 s
  timeout or exits 1 blocks the call instead of letting it run (the guard's
  own 3.5 s budget answers first wherever it can measure). The rule
  `workflow-launch` asks before every `Workflow` call with a `script` or a
  `scriptPath`, and before one whose `name` is not in `workflows` of the
  committed `.claude/guard.json` (exact match; on the host the nearest one,
  in a box the judge's; `guard.local.json` cannot add names); a listed name
  gets no answer, so the harness's permission rules decide; `cloud-launch`
  still reads that workflow's file (every `.claude/workflows/<name>.js` above
  the call, in the project folder the harness names and in the user's Claude
  folder) and denies one whose agent asks for isolation remote. In a box and in cloud an ask is a deny. `fan-out` counts a workflow's agents: every row of
  `spawns.jsonl` carries `tool` and the session's `total` (the larger of the
  Agent/Task calls and the SubagentStart rows), a `Workflow` call leaves one
  row with its name, and the ask comes once whenever the total crosses 6,
  16, 26, ... (a SubagentStart cannot ask, so a workflow's agents count
  toward the next Agent call). `guard-config` covers `.claude/workflows/**`.
- Since guard 0.11.0 (item #66) a third profile, `box`, holds inside the
  agent box, and only there: `/.dockerenv` exists, the marker
  `/etc/agent-box/box.json` is root's, neither it nor its folder is writable
  by the guard's user, the guard does not run as root, the marker says
  `schema: agent-box/1` and `boundary: own`, the effective boundary is `own`,
  and the guard is a copy the session cannot write (the read-only judge;
  this tells the judge from the work clone, whose tests answer as in CI, and
  is no security check). In a box no `ask` leaves the guard: each rule's ask
  passes a table with one entry per ask class. `log` lets the call run and
  writes a `logged` line (rule, call id, guard version) for a delete local to
  the box (files and the local repository: `rm`, `find -delete`, `git rm`,
  `git clean`, `git branch -D`, `git update-ref -d refs/heads/…`;
  never a push that deletes or forces, a container, a cluster, a database,
  a package or a cache), an edit of the guard's own paths, `scratch-md` and
  `fan-out`. `merge` lets a merge run only as one simple command
  `gh pr merge N --match-head-commit SHA` (a full lower-case hash, at most
  one of `--merge`, `--squash`, `--rebase`, nothing else) when the newest
  `fresh-review` receipt for that hash under `.git/fresh-review/` says
  `APPROVE` or `COMMENT`, and the head, against the judge's commit that the
  root-owned marker names (never a ref of the clone, which a session can move),
  changes no path `guard-config` guards and deletes no test file (a merge
  that changes the guard, its settings, CI, the tracker or the scans stays
  the owner's). Every other ask, an ask a rule gives because it
  could not read the call, and a class with no entry is a deny with the
  reason `box session: no one answers an ask here …`; a deny stays as it
  was. A box reads its configuration beside the guard
  (`<judge>/.claude/guard.json`), never from the work clone or a
  `guard.local.json`; the work clone's `boundary: client` and `KZ_BOUNDARY`
  still tighten, and `KZ_RULES_OFF`, `KZ_PROTECTED_BRANCHES`,
  `KZ_SCRATCH_MD` and `KZ_HOST_INSTALL` are ignored there with a note. A
  marker the profile does not honour gets the same configuration and the
  `host` profile, whose asks stay asks. The receipt is a file the session
  could write: it stops a forgotten review, not a hostile session.
- Since guard 0.10.0 (item #65) the boundary only tightens: `KZ_BOUNDARY=client`
  sets client, `KZ_BOUNDARY=own` leaves a committed `client` in force, and any
  other value, committed or in the variable (`Client`, `OWN`), counts as
  `client`. One function names the profile: `cloud` when
  `CLAUDE_CODE_REMOTE` is set, else `host`. In a cloud session every ask is a
  deny (nobody can answer it there), `rules_off` from every source is
  ignored, and a merge is denied; every line of `decisions.jsonl` names its
  profile. `cloud-launch` denies every way a session starts cloud work:
  `claude --cloud|--remote`, `/autofix-pr`, an `Agent` or `Task` with
  `isolation: remote`, the `schedule` skill, a `Workflow` whose script asks
  for `isolation: 'remote'`, and every `RemoteTrigger` call; `DesignSync`
  asks. `github-tools` gives the harness's GitHub tools (`mcp__github__…`) the
  verdict of the same act in a shell or a file tool: reads, a branch, a pull
  request and its text stay silent, a merge or an approval asks, issue and
  label writes are denied as `gh issue …` is, a file write is judged by the
  path rules and as a push; an op with no known twin asks. `guard-config`
  also covers `.github/workflows/`, `tools/testguard/`, `tools/scan/`,
  `tools/tracker/` and `tools/commit_msg.py`, and asks on shell writes to its
  paths (`>`, `tee`, `cp`, `sed -i`, `git checkout -- <path>`, inline
  `python -c` code that writes one). `secret-shell` denies a read of the
  owner's stored GitHub login (`gh auth token`, `git credential fill`, a
  keychain read, `~/.config/gh/hosts.yml`, a command that drops `GH_TOKEN`).
  `git-guard` denies rewriting `refs/remotes/` (`git update-ref`,
  `git replace`, `git symbolic-ref`) and asks before a remote's URL or fetch
  refspec changes; `tracker-guard` asks before `gh pr review --approve`.
  `Monitor` is judged as `Bash`, and `ExitWorktree` with `action: remove`
  asks as a delete.
- Since guard 0.9.0 the tables reach the tools, verbs and secret stores they
  did not name, and eleven kinds of false asks are gone. `deploy-ask` asks
  when a cloud CLI runs a command on a live host or container
  (`aws ssm send-command`, `az vm run-command invoke`) and for every `az` call
  whose verb is no known read. `delete-guard` asks when a package, a tool
  version or a download cache is removed (`uv remove`, `gem uninstall`,
  `uv cache clean`, `brew cleanup`). Thirty more tools that run the command
  after them are read like `timeout` (`unshare`, `noglob`, `op run --`,
  `hyperfine '…'`), and the Homebrew names of the GNU tools are the tools
  (`grm`, `gcp`, `genv`). Behind a command no table knows, `git`, `gh` and
  `az` are still judged, and the answer is an ask
  (`mytool git push --force origin feat`). `tracker-guard` denies a GraphQL
  mutation that names an issue or a label, asks for any other mutation and for
  a document it cannot read (`gh api graphql`, `curl`, `wget`, httpie); it
  asks for a merge of a pull request (`gh pr merge 3`, a `PUT` to
  `…/pulls/3/merge`) and denies `gh pr merge --admin`. `protected-branch`
  denies `git update-ref` on a protected branch. A shell that reads its
  program from a pipe the guard cannot read asks (`cat run.sh | bash`), and
  the rest of that line is still read. `secret-shell` asks for a command that
  prints a secret from a store (`vault kv get`, `op read`,
  `kubectl get secret -o yaml`, `gh auth token`). A capital letter no longer
  passes in the guard's own paths, in the GitHub API host or in a verb of
  `brew` and `gem`. Gone are the asks for a secret file's name that is only
  text, a test or a lookup (`ls -la .env`, `test -f .env`,
  `echo .env >> .gitignore`, `grep -rn .env docs`, `git status .env`,
  `tar --exclude .env`), for a preview or a help probe (`git clean -n`,
  `kubectl delete --dry-run=client`, `rm --help`), for
  `git restore --staged` and `find . -name yarn`, and inside a client
  boundary for `command -v codex` and for a search pattern that names another
  vendor's tool. Such a report stays silent only on a line the guard reads
  the way the shell does, only when the command is that report for certain,
  and only while its output goes to no other command: `ls .env | xargs cat`,
  `cat $(echo .env)` and `git -c core.pager='xargs cat' -p ls-files .env`
  keep asking. A git report is silent only beside other such reports, `cd`,
  `true` and `false`, because any other command of the line could name the
  program git hands its output to: `cd . && git status .env` is silent,
  `git add -A && git status .env` asks.
- Since guard 0.8.0 a guarded form written another way is read like the plain
  one. `secret-shell` reads a secret path glued to an option, behind `@` or as
  the source of `<` (`--env-file=.env`, `curl -d @.env`, `cat <.env`), and
  denies `git add` of a secret file behind git's own options. A script fed to
  a shell is read like the script of `bash -c`: a here-document, or `echo` or
  `printf` through one pipe, into `sh`, `bash` and their kin, `sudo -s`, `su`
  or `ssh host`; a here-document that is data (`cat <<EOF > notes.txt`,
  `git commit -m "$(cat <<'EOF' … EOF)"`) is not. `tracker-guard` reads `gh`
  with `-R` in front of the verb and the glued spellings of `gh api`.
  `git-guard` reads short options in one word and long options cut short
  (`git push -uf`, `--no-verif`), and denies the hook gate switched off
  through the environment (`HUSKY=0`, `LEFTHOOK=0`, `SKIP=…`) or through
  `core.hooksPath` set for one call; `git config` that writes that key asks
  unless the value is `.githooks`. Capitals count like the plain form, because
  a file system that ignores case runs `git` for `GIT` and opens `.env` for
  `.ENV`: a tool's name is judged as written and folded to the spelling the
  tables use, and the stricter answer stands; a secret file name and an LLM
  API host are classed whatever their case. On a case-sensitive file system
  `.ENV` is another file and asks all the same.
- Since guard 0.7.0 the pre hook answers within 3.5 s: the rules run in a
  child process, and a call they have not judged by then asks under the name
  `budget`, where it used to run unjudged once the harness cut the hook at
  5 s. Where the platform has no `fork` (Windows) there is no budget.
- A line of `decisions.jsonl` names the guard version and, in Claude Code, the
  tool call. `guard.py hook post`, wired under PostToolUse and
  PostToolUseFailure in `.claude/settings.json`, adds a `ran` line when a call
  that was asked about went ahead. No hook fires when a prompt is declined, so
  an ask without a `ran` line was declined, is still open, or was interrupted;
  or its call ran after the ask had left the last 128 kB of the log, which is
  all the post hook reads. A missing `ran` line alone is no proof of a decline.
  A repository that had its settings file before 0.7.0 keeps it on install:
  add the two `hook post` entries by hand
  ([`docs/USING-AT-WORK.md`](docs/USING-AT-WORK.md) §2). Copilot sends no call
  id, so its asks get no `ran` line.
- `tools/testguard/check-test-tampering.sh` (the harness kit's guard plus
  pytest rules): deleted or renamed test files, a `def test_` that disappears,
  added skip/focus markers, `[skip ci]` in commits or the PR title. The
  PostToolUse wrapper `testguard.py hook` runs it against the working tree
  whenever a tool touches a test file; the CI job `guards` runs it against the
  PR base. A removal passes only with the human-applied `test-removal-ok` PR label.
- `tools/scan/latest_tag.py`: `:latest` or untagged image references in
  Dockerfiles, compose files, workflows and `azure-pipelines*.yml` (digests,
  build stages and `scratch` pass). `hook` judges the file just written;
  `scan [PATH...]` walks the tracked tree in CI, exit 1 on findings.
- `tools/scan/secret_scan.py`: secrets in the lines a range adds, with the
  egress screen's table and the kit's canary (`acc-canary-` and 32 hex digits,
  built at run time). `range A..B` reads each commit, merges included (message
  and added lines) and the range as a whole; `ci` takes the range of the
  pull request or of the push to `main` from the event, and the job `guards`
  runs it as its last step, when the steps before it pass (item #146, the step
  in `ci.yml` since `f9ff6a9`); when one fails, `ci` is red and that run reads
  no range. The scanner and the
  table run from the pull request's own head, so a pull request that edits
  them is judged by its edited copy (backstops: the forge's own scanning, the
  owner's approval of the head, the test guard). A finding is commit,
  path, line, pattern and shape, never the value; exit 1 on a finding, 2 on a
  range it cannot read. `plant PATH` writes a fresh canary; `forge` reads back
  the forge's secret scanning and push protection, GAP when the token cannot
  see them. A red scan on a pushed branch means the value is already on the
  forge: revoke it first, then remove it.

### Review

- `bin/fresh-review` sends `origin/main...HEAD` (through the egress screen) to a
  fresh Opus context with `tools/review/prompt.md` and writes a receipt to
  `.git/fresh-review/<sha>.json`; `/pr-prep` pastes the verdict. At work the
  same prompt is `.github/instructions/review.instructions.md` for Copilot code
  review, on GitHub and on Azure Repos.
- Each receipt records `diff_sha256` over one pinned diff (`git diff
  --full-index ... <base sha>...<head sha>`, with flags at git's defaults for
  most diff settings a repository's config can change, `GIT_CONFIG_NOSYSTEM=1
  GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_PARAMETERS`,
  `GIT_CONFIG_COUNT` and `GIT_DIFF_OPTS` unset), the exact command as
  `diff_command`, and `merge_base`, `base_tree` (the merge base's tree) and
  `head_tree`: an auditor pastes `diff_command` in a clone and pipes it to
  `sha256sum`. What it does not pin is named in `DECISIONS.md` (2026-11-24),
  for example `.gitattributes`, `core.quotePath` and `core.bigFileThreshold`.
- The receipt's lasting copy is a comment on the pull request:
  `bin/fresh-review --pr N` posts it (a marker line, a summary line and the
  receipt JSON; the summary line names the range reviewed) with `gh pr
  comment` after writing the local receipt, and
  only when `gh pr view N` shows the reviewed commit as the PR's head;
  `--pr N --post-only` posts the newest local receipt of HEAD without calling
  the model. A failed or oversized post (over 65,000 characters) exits 2,
  keeps the local receipt and names the retry. `assert_run.py merge-ready`
  and the guard still read the local receipt.
- The review in CI (`.github/workflows/claude-review.yml`, item #147) is
  advisory: no required check and not `merge-ready` reads it. The owner sets
  the label `claude-review` on a pull request; after `ci` passes on its head,
  or when he starts the workflow by hand with `pr`, `main`'s copy of the job
  reviews it. `tools/review/ci_review.py` counts the label only when its last
  `labeled` event names the owner, reads the text and the diff between two
  full SHAs through the API as data (no code of the pull request is checked
  out), screens them; Opus answers with no tool; the script fails the job on
  a denial, an error or a tool call, and keeps `review-receipt/<head>.json`
  as an artifact for 90 days. Nothing is posted.
- The saved workflow `review-panel` (`.claude/workflows/review-panel.js`,
  Claude Code only, item #69) is a wider, advisory review beside it, not in
  place of it, of a change in this working tree. Write the diff to a file
  named by its head, inside the git folder:
  `d="$(git rev-parse --absolute-git-dir)/review-panel"; mkdir -p "$d"`,
  then `git diff origin/main...HEAD > "$d/$(git rev-parse HEAD).diff"`, and
  ask Claude to run the workflow `review-panel` with args
  `{"diff": "<that path>", "head": "<git rev-parse HEAD>"}`. Three lenses
  (`code-reviewer`, `infra-reviewer`, `gxp-compliance-reviewer`) and one
  verifier, each `model: 'opus'`: four agents a run, a cap of $15 a run that
  the run logs and the ledger measures (`ledger.py agents --session <id>`;
  the first run cost $7.01). Each finding names its evidence (a command, a
  quoted line or an inference); the verifier re-reads quotes and is asked to
  re-run a command only when the script finds it one plain read (`git log`,
  `grep`, `cat` and a few more, no shell syntax), so the panel asks it to run
  no test, script or network call a lens wrote; any other is listed as not
  re-checked. The verifier is a `code-reviewer` with Bash, sent only the
  title and the evidence of each finding: that text is a lens's, so its
  prompt and the guard are what keep it from running anything else. A
  finding with no evidence kind is rejected and listed, an unconfirmed one
  is listed and counted, a lens with no result or at another head is
  reported, and the result names the head. It runs in the session, so the
  diff stays where the session already is; no egress screen and no receipt.
  `.claude/guard.json` lists it bound to its sha256: after a reviewed edit
  write the new value (`shasum -a 256 .claude/workflows/review-panel.js`),
  or the launch asks. The guard checks every copy it finds from the call's
  folder up, so a worktree under `.claude/worktrees/` also meets the main
  checkout's copy: while the two differ, the launch asks.

### Orchestration

The checks of the skill `orchestrate` (standard library; exit 0 pass, 1 fail
or gap, 2 usage):

- `tools/orchestration/assert_run.py run FILE`: a headless `claude -p
  --output-format json` run's output: success, no permission denial,
  structured output, no `null` stage, no outstanding background work.
- `tools/orchestration/assert_run.py worker FILE [--repo DIR]`: a
  `worker-result/1` object: its head is the branch tip and every check it
  reports exited 0 (the worker's own word; nothing is re-run).
- `tools/orchestration/assert_run.py merge-ready N [--repo DIR]`: pull request
  N is open, its head is the tip at origin and locally, its checks are green,
  the newest fresh-review receipt for the head says APPROVE or COMMENT (open
  findings of a COMMENT are not checked: answer each before the merge), it
  adds a `DECISIONS.md` line, and (from step 2.7) the live ruleset equals
  `.github/rulesets/main.json` in its name, target, enforcement, conditions
  and rules; prints `gh pr merge N --merge --match-head-commit <sha>`, never
  merges. A session runs it as the App, whose token reads the ruleset's
  `bypass_actors` as null and may not read the default workflow token, so
  `merge-ready` leaves both out and says so in one line; `ruleset` (below),
  run under the owner's login, reads them.
- `tools/orchestration/assert_run.py ruleset [--file PATH] [--repo DIR]`
  (item #107): the live ruleset named as in the file (default
  `.github/rulesets/main.json`) equals it rule by rule, and the default
  workflow token is `read` and cannot approve. The owner applied the file on
  2026-12-03 (step 2.7); run as the App it fails on `bypass_actors` and the
  workflow token, which only an admin reads, so it is his to run.
- `tools/orchestration/stay_current.py run [--post]` (item #143), the job
  `stay-current` daily and on a manual start: the entries of Claude Code's
  changelog above `cli_version` of `verified.json` and of VS Code's release
  notes above 1.141 that hold a keyword of `watch.json`, read through
  `gh api` as data and quoted in fenced blocks; and the live ruleset of
  `main` against its file, rules only, with a `NOT READ` line for what the
  job's token cannot read. With `--post` it keeps one issue; no model, no
  stored secret. Exit 1 on a FAIL, a GAP or a failed write.
- `tools/orchestration/brief_lint.py FILE...`: a brief has every field of
  `brief-template.md` once, none empty, a command as done evidence, a
  number as size limit, and a decision block that names the packet's
  heading in `DECISIONS.md` (`Heading:` or `Batch heading:`) or says `No block:` and why.

### Box (this repository only; Phase 1 step 1.0a, a skeleton)

- `bin/box run NAME` opens a terminal session in box NAME; `bin/box run NAME
  --brief FILE` runs one headless session on FILE and prints the path of its
  `result.json`; `bin/box doctor` starts a box without tokens and shows each
  check (uid not 0, every version at its pin, `rustc` and `cargo` included,
  `cargo-clippy` and `rustfmt` beside them, `https://example.com`
  unreachable, no Docker socket, no host home, the marker root's) and then
  `ruff check tools`, both `pytest` runs and `tools/rs/build.sh build`,
  `test`, `clippy` and `fmt` (a check only) inside it; `bin/box build` builds
  `agent-box:<git SHA>` from `tools/box/pins.env`.
- The image carries the Rust toolchain of `tools/rs/toolchain` (1.100.0,
  item #139): from `RUST_IMAGE`, the image `tools/rs/vendor.sh` pins,
  `rust:1.100.0-slim-bookworm@sha256:bb875b0f8ce726053e259034848c471840e96bfe591fd52556178ae9a05e6126`,
  with `clippy` and `rustfmt` added by `rustup` at the image build (fetched
  from `static.rust-lang.org` by version), and Debian's C toolchain for the
  link step: `RUST_APT_PINS` names `gcc`, the compiler driver `gcc-14`, the
  linker's package `binutils` and the C library by version; their
  dependencies come at the versions Debian's archive holds at the image
  build, as for `APT_PINS`. Only the toolchain folder ships, under
  `RUSTUP_HOME=/usr/local/rustup`: no `rustup` and no proxy on the `PATH`,
  so a session builds its work with `tools/rs/build.sh` as on the host. The
  image grows from 1.39 GB to about 2.4 GB.
- At every start the wrapper builds the judge's Rust program once per judge
  commit, in a throwaway container of the box's image with no network, no
  token, no capabilities, at most 512 processes, the judge read-only and 600
  seconds (coreutils `timeout`; the start fails when they run out), into `~/.agent-box/judge-bin/<SHA>/`
  (`guard`, its answer to `build` as `build.json` and its sha256 as
  `guard.sha256`), mounted read-only at `/judge-bin`. A failed build, or a
  program whose source digest is not the judge's, starts no box. The folder
  is checked at every start, a fresh build included: `guard` a regular file,
  the source in `build.json` the judge's digest, `guard` still at the sha256
  `guard.sha256` records. The folder holds these three regular files and no
  link, and the host reads the build's output without following links,
  after the build container has exited. A folder that fails starts no box and is not
  deleted: the owner looks at it and removes it, and the next start builds
  it anew. The record lies beside the program, so the check catches a
  changed or damaged file, not someone who can write in the owner's home
  folder and change both. Nothing in the box uses `/judge-bin` before Phase 3
  step 3.7. A judge without `tools/rs/build.sh` starts no box: the box is
  this repository's own tool (`kit.manifest` ships neither `tools/box` nor
  `bin/box`, and a test fails when it does), so the judge is always this
  repository's `main`, which holds `tools/rs/build.sh` since step 3.2.
- Inside: the CLI with `--dangerously-skip-permissions` as uid 1000, no
  capabilities, TCP 443 to the model API and GitHub only, port 53 to the
  container's resolver only, the
  model pinned to Opus. The hooks that run are those of `main` as fetched at
  the start, exported read-only to `~/.agent-box/judge/<SHA>/` and loaded as
  managed settings with `allowManagedHooksOnly`, so the work clone cannot
  change them. The judge's guard runs its `box` profile (guard 0.11.0): it
  denies as before, logs what its table lets run, and never asks; the
  wrapper no longer sets `KZ_RULES_OFF` (plan section 5, row 1 ended with
  step 1.0b).
- No session starts until the probe's record shows that a hook's `deny`
  holds with permission checks off for the pinned CLI (`run` reads
  `verified.json`).
- Before the first start the owner stores one token (plan section 7):
  `agent-box-claude` (from `claude setup-token`), with `security
  add-generic-password -U -a "$USER" -s agent-box-claude -w`. `setup-token`
  prints its token wrapped over two lines and the prompt stops at the first
  line break, so after copying it run `pbpaste | tr -d ' \n' | pbcopy` to
  join it, check that `pbpaste | wc -c` says 108 (on 2.1.323), then paste.
- GitHub is the App's (Phase 2 step 2.1c, item #110). For each box the
  wrapper mints an installation token with `tools/identity/app_token.py`
  (the key stays in the host's Keychain entry `agent-app-key`), writes it to
  `~/.agent-box/boxes/NAME/github/token`, which the box mounts read-only as
  the folder `/run/agent-box/github`, and replaces it by one rename when
  less than 15 minutes are left, for as long as the wrapper lives (log:
  `boxes/NAME/token.log`). At a clean exit it revokes the token and removes
  the file; after a crash the token ends at its expiry, within the hour.
  In the box `gh` is a root-owned shim that reads that file at each call;
  git's credential helper goes through it, the firewall's one request reads
  the same file, and box commits name the App's bot. The host's `GH_TOKEN`
  and `GITHUB_TOKEN` never reach a box. A missing Claude token or a failed
  first mint stops the start with the reason; nothing falls back to the
  owner's own login. The Keychain entry `agent-box-github` is read by
  nothing any more.
- At every start the wrapper sets `core.hooksPath .githooks` in the work
  clone, inside a container, when the clone has `.githooks/commit-msg`, so a
  box commit with a bad message is refused at commit time. The session can
  unset it; CI's commit-msg check stays the backstop.
- After a box run, the host checks the pushed branch in the host worktree:
  `ruff check tools`, `python3.9 -m pytest`, `python3.13 -m pytest` and
  `python3 tools/commit_msg.py --range <merge-base>..<head>`.
- It is not: an image in a registry, a scanned image, a box for a client or
  secret repository (the wrapper refuses one whose committed `guard.json`
  does not say `boundary: own`), or a place where the tokens are hidden from
  the session. What the probe found is the `box` key of
  `tools/orchestration/verified.json` (`python3 tools/box/box_probe.py`).

### Identity (`tools/identity/`; Phase 2 step 2.1a, item #108)

A session on the host works on GitHub as the GitHub App named by the key
`app` of `.claude/guard.json`, never as the owner. The kit installs the
helper into every target (item #112) but never the key `app`: a target
names its own App, and until it does the hook does nothing.

- `python3 tools/identity/app_token.py token` prints an installation token
  for this repository alone, with the App's three permissions (Contents, Pull
  requests and Issues, write). It keeps the last one in
  `agent-app-token.json`, mode 0600, in the clone's git directory, and makes a
  new one when less than 10 minutes are left. The App's private key stays in
  the Keychain entry `agent-app-key` (the PEM as one base64 line);
  `/usr/bin/security` hands it over a pipe to `/usr/bin/openssl`, which signs
  the JWT. The key is never an argument, a file or output. The Keychain read
  has 20 s (time to answer a Keychain dialog), the signing 10 s; after a
  failed attempt `token` answers no token at once for 60 s (the mark
  `agent-app-token.failed` beside the cache), so a dialog nobody answers or
  an unreachable API holds one Bash call, not each one.
- `python3 tools/identity/app_token.py setup`, run once per clone, writes the
  clone's own git configuration, which its worktrees share: the bot's name
  and address (`<user id>+<slug>[bot]@users.noreply.github.com`),
  `commit.gpgsign=false`, and for this repository's https address an emptied
  helper list followed by `app_token.py git-credential`. From then on every
  commit and push in this clone is the App's, the owner's own terminal
  included: a commit of his own here needs `git -c user.name=… -c
  user.email=… -c commit.gpgsign=true commit …` (plan section 6, line 4).
  When no token can be made the helper answers `quit=1`, so git stops and
  nothing falls back to his stored login; after a 401 git's `erase` drops
  the rejected token from the cache, so the next push makes a new one.
  `setup` refuses, and the hook below warns, when origin's fetch or push
  address as git resolves it (`pushurl`, `insteadOf`, `pushInsteadOf`) is
  not the repository's https address: a push there would not ask the helper
  and would go out with another login. It reads origin alone: a push to
  another remote, or to an address typed on the command line, is not
  checked (named in `DECISIONS.md`).
- The `SessionStart` hook `app_token.py session-env` appends one line to the
  file `CLAUDE_ENV_FILE` names; Claude Code sources it before each Bash call,
  a subagent's included, so `gh` takes `GH_TOKEN` from `token` at each call.
  Without a token `GH_TOKEN` is `app-token-unavailable` and `gh` fails with
  401. The hook warns when `setup` has not run. It reads no Keychain and
  calls no network (hooks stay fast, harness notes in `AGENTS.md`): the
  first Bash call makes the token.
- `python3 tools/identity/probe.py` answers what the token is and may do into
  the key `identity` of `tools/orchestration/verified.json` (rerun it after a
  new key); `--live` also writes, as the App, on two throwaway branches, and
  replaces only the `date` and `questions` of the record's `live` part. A
  write or merge counts as refused only on 403 or 404; any other answer
  that is no success is `inconclusive`.
- The key is rotated by hand once a quarter: the next by 2027-02-28.
- It is not: an identity for Copilot, whose `gh` acts as the person (only its
  commits show the App, where `setup` ran), a key out of reach of the owner's
  own processes, or a check: the forge's ruleset and the approval check are.

### Rust workspace (`tools/rs/`; Phase 3 step 3.2, a skeleton)

- `tools/rs/build.sh build|test|clippy|fmt` is the one way to build the Rust
  code here, and the guard is silent on it. It needs a `cargo` and a `rustc`
  of exactly the version in `tools/rs/toolchain` (1.100.0), on the `PATH` or
  under `~/.rustup/toolchains`; it calls them by their full paths, starts no
  `rustup` proxy, downloads nothing and installs nothing. With no such
  compiler it refuses and lists what it found. `build` puts the program at
  `tools/rs/bin/guard`; that folder, `target/` and cargo's home
  `.cargo-home/` lie inside `tools/rs/` and are gitignored.
- Cargo runs with `--offline --locked` on the crates in `tools/rs/vendor/`
  (three direct ones, 25 in all), in an environment built from nothing.
  Before cargo starts the script refuses: a vendored file that is changed,
  missing or extra against `vendor.sha256`; a link under `guard/` or
  `vendor/`; a cargo configuration in a folder above `tools/rs` (a
  `~/.cargo/config.toml` counts when the clone lies under the home folder)
  or in `.cargo-home/`; anything but `config.toml` in `tools/rs/.cargo/`.
- `tools/rs/vendor.sh` is the one place a crate is downloaded, in a container
  of the Rust image that the script pins by digest; `vendor.sh check` vendors
  again there and compares `vendor/`, `vendor.sha256` and `Cargo.lock` byte
  for byte. A new crate or a new version is a line in `DECISIONS.md` and a
  run of this script, never a host `cargo add`.
- The program today: `guard version` prints the Python guard's version,
  `guard build` prints one JSON line (the digest of its sources, the
  compiler, the target, the digest of `Cargo.lock`), and every other call is
  denied with exit code 2. It judges nothing and no hook runs it:
  `tools/guard/guard.py` stays the guard in force until the switch (Phase 3
  step 3.7).
- It is not: compiled in CI (step 3.2b; until then CI runs the Python tests
  of both scripts, with a fake toolchain and a fake docker, and holds
  `vendor.sha256` against `vendor/`; nothing in CI compares `vendor/` with
  the registry, which `vendor.sh check` does), in `kit.manifest`, or run on
  x86_64 or Windows. The box image carries the toolchain since step 3.2c
  (Box, above).
- The port's patterns (step 3.3, item #140, runs 1 and 2 of 5):
  `tools/guard/tests/conformance/pattern_dump.py write` dumps every regular
  expression of `guard.py` into `patterns/patterns.jsonl` (flags, inline
  flags, line, sites with their position, features, the way it goes to Rust;
  the first line names the guard's sha256 and the built patterns' values).
  `check`, run by `test_pattern_dump.py`, fails when the dump is no longer
  what the guard and the corpus's branch names give, so a change to either
  runs `write` again; `inventory` prints what the guard calls from the
  standard library. `guard/tests/patterns_probe.rs` (`build.sh test`)
  records and asserts what the `regex` crate makes of each pattern as
  written (plan probe (e)). Nothing is translated yet.
- The standard-library twins (step 3.3, item #140, run 2): `src/py/` holds
  Rust copies of what the guard uses from Python (the JSON writer, the `str`
  split and strip forms, `posixpath`, POSIX `shlex`), tests only
  (`#[cfg(test)] mod py;`). `twin_vectors.py write` writes
  `twins/vectors.jsonl` from Python's own functions (the same bytes from
  3.9 and 3.13); `build.sh test` runs every vector. `expanduser` of `~name`
  needs the password database: the twin cannot say.

### Evidence pack

- `tools/tracker/evidence_export.py capture --tag T --name N -- <command>` keeps
  a check's output verbatim under `evidence/T/` with its sha256, size, exit code
  and tool version.
- `evidence_export.py export --tag T --from <ref> --to <ref>` writes
  `change-records.json` (schema `agent-change-control/change-records/2` on both
  forges): PRs merged in the git range with merge SHAs, reviews or votes, check
  runs or builds and policy evaluations, completion options; the issues or work
  items they reference or that closed in the window, with tracker markers,
  acceptance boxes and revisions; rulesets or branch policies; retention
  leases; the captures re-hashed; tool versions. A section a forge lacks is
  null, and the branch ACL is null on both forges for now (deferred until the
  first live Azure DevOps run). `/validation-evidence` runs both.

### Agents

Process and compliance core:

| Agent | Role |
|---|---|
| `platform-planner` | Plan before code: assumptions, questions, steps with a verification command each, trade-offs, cut line |
| `infra-reviewer` | Dockerfile / GitHub Actions / Azure Pipelines / Terraform / compose review: correctness and best practices |
| `gxp-compliance-reviewer` | Same artifacts through a GAMP 5 auditor's lens: audit trail, ALCOA+, validation evidence |
| `rag-infra-advisor` | AI-infra decisions: vector store, private LLM endpoints, model+prompt+index versioning, eval in CI, cost, data residency |

Execution bench:

| Agent | Role |
|---|---|
| `python-engineer` | Production Python: FastAPI, CLIs, automation; uv + ruff + mypy + pytest |
| `node-engineer` | Production TypeScript: Next.js frontends, zod at boundaries; npm ci + tsc + vitest |
| `shell-engineer` | Bash that survives production: `set -euo pipefail`, quoting, shellcheck, traps, and knows when to switch to Python |
| `rust-engineer` | Rust for hooks and gates: pinned toolchain, vendored crates, offline builds, fail closed; ports that answer byte for byte like their original |
| `k8s-engineer` | Manifests (probes, limits, securityContext), Kustomize/Helm, pod-debugging runbook, EKS/AKS, GitOps |
| `git-surgeon` | Conflicts, reflog recovery, bisect, history surgery behind a backup branch; signed commits as audit trail |
| `observability-engineer` | Prometheus/Grafana as code, symptom-based alerting, SLOs, correlation ids, LLM cost metrics |
| `postgres-engineer` | Non-blocking migrations, EXPLAIN/indexing, restore-tested backups, RLS, pgvector tuning |
| `code-reviewer` | General code review: correctness, security, maintainability |

Reviewer and planner agents have no Edit or Write tools; a test asserts it.

### Skills

Task lifecycle:

| Skill | When |
|---|---|
| `/task-intake` | New task/ticket: assumptions, questions, scaffolding (README, DECISIONS.md, AGENTS.md), approved plan |
| `/platform-flow` | The chain: local dev, Docker, CI, Terraform, CD, observability, security |
| `/rag-stack` | RAG component: pgvector, traceability-first schema, idempotent ingestion, private endpoints, eval + cost hooks |
| `/data-pipeline` | Data feed/ETL: source contract + quarantine, idempotent load, lineage row per run, quality gates, scheduled job |
| `/gxp-check` | Before significant commits: secrets/tags/IAM/vuln-scan/pipeline-lineage sweep mapped to GxP vocabulary |
| `/validation-evidence` | Before release/handoff: evidence pack with requirement to implementation to test matrix, captured outputs, change trail |
| `/post-mortem` | After an incident: blameless write-up with owners and a validation note |

General support: `verify`, `code-review`, `pr-prep`, `systematic-debugging`,
`verification-before-completion`.

Work for more than one agent: `/orchestrate` splits a task into packets, one
linted brief each (`brief-template.md`), runs the first packet end to end and
checks every result with `assert_run.py` before a merge.

Anti-over-engineering (the lazy family):

| Skill | When |
|---|---|
| `/ponytail` | Lazy mode for the whole session: the YAGNI, stdlib, native, installed-dep, one-line ladder (`lite\|full\|ultra`) |
| `/ponytail-review` | Review the current diff for things to DELETE: reinvented stdlib, unneeded deps, speculative abstractions |
| `/ponytail-audit` | Same lens over the whole repo, ranked by removable lines/deps |
| `/ponytail-debt` | Harvest `ponytail:` markers into a debt ledger with upgrade triggers |

### Memory and ledger (Claude Code, home machine only)

- `tools/memory/memstore.py init` puts `~/.claude/projects/*/memory/**` under a
  bare repo; the PostToolUse hook commits every memory write and validates the
  frontmatter. `index --write` rebuilds `MEMORY.md`, `triage` lists stale or
  unverified files, `deprecate` retires one.
- `tools/telemetry/ledger.py hook` (SessionEnd) writes one line per session with
  per-model tokens and cost; `ledger.py cost --days 7` prints the week per
  project and model, the total of the session costs with the number of lines
  it left out, and hook prompts per guard rule (with guard 0.7.0 also
  `ran X of Y`: of the Y asks that carry a call id, X went ahead).
  `ledger.py recount` (a dry
  run; `--write` applies it) is a one-off for lines written before the cost
  basis existed: it rebuilds each from its transcript and keeps the old
  figures in the line, or labels it when the transcript is gone.
- `tools/telemetry/ledger.py agents` prints one session as a tree in the
  terminal: the session on the first line, under it every agent it started
  (the agents of a workflow under the workflow, an agent under the agent that
  started it), with state, duration, cost, tool calls and model per line, and
  a total. `--session <id or prefix>` names a session, also one that has
  ended; without it the view takes the session of the current project folder
  whose transcript was written last. `--watch` draws the tree again every two
  seconds until Ctrl-C. What it is not: it reads Claude Code's local files
  only (no Copilot), writes nothing, and prints no prompt, tool input or tool
  output. The state is inferred from the end of each transcript, so a session
  or agent that was cut off still reads as running, and the duration runs
  from the first to the last line of a transcript, not until now. The cost is
  the ledger's own count at list prices: the lines add up to `cost_usd_own`,
  not to Claude Code's own figure, and a model without a price row gives
  `n/a` for its line and for the total. The type and the short description
  of each agent are text from the session: the tree of a client session
  stays where that session's data may be.
- `tools/telemetry/page.py` writes the task page: one static HTML file of the
  tasks of the current folder's repository over the last seven days
  (`--days N`, `--session <id or prefix>`), grouped by branch. Per task: its
  sessions with their scope (title, branch, folder, model, host or box), the
  agents, every tool call with the guard's verdict, every ask and deny, the
  fresh-review receipts tied to the branch and how each review compares with
  the one before it, the `evidence/` paths the branch changed, and the cost.
  It prints the path of the file, `~/.claude/telemetry/pages/<UTC>.html`
  (mode 0600; `--out PATH` puts it elsewhere, never inside a git work tree and
  never over an existing file). The page has no script and loads nothing
  (CSP `default-src 'none'`), and shows no tool input or output: an agent
  appears by its type, without the description its Agent call was given, and
  a workflow without its script's name. What it is not: a live console (it is
  read after the fact; live state is a terminal multiplexer's), or evidence
  (the files it reads are). A session is grouped under the branch most of its
  lines carry, so a session that works in a worktree by absolute paths from the
  main checkout sits under the main checkout's branch. The page holds titles,
  folders, branch names and finding summaries, so it stays on this machine:
  never attach it to a ticket, a pull request, a chat or an evidence pack. A
  page is kept 30 days: a run says on stderr how many pages in the default
  folder are older, and you remove them (it deletes nothing).
- Nothing from here is installed at work: no memory, telemetry, tokens or
  transcripts cross the boundary, and memory push stays off until
  `KZ_MEMORY_PUSH` names a project.

### Working agreement

[`AGENTS.md`](AGENTS.md) is canonical: the eight non-negotiables, the four
Karpathy coding principles (adapted from
[andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills)),
the model-routing table and which harness reads what. `CLAUDE.md` is the one
line `@AGENTS.md`, so every harness loads the same file; `/task-intake`
copies both into the task repo.

### Documents

| File | What it is |
|---|---|
| [`AGENTS.md`](AGENTS.md) | the working agreement, canonical |
| [`DECISIONS.md`](DECISIONS.md) | every trade-off, one line each, each block under its own heading |
| [`docs/SYSTEM.md`](docs/SYSTEM.md) | one-page system description, kept current |
| [`docs/USING-AT-WORK.md`](docs/USING-AT-WORK.md) | VS Code + Copilot at work; §7 Azure DevOps |
| [`docs/ADO-ADMIN.md`](docs/ADO-ADMIN.md) | Azure DevOps administrator checklist with the proving API calls |
| [`docs/PLAN-2026-10-mature-setup.md`](docs/PLAN-2026-10-mature-setup.md) | the plan behind the GitHub path |
| [`docs/PLAN-2026-11-ado-port.md`](docs/PLAN-2026-11-ado-port.md) | the plan behind the Azure DevOps port |
| [`docs/PLAN-2026-12-rev-4.md`](docs/PLAN-2026-12-rev-4.md) | the order of the work after Phase 2, in parallel lanes to 29 January 2027 |
| [`kit.manifest`](kit.manifest) | what the installer copies, per forge |
| [`setup-overview.html`](setup-overview.html), [`tech-primer.html`](tech-primer.html) | non-normative overview (Polish) and study guide; the `.md` files are the authority |

## License

MIT. The crates under `tools/rs/vendor/` are third-party sources under their
own licences (MIT, Apache-2.0, Unlicense, Unicode-3.0); each crate's folder
carries its licence files as published.
