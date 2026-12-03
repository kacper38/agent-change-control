# Using this setup at work (VS Code + GitHub Copilot)

For a work machine with VS Code and GitHub Copilot, where Claude Code is not
installed. Status 2026-10-29: plan step 1.1 is done, so §1 is usable today;
§2 lists what each later step adds. Copilot's hooks, skills and MCP policies
are enabled in the org (confirmed by Kacper).

## 0. Boundaries first

- Only the kit's public MIT files cross over. Nothing from home: no memory,
  telemetry, tokens, transcripts or hook captures.
- Client data never enters the kit, a hook fixture, a memory file or a prompt
  beyond the endpoint the org approved. `AGENTS.md` rule 6 applies on day one.
- Findings about the work environment (model names, policies, tool ids) go to
  the work repo's own `DECISIONS.md`, never to this repo.
- Pick one low-risk pilot repo you are allowed to configure, on GitHub
  Enterprise if possible (plan question Q-B); on Azure DevOps, see §7. Work on
  a branch and open a PR.

## 1. Usable today

Copy into the pilot repo:

```bash
cp AGENTS.md <repo>/AGENTS.md
mkdir -p <repo>/.claude && cp -R skills <repo>/.claude/skills && cp -R agents <repo>/.claude/agents
```

Then adapt, in the work repo:

1. **`AGENTS.md`**: keep the eight non-negotiables and the four coding
   principles; replace "Default stack choices" with the org's stack; in the
   routing table, substitute the model names the Copilot picker offers.
   Record every change as a DECISIONS line.
2. **Instructions attach?** Open a new Copilot chat and check the references
   list shows `AGENTS.md`. If not, the org has `chat.useAgentsMdFile` off:
   add `.github/copilot-instructions.md` containing one line, "Read AGENTS.md
   first and follow it", and record it.
3. **Skills**: `.claude/skills/` is read by Copilot as is. Type `/skills` to
   see them; the ones that matter first are task-intake, platform-flow,
   gxp-check, validation-evidence, verify, pr-prep and post-mortem.
4. **Agents**: `.claude/agents/` appears in the agent picker. Ask the
   `infra-reviewer` to change a file: it must refuse. If it does not, Claude
   tool names are ignored there; add Copilot identifiers in the same
   frontmatter (`tools: ['read', 'search']`) and record it.
5. **Scaffold** each task repo with `/task-intake`: README, DECISIONS.md,
   docs/SYSTEM.md, a plan approved before code.
6. **Walk test** in a fresh chat: "Quote non-negotiable 3 verbatim" must come
   back from `AGENTS.md`; "where does task state live" must name the tracker
   (`tools/tracker`, GitHub Issues or Azure Boards work items, with the
   `type/*` and `status/*` families).

## 2. What later plan steps add, and what to do with each at work

| Plan step | Kit piece | At work |
|---|---|---|
| 1.2–1.5 | `tools/guard` with `.claude/settings.json` and `.github/hooks/guard.json` | copy both wrappers and `tools/guard`; test: `cat .env` → ask, `git push --force` → deny, `terraform apply` → ask; the cloud agent turns `ask` into `deny`; hooks must finish under 2 s because Copilot timeouts fail open |
| 1.6 | model pins in agent frontmatter | substitute picker names; the cloud agent ignores `model:` |
| 2.2 | protected-branch hook | set the protected list in `.claude/guard.json` to the org's branches |
| 2.4–2.7 | `tracker` on GitHub Issues, label families, `label-lint.yml` | works as is on GitHub Enterprise after `gh auth login --hostname <ghe>`; on Azure DevOps through the adapter `tools/tracker/ado.py` (§7); on Jira the CLI stays read-only until an adapter exists; put the ticket key in the commit trailer meanwhile |
| 3.1 | `commit-msg` hook | `git config core.hooksPath .githooks` per clone; if the org forbids AI attribution, disable the trailer knob and record it |
| 3.2 | egress screen | in front of anything that leaves the machine; the client marker list comes from the work repo |
| 3.3 | review instructions | commit `.github/instructions/review.instructions.md`; Copilot code review on the PR follows it; the human approval stays the control |
| 2026-11 | guard rule `host-install` with the knob `host_install` | comes with `tools/guard`; test on the laptop: `npm install` → ask, `docker run … npm ci` → no ask; the asks are silenced, and logged as `skipped`, where the hook runs in a container, a dev container, a Codespace or on a build agent (`TF_BUILD`, `GITHUB_ACTIONS`), so pipelines and the cloud agent can still install; check once that the cloud agent's session has `GITHUB_ACTIONS` set, because without it every install there is denied; in a dev container on the laptop VS Code forwards the SSH agent and the Git credential helper, so set `host_install` to `ask` in `.claude/guard.json` if installs there should still prompt |
| 2026-11 | guard 0.7.0: every shell rule reads the whole command, the 3.5 s time budget, `ran` lines in the decision log | comes with `tools/guard`; test: `timeout 30 git commit --no-verify -m x` → deny, `docker exec web rm -rf /data` → ask, `docker run … npm ci` → no ask; a repository that already has `.claude/settings.json` keeps it on install, so copy the two `hook post` entries (PostToolUse and PostToolUseFailure, the matcher of the pre hook) from the kit's file by hand; Copilot sends no call id, so its asks get no `ran` line and `ran X of Y` counts Claude Code calls only; the budget needs `fork`: on Windows outside WSL or a dev container a command of 100 kB and more can still run past the 5 s cut and pass unjudged |
| 2026-11 | guard 0.7.1: `egress-guard` also asks for the Hugging Face CLI (`hf`, `huggingface-cli`), three Hugging Face hosts and ten more inference API hosts | comes with `tools/guard`; test in a repository with `"boundary": "client"` in `.claude/guard.json`: `hf download BAAI/bge-m3` → ask, `curl https://router.huggingface.co/v1/models` → ask, `curl -L https://huggingface.co/BAAI/bge-m3/resolve/main/config.json -o config.json` → no ask; every call of the CLI asks and the cloud agent treats an ask as a deny, so there a model download goes through `curl`, `wget` or `git clone` from the bare `huggingface.co`; a tool behind `bash -c`, `timeout`, `docker run` or `ssh` and a host name in capitals are not seen (`DECISIONS.md`, 2026-11-17, guard 0.7.1) |
| 2026-11 | guard 0.8.0: a secret path or a gate bypass written another way is read like the plain form, and capitals count like the plain form | comes with `tools/guard`; test: `git commit --no-verif -m x` → deny, `git push -uf origin feat` → deny, `HUSKY=0 git commit -m x` → deny, `GIT commit --no-verify -m x` → deny, `cat <.env` → ask, `docker run --env-file=.env alpine true` → ask, `git config core.hooksPath .githooks` → no ask; in a repository with `"boundary": "client"`: `timeout 60 codex exec "hi"` → ask, `curl https://API.OPENAI.COM/v1/models` → ask; a script fed to a shell by a here-document, or by `echo` through a pipe, is read like the script of `bash -c`, and a here-document that is data (a commit message, a file that is written) is not; the Copilot cloud agent treats an ask as a deny, so there a secret file cannot be named in an option or a redirection and `core.hooksPath` is set by the installer only; on a build agent or in a container the file system compares case and `.ENV` is another file than `.env`, and it asks all the same; a tool that runs the command after it and is in no table, a verb in capitals and the Homebrew names of the GNU tools are not seen (`DECISIONS.md`, 2026-11-18, guard 0.8.0) |
| 2026-11 | guard 0.9.0: tools, verbs and secret stores the tables did not name are read, a pull request merge asks, and eleven kinds of false asks are gone | comes with `tools/guard`; test: `gh pr merge 3` → ask, `gh pr merge 3 --admin` → deny, `cat run.sh \| bash` → ask, `vault kv get secret/app` → ask, `uv cache clean` → ask, `az group delete -n rg` → ask, `az group list` → no ask, `mytool git push --force origin feat` → ask, `git update-ref refs/heads/main abc123` → deny, `ls -la .env` → no ask, `ls .env \| xargs cat` → ask, `git clean -n` → no ask; in a repository with `"boundary": "client"`: `grep -n -E 'gemini\|openai\|ollama' README.md` → no ask; every `az` call whose verb is no known read asks, so where `az` is in daily use expect a prompt per write and tell the owner when a read verb asks (the list of read verbs is in `guard.py`); the Copilot cloud agent treats an ask as a deny, so there an agent cannot merge a pull request, run an `az` write, print a stored secret or pipe a script into a shell, which is the intended state for a client repository; a merge an agent runs on the owner's word needs the owner's tap on the ask, and that tap is the record of the approval; what the guard still does not see (a name or a script carried through a variable or a file, an interpreter fed by a pipe, `aws` and `gcloud` writes) is listed in `DECISIONS.md`, 2026-11-19, guard 0.9.0 |
| 2026-11 | guard 0.10.0: the boundary only tightens, a cloud session denies what would ask, cloud launches are denied, the harness's GitHub tools get their shell twin's verdict, `guard-config` covers the CI workflows and the rule tools (also for shell writes), the stored GitHub login is read by no session, the remote-tracking refs are not rewritten | comes with `tools/guard`; test: `KZ_BOUNDARY=own` in a repository whose committed `guard.json` says `client` → still client (a note on stderr), `claude --cloud "x"` → deny, `gh auth token` → deny, `echo x > .github/workflows/ci.yml` → ask, `git update-ref refs/remotes/origin/main abc` → deny, `git remote set-url origin u` → ask, `gh pr review 3 --approve` → ask; with `CLAUDE_CODE_REMOTE=1`: `rm -rf build` → deny with the cloud prefix, whatever `rules_off` says. The Copilot cloud agent already treats every ask as a deny, so there it sees what a Claude Code cloud session sees: no merge, no approval, no cloud launch, no write to the guard's paths. In Copilot (`.github/hooks/guard.json` has no matcher, every tool reaches the guard) a tool named `github-mcp-server-<op>` is read like `mcp__github__<op>`; that name form is unverified (fixtures only) until a capture of the work harness shows it, so capture one GitHub tool call there before relying on the rule (`guard.py hook capture`). `DECISIONS.md`, 2026-11-20, lists the named limits |
| 2026-11 | guard 0.12.0: the spawn depth pin, `onFailure: block` on the guard's pre hook, the rule `workflow-launch` and its list `workflows`, a workflow's agents in the fan-out total, `.claude/workflows/**` in `guard-config` | comes with `tools/guard`; on Copilot nothing of this applies: it has no `onFailure` (its hook timeouts fail open) and no Workflow tool, so `.github/hooks/` stays as it is and its fan-out count is the task calls, as before. VS Code reads `.claude/settings.json` too; whether it accepts the new `env` and `onFailure` keys is the owner's check at the end of Phase 1 (item #67, criterion 8) |
| 2026-11 | guard 0.12.1: an entry of `workflows` binds a name to its file's sha256; a bare name, an edited or missing file asks | comes with `tools/guard`; on Copilot nothing of this applies (no Workflow tool). A repository that listed bare names under 0.12.0 writes `{"name": ..., "sha256": ...}` for each, from `sha256sum .claude/workflows/<name>.js` |
| Phase 2, 2.1a | `tools/identity/app_token.py` and its `SessionStart` hook in `.claude/settings.json`: the GitHub App's installation token for `gh` and git, the clone committing as the App (item #108) | in the kit since item #112, inert until the repository's `.claude/guard.json` names its own App under `app` (the installer never copies the kit's); a repository that keeps its own `.claude/settings.json` adds the hook by hand (the JSON entry is in `README.md`, Install); at work it needs an App of the org, created and installed by its admins (§3), and its key in the org's vault, not a laptop's Keychain. It is written for macOS (`/usr/bin/security`, `/usr/bin/openssl`): on Windows, and in a container without the key, no token can be made, so do not run `setup` there, since git would then stop at every push. VS Code reads the hook from `.claude/settings.json` but sets no `CLAUDE_ENV_FILE`, so the hook writes nothing and Copilot's `gh` acts as the person; only commits show the App, and only in a clone where `setup` ran. Whether the hook does any harm there is the owner's check at delivery (Phase 2 plan, act 18) |
| Phase 2, 2.2 and 2.6 | `agent-approval-check.yml` with `tools/guard/approval_check.py` and `tools/guard/decision_line.py`: the owner's `/approve <sha>` of agent work and a `DECISIONS.md` line for a change to a control, as commit statuses; `.github/rulesets/main.json`, the ruleset that requires them (items #107, #111) | in the kit since item #112, for GitHub targets only; both jobs post nothing and say "not configured" until the repository's `.claude/guard.json` on `main` names its agents under `identity`, and the ruleset file binds nothing until an admin applies it. The file requires `ci`, the kit's own CI job, which the kit does not ship: an admin names the repository's own required check in its place before applying it, or every merge stays blocked. An org repository needs its own `identity` (its App, the Claude App, its box address) and an admin to apply the ruleset; on Azure Repos there is no counterpart yet (the tracker refuses every bot merge there) |
| Phase 2, 2.1b | guard 0.13.0: a session works only as the clone's identity and with the token it started with; an approving review and an `/approve` comment are denied; four more `guard-config` places; the host's exact-head merge runs unasked once `"approval": "required"` is on `main` (item #109) | comes with `tools/guard`; test on a branch other than `main`: `git -c user.name=x commit -m y` → deny, `gh pr review 3 --approve` → deny, `env -u GH_TOKEN gh pr list` → deny, `git commit -m y` → no ask (a fresh install, item #112); `approval` never comes with the installer, so at work the exact-head merge keeps its ask until the org's ruleset requires the checks and the repository commits the key |
| 3.9 | work pilot | the formal step: run the checks above, write the pilot's DECISIONS lines, demo to the team |

## 3. Org-level pieces (propose, do not do alone)

These need platform or security sign-off and are the ones an auditor counts
as controls rather than habits:

- Custom agents for every repo in the org: `agents/*.md` in the org's
  `.github-private` repository (test them under `.github/agents/` there first).
- Enterprise `copilot/managed-settings.json` in the designated
  `.github-private`: policy developers cannot override.
- A bot identity (GitHub App) for agent-authored PRs, so the author is never
  the approver.
- Rulesets on `main`: required checks, CODEOWNERS, one human approval; Copilot
  code review auto-requested.
- MCP allowlist by org policy (this kit needs no MCP server).
- On Azure DevOps: the process, group rules, denies, branch policies,
  retention and audit streaming in `docs/ADO-ADMIN.md`.

## 4. Saying it in GxP terms

- Hooks are technical controls: deterministic, tested with fixtures in CI,
  versioned by the commit in `.claude/kit-version`.
- The tracker protocol is "who may perform which transition" as code; the PR
  with green checks on the merge SHA is the evidence; `Refs #N` (or the Jira
  key) is the traceability link to the change record.
- AI review is supporting evidence. The human approval is the control.
- The evidence pack (`/validation-evidence`) is the requirement → implementation
  → test matrix with captured outputs, ready for a CSV package.

## 5. Differences to keep in mind

| Claude Code | Copilot |
|---|---|
| hook timeout or crash = the call runs, unless the hook entry says `onFailure: "block"` (the guard's pre hook does since 0.12.0) | timeout fails open, every event; no `onFailure` |
| `ask` prompts the user | VS Code prompts; CLI prompts; cloud agent denies |
| tool names `Bash`, `Read`, `Write`, `Edit`, `Agent` | `bash`, `view`, `create`, `edit`, `task` (guard normalizes) |
| `permissions.deny` in settings | ignored; the PreToolUse hook carries the rule |
| SessionEnd ledger, statusline | none in VS Code; use the org's Copilot usage dashboard |
| `CLAUDE_ENV_FILE`: a `SessionStart` hook sets `GH_TOKEN` for each Bash call (the App's token, item #108) | none; `gh` acts as the signed-in person |
| `model:` aliases (`opus`) | picker display names; ignored by the cloud agent |

## 6. First-day checklist

1. Pilot repo chosen; branch created.
2. `AGENTS.md` adapted; instructions attach in a fresh chat (or the fallback file exists).
3. `.claude/skills` and `.claude/agents` copied; `/skills` and the picker show them.
4. A read-only agent refuses to edit.
5. Walk test passes.
6. Work repo `DECISIONS.md` records: harness facts, model mapping, what was skipped and why.
7. PR opened; a teammate reviews the scaffold.

## 7. On Azure DevOps

Status 2026-11-01: plan steps A1–A8 of
`docs/PLAN-2026-11-ado-port.md` are built and verified offline (unit tests
and a fake Azure DevOps REST API in `tools/tracker/tests/fake_ado.py`); no
live organisation has run them. Read every Azure DevOps behaviour below as
"verified offline; live run deferred" until the pilot records it. Azure
DevOps Services (`dev.azure.com`) only; Server is out of v1.

**Works unchanged.** `AGENTS.md`, `CLAUDE.md`, `.claude/`, and the kit's
`.github/hooks/` and `.github/instructions/` (harness files Copilot reads from
the working tree on any forge); the guard, the testguard and latest-tag hooks,
`.githooks/commit-msg`, the egress screen, `fresh-review`; the tracker's verbs
and transition table.

**Install.** `install.sh --into <repo>` picks the forge from the target's
origin (`dev.azure.com`, `ssh.dev.azure.com`, `*.visualstudio.com` → ado);
`--forge github|ado` overrides it. An Azure DevOps target gets
`azure-pipelines.yml` (init: the project owns it), `azure-pipelines-label-lint.yml`
(managed) and `docs/ADO-ADMIN.md` (init), and no `.github/workflows/` or
`.github/ISSUE_TEMPLATE/`: inactive files would read as controls.
`.claude/kit-version` records `forge: ado`.

**Pipelines.** Register both files as pipelines. `azure-pipelines.yml` runs
on `main`, so a build exists on the real merge commit that `owner done`
checks, and on every PR through a build-validation branch policy (YAML `pr:`
is ignored on Azure Repos; draft PRs do not run). Jobs: `test` (Python 3.9
and 3.13), `commit_msg` on `HEAD^1..HEAD^2`, `guards` (PR labels and title
read over REST by `tools/testguard/ado_pr_context.py`, failing closed), and
`ci`, which fails unless every needed job succeeded and leases every run that
is not a PR build. `azure-pipelines-label-lint.yml` runs nightly (UTC) with
`always: true`.

**The adapter.** `tools/tracker/ado.py` reads and writes Boards work items,
Repos PRs and Pipelines builds over REST api-version 7.1 with stdlib `urllib`.
Token: `SYSTEM_ACCESSTOKEN` in pipelines, else `az account get-access-token`
(run `az login` first; an Entra token lasts about an hour). No PAT code path;
`az boards` is never used. `tracker new` creates the Description in Markdown;
an item made in the web UI keeps HTML and is refused with the fix named
(switch its Description to Markdown, irreversible). Markers are Markdown
comments. `tracker review N --pr` takes the web URL
`https://dev.azure.com/{org}/{project}/_git/{repo}/pullrequest/{id}` or the bare
PR number. Environment:

| Variable | Read by | Meaning |
|---|---|---|
| `KZ_TRACKER_BACKEND` | tracker, label-lint, session start | `github` or `ado`; unset: the origin host decides |
| `KZ_TRACKER_REPO` | `ado.py` | `org/project/repo` (GitHub: `owner/name`); `--repo` wins; unset: the pipeline variables, else the origin URL |
| `KZ_TRACKER_AREA` | `ado.py` | area path the tracker works under (`Project\Team`); default: the project; items outside are refused |
| `KZ_TRACKER_ADO_MODE` | `ado.py`, label-lint | `tags` (default) or `process` |
| `KZ_TRACKER_ADO_TYPE` | `ado.py` | work item type; default `Task` in tags mode, `Change` in process mode |
| `KZ_TRACKER_BOTS` | `tracker owner done` | comma-separated identity GUIDs, lowercase, that never count as a human merger |
| `KZ_TRACKER_TEST_ADO` | `test_contract.py` | `org/project/repo` of a scratch project: runs the contract suite live (mode from `KZ_TRACKER_ADO_MODE`); unset: skipped |
| `SYSTEM_ACCESSTOKEN` | `ado.py`, `ado_pr_context.py`, the lease step | the job token; map it under the step's `env:` (`SYSTEM_ACCESSTOKEN: $(System.AccessToken)`), it is not exported by default |
| `SYSTEM_COLLECTIONURI`, `SYSTEM_TEAMPROJECT`, `BUILD_REPOSITORY_NAME` | `ado.py`, `ado_pr_context.py` | preset by Azure Pipelines; the repository when `KZ_TRACKER_REPO` is unset |
| `SYSTEM_PULLREQUEST_PULLREQUESTID`, `BUILD_REASON` | `ado_pr_context.py` | the PR a build validates; a PR build without an id fails closed |
| `SYSTEM_PULLREQUEST_TARGETBRANCHNAME` (else `SYSTEM_PULLREQUEST_TARGETBRANCH`) | the `guards` job, as `BASE_REF` | the PR base for the test-tampering diff; `refs/heads/` is stripped |
| `PR_LABELS`, `PR_LABELS_SET`, `PR_TITLE` | `check-test-tampering.sh` | set by `ado_pr_context.py`; `PR_LABELS_SET=1` makes an empty label list authoritative |
| `SYSTEM_DEFINITIONID`, `BUILD_BUILDID`, `BUILD_REQUESTEDFORID`, `SYSTEM_TEAMPROJECTID` | the lease step | the run to lease and its owner |

**Two status modes.** `tags` (default, no admin rights): `type/*` and
`status/*` are `System.Tags` on `Task` items; enforcement is the GitHub level
(the verbs and the nightly label-lint). `process` (recommended for client
projects; a process admin sets it up once): `status/*` is `System.State` of a
custom `Change` type and `type/*` the picklist `Custom.ChangeType`, so the
server holds exactly one status; transitions to Ready, Done and Removed are
restricted to a Change Owners group by server rules; `owner labels-sync`
refuses when a state or type value is missing; label-lint adds "state without
a matching marker". Set `KZ_TRACKER_ADO_MODE=process` wherever the tracker
runs, the label-lint pipeline's variables included.

**Required settings**, each with its reason and the REST GET that proves it
in `docs/ADO-ADMIN.md`: "Commit mention work item resolution" OFF (while on,
`Fixes #N` or any state name before `#N` in a PR description moves the item
on merge); build validation on `main`; at least one reviewer, the most recent
pusher prohibited from approving, no self-approval, votes reset on push;
comment resolution; linked work items; no-fast-forward merges only; Force
push denied; "Bypass rules on work item updates" and "Delete and restore work
items" denied for agent identities. `owner done` also refuses a PR completed
with "Complete linked work items after merging" (`transitionWorkItems`) or a
policy bypass.

**Build Service and bots.** Pipelines act as the project's Build Service
identity (limit the job authorization scope to the project). It reads PRs and
PR labels, edits work items in the area node (label-lint) and creates the
retention leases. Azure DevOps identities have no `[bot]` suffix, so put the
Build Service GUID, and any service principal's, in `KZ_TRACKER_BOTS` in the
shell where a human runs `owner done` (nothing in the pipelines reads it).

**Copilot code review for Azure Repos** (public preview, Services): advisory.
A branch policy can request it automatically; it reads
`.github/instructions/review.instructions.md` from the target branch, always
votes Comment and never counts toward the reviewer policy. It is billed per
review in GitHub AI credits on the linked Azure subscription: set a cap and
record it in the work repo's `DECISIONS.md`. The human approval stays the
control.

**Not yet verified live on Azure DevOps.** `evidence_export.py export` reads
Azure DevOps too (schema `/2`), tested against a fake API only; its first live
run is plan step A0, and the branch ACL stays null until then. The
session-start digest may stay silent: `az account get-access-token` plus one
REST read must fit its three-second budget, and v1 has no token cache.
