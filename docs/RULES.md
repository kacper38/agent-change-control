# Rules and what enforces them

Updated 2026-12-09 for guard 0.14.0 (tracker item #149): the section Guard wiring; before it 2026-12-06 for plan rev 4, row 5.1 (tracker item #147): row NN-6.2; and 2026-12-05 for row 4.0, first part (tracker item #143).

One row per rule of `AGENTS.md`: what enforces it, or `judgment` when nothing runs and a person or a session has to
remember it. An auditor reads here which rules a check carries and which rest on someone's care. Below the rules:
what was kept of the build's relaxations, and the relaxations in force, each with its end.

Enforcers, each checked to exist by `tools/tests/test_rules_table.py`:

- `guard:NAME`: a rule of the guard (a key of `RULES` in `tools/guard/guard.py`), run before each tool call in both harnesses
- `ci:JOB`: a job of a workflow in `.github/workflows/`, run on every pull request
- `test:PATH::NAME`: a test function, run by `pytest` in the `test` job, or in the `conformance` job when it lies
  under `tools/guard/tests/conformance/`
- `hook:PATH`: a script a hook of `.claude/settings.json` runs
- `check:NAME`: a status check the committed ruleset file `.github/rulesets/main.json` requires and a workflow on
  `main` posts on a pull request's head (the check run of a job a pull request starts, or the commit status of the
  script that a workflow run for a pull request runs, by `pull_request`, `workflow_run` or `issue_comment`, named by
  its `CONTEXT`); the forge refuses the merge until it is green (step 2.7)
- `judgment`: nothing runs

The second column quotes `AGENTS.md` word for word; the test fails when the quote is no longer in the item the id
names, when `AGENTS.md` has a rule with no row, and when a named enforcer does not exist. An enforcer often covers
part of a rule; the note says which part is left to judgment. A judgment rule that is broken twice gets a check or a
dated exception (plan rev 3, row 1.6). `## Harness notes` of `AGENTS.md` has no rows: it says which harness reads
which file and holds no rule.

## Rules

| id | AGENTS.md | enforcer | note |
|---|---|---|---|
| NN-1 | Plan first. | judgment | The tracker keeps the owner's `owner ready` mark on an item's frozen body, and one plan approval per phase covers its steps (S-1); nothing checks that a step plan was shown before code. |
| NN-2 | One topic = one commit. | `ci:commit-msg`, judgment | `tools/commit_msg.py` checks the form of every commit message of a pull request: type and scope, imperative, at most 72 characters, no closing keyword. One topic per commit is judgment. |
| NN-3 | Never claim something works without evidence. | `ci:test`, `ci:conformance`, `ci:guards`, `hook:tools/testguard/testguard.py`, judgment | CI runs ruff and pytest on Python 3.9 and 3.13 for every pull request, the guard's conformance tests in a job of their own, and `tools/tests/test_ci_split.py` fails on the edits of `ci.yml` it reads that would leave the jobs together running less or more than one full `pytest` run, or `ci` green without one (not read, and left to review: an environment variable that reaches pytest, a conftest, a key in YAML's flow style or through an anchor, a shell construct other than `exit` that keeps `ci`'s script from its check); the test guard flags a weakened or removed test, in the session and in CI. Showing the output in the session is judgment. |
| NN-4 | Never bury a decision. | `check:decision-line`, judgment | `decision-line` fails a pull request that changes a control (a path of the guard's `guard-config`, or one of six more places: `tools/guard/decision_line.py`) and adds no `DECISIONS.md` line, and the ruleset requires it since 2026-12-03. `tools/orchestration/assert_run.py merge-ready` fails any pull request that adds no `DECISIONS.md` line, when it is run (OR-5). Whether each trade-off and its monthly cost is named, and whether a line says anything, is judgment. |
| NN-5 | Regulated context. | `guard:git-guard`, `guard:protected-branch`, `guard:tracker-guard`, judgment | The audit trail rests on history nobody rewrites: the guard denies a force push, `--no-verify` and rewrites of the refs it reads, keeps edits and commits off a protected branch, and changes issues and labels only through the tracker's verbs. Naming the compliance angle in a decision is judgment. |
| NN-6.1 | secrets in a vault (Secrets Manager / Key Vault), never in code, repo, or TF state | `guard:secret-write`, `guard:secret-read`, `guard:secret-shell`, judgment | The guard stops a session writing or reading a secret file and printing a stored secret. Nothing scans committed text or Terraform state for a secret, so where a secret lives is judgment. |
| NN-6.2 | OIDC / assumed roles in CI, no long-lived keys | `test:tools/tests/test_workflows.py::test_the_workflows_keep_the_rules`, `test:tools/tests/test_workflows.py::test_no_other_workflow_names_a_secret_or_an_environment`, judgment | The test fails a workflow without a top-level `permissions:` block, an action not pinned to a full commit SHA, a trigger of the pull-request-target kind, and a `statuses` or `checks` write grant outside the approval gate; `assert_run.py ruleset`, run under the owner's login, reads that the default workflow token is `read`. The second fails any workflow but `claude-review.yml` whose text names `secrets` or an `environment:`. This repository's CI holds no cloud credential, and a session's GitHub token is the App's installation token for one hour (`tools/identity/app_token.py`). One long-lived key, a recorded deviation (`DECISIONS.md`, item #147): the owner's subscription token `CLAUDE_CODE_OAUTH_TOKEN` in the environment `claude-review`, which one job names, for an advisory review of this repository alone; the owner creates the environment with its branch rule (`main` alone), sets the token in that environment only (never as a repository or Dependabot secret), runs `python3 tools/review/ci_review.py environment` from a checkout of this repository under his login, with no `GH_REPO` set (the verb refuses to run while it is set), and keeps its output (the line `repository: <owner/name>` naming the repository read, then six `ok:` lines: the rule, and the token in the environment and in no repository or Dependabot secret), then come the host's `git mv` commit and the first label; workload identity federation ends it. Which secret that one workflow names, and a task repository's pipeline, are judgment, helped by the `infra-reviewer` agent. |
| NN-6.3 | least privilege IAM/RBAC | judgment | Helped by the `infra-reviewer` and `gxp-compliance-reviewer` agents, when asked. |
| NN-6.4 | containers: multi-stage, non-root, minimal base, healthcheck | `test:tools/box/tests/test_image.py::test_the_image_starts_as_root_only_for_its_entrypoint`, `test:tools/box/tests/test_image.py::test_bases_are_pinned_by_digest_and_tools_by_exact_version`, judgment | For the box image only: root runs its entrypoint alone and its bases are pinned by digest. A task repository's Dockerfile is judgment, helped by the `infra-reviewer` agent. |
| NN-6.5 | image tags = git SHA, never `latest` | `hook:tools/scan/latest_tag.py`, `ci:guards`, judgment | The tag scan flags `:latest` and an untagged image in a written Dockerfile, compose file or workflow, and over the tracked tree in CI. That a tag is the git SHA is judgment. |
| NN-6.6 | client data never leaves the agreed boundary | `guard:egress-guard`, `guard:cloud-launch`, judgment | Inside a client boundary the guard asks before another vendor's LLM tool or API host is called, and it denies every way a session starts cloud work, which uploads the repository. What an allowed endpoint receives is judgment. |
| NN-6.7 | the AI session is inside that boundary too | `guard:secret-read`, `guard:secret-shell`, judgment | The guard keeps a session from reading a secret file or a stored credential. What a person pastes into a session is judgment. |
| NN-6.8 | per-client isolation | `test:tools/tests/test_install.py::test_a_new_target_gets_boundary_client_and_a_second_run_changes_nothing`, judgment | A new task repository gets `boundary: client` unless `--boundary own` is given. Separate accounts, state, vaults and registries are judgment. |
| NN-6.9 | an agent installs nothing on the developer machine | `guard:host-install`, judgment | The guard asks before a package or runtime installer and a fetch-and-run on the host; it matches command text, a second line of defence and no sandbox. Since guard 0.12.3 it also asks before a host call of the Rust toolchain (`cargo`, `rustup`, `rustc` and the other proxies), which may download a toolchain or crates; in the kit's own repository `tools/rs/build.sh` is the way that needs no answer. It is silent in a container and in CI, where installs belong. Reporting a missing dependency is judgment. |
| NN-7 | Name what's deferred. | judgment | |
| NN-8 | Wrong path → back out. | judgment | |
| CP-1 | Think before coding. | judgment | |
| CP-2 | Simplicity first. | judgment | Helped by the `ponytail-review` skill, when asked. |
| CP-3 | Surgical changes. | judgment | |
| CP-4 | Goal-driven execution. | judgment | The test guard (NN-3) flags a test weakened to make it pass. |
| WF-1 | `README.md` — goal, scope, what this does NOT do and why, how to run | judgment | The `task-intake` skill creates the three working files; nothing checks them in a task repository. |
| WF-2 | `DECISIONS.md` — running decision log (ADR-light) | judgment | See NN-4. |
| WF-3 | `docs/SYSTEM.md` — one-page system description | judgment | Kept current by hand; this repository's file has an "Updated" line per release. |
| ST-1 | Python 3.12 + FastAPI, `ruff` + `pytest` | judgment | A default; a deviation is a `DECISIONS.md` line (NN-4). The same holds for every ST row. |
| ST-2 | Next.js + TypeScript (strict) for frontends | judgment | On the host `guard:host-install` asks before `npm install`; `npm ci` in CI is judgment. |
| ST-3 | Docker multi-stage; docker-compose for local deps (db, vector store) | judgment | |
| ST-4 | GitHub Actions or Azure Pipelines (same gates): lint → test → build → push (OIDC) | judgment | |
| ST-5 | Terraform, modular | judgment | |
| ST-6 | LLM access: private endpoints (Azure OpenAI in VNet / Bedrock) for client data; pgvector as default vector store | judgment | |
| ST-7 | client-system integrations: API pull with vault-stored credentials by default | judgment | |
| ST-8 | event-driven / glue workloads: Lambda (AWS) or Azure Functions | judgment | |
| ST-9 | Observability minimum: `/health` endpoint | judgment | |
| ST-10 | FinOps floor: client/project/env cost-allocation tags on every resource | judgment | |
| MR-1 | Plans, designs, architecture | judgment | `agents/platform-planner.md` pins `fable`; the session model is the person's choice. |
| MR-2 | Code, infra, verification, review | `test:tools/tests/test_agents.py::test_model_pinned`, `test:tools/orchestration/tests/test_workflow_pins.py::test_every_agent_call_is_pinned_and_meta_is_a_literal`, judgment | The tests fail when an agent file or a workflow's `agent()` call pins no model. That the pinned tier is Opus is not checked: judgment. |
| MR-3 | Plain lookups and summaries | judgment | |
| MR-4 | Take-home-sized mechanical packets | judgment | |
| MR-5 | at most 5 agents without asking | `guard:fan-out`, `guard:workflow-launch`, judgment | The guard logs every spawn and asks when a session's total crosses 6, 16, 26, …, a workflow's agents included, and asks before a workflow that `.claude/guard.json` does not list. The brief first and no two agents with one job are judgment. |
| MR-6 | At work, substitute the names the Copilot model picker offers | judgment | |
| OR-1 | one packet = one tracker item = one branch = one pull request | judgment | `tracker review N --pr` refuses a pull request whose head is not the claimed branch or whose body lacks `Refs #N`, and `brief_lint.py` rejects a brief with an empty field; each runs only when called. |
| OR-2 | the first packet runs end to end | judgment | |
| OR-3 | a worker's result is data | judgment | Helped by `assert_run.py worker` and `assert_run.py run`, when run. |
| OR-4 | a missing result is a gap, never a pass | judgment | |
| OR-5 | before any merge, `assert_run.py merge-ready N` | `guard:tracker-guard`, `check:ci`, `check:decision-line`, `check:agent-approval-check`, judgment | On the host `--admin` is denied and `gh pr merge` asks the owner, except the exact-head form `gh pr merge N --match-head-commit SHA` once `.claude/guard.json` on `main` holds `approval: required` (step 2.7, 2026-12-03): it runs with no ask unless the head changes a control or deletes a test, and the forge's ruleset then requires `ci`, `decision-line` and `agent-approval-check` (the owner's `/approve` of agent work; in this repository until 2027-01-29 also the owner's pause in `.github/approval-pause.json` on `main`, item #168, for a head that changes no path of the merge gate and removes or renames no test file). In a box a merge runs only as `gh pr merge N --match-head-commit SHA` with a fresh-review receipt for that head. The job `stay-current` compares the live ruleset's rules with its file daily and keeps one issue, but `bypass_actors` and the default workflow token only when its token can read them, else it names them in a `NOT READ` line; `tools/tests/test_workflows.py::test_stay_current_stands_at_its_place_and_runs_daily` is evidence that the job stands and runs daily, and makes no one run `merge-ready`. Running `merge-ready` first is judgment. |
| OR-6 | a pull request writes its `DECISIONS.md` block under its own heading only | judgment | `brief_lint.py` refuses a brief that names no heading and does not say `No block:`, when it is run. A block under another heading is the reviewer's to catch; two blocks at one place conflict in git (`tools/tests/test_decisions_headings.py`). |

## Guard wiring

The `guard:` rules above run on the hook events `.claude/settings.json` wires (Claude Code; the Copilot harness reads
`.github/hooks/guard.json`, unchanged by guard 0.14.0). `KNOWN_HOOK_EVENTS` in `tools/guard/guard.py` names each of
the 35 hook events of Claude Code 2.1.337 as wired or not guarded, with its reason; `test_known_events.py` ties it to
the settings, and the probe's canary `event-list` fails when the CLI's binary declares other names.

- Wired: `PreToolUse` (`hook pre`, `onFailure: block`), `PostToolUse` and `PostToolUseFailure` (`hook post`, a `ran`
  line per call), `SubagentStart` (`hook fan-out`), and since guard 0.14.0 `PreSkillShellCommand` (`hook pre`,
  `onFailure: block`): a skill's or a command's inline shell command (`` !`cmd` ``, Claude Code 2.1.332 and later),
  which no hook saw before. The rules judge it as a Bash call (`Bash` or `PowerShell` counts as shell); `rules_off`,
  the box table and the cloud profile apply first; an ask left after them is a deny, with the text `a skill cannot
  wait for an answer; run it as a Bash call, where the guard asks` and the rule's reason; a deny stays a deny and
  silence stays silence. The answer and the decision line name the event.
- Not guarded, with the reason: `ConfigChange` (runs nothing; the write is judged at PreToolUse; item #179),
  `CwdChanged`, `FileChanged`, `PostCompact`, `PostModelSwitch` and `SubagentStop` (after the fact), `DirectoryAdded`
  (after the user's /add-dir), `Elicitation` and `ElicitationResult` (an MCP server's question), `InstructionsLoaded`
  (observability), `Interrupt` (the user's), `MessageDisplay` and `Notification` (display), `PermissionDenied` (the
  guard never reverses a denial), `PermissionRequest` (the call passed PreToolUse first), `PostToolBatch` (the post
  hook writes per call), `PreCompact`, `Stop` and `StopFailure` (no command or file), `PreModelSwitch` (a cost, no
  command or file), `SessionStart` and `SessionEnd` (other hooks of the kit), `Setup` (the kit has no setup hooks),
  `TaskCompleted`, `TaskCreated` and `TeammateIdle` (hold a task open, run nothing), `UserPromptExpansion` (its inline
  commands each reach PreSkillShellCommand), `UserPromptSubmit` (the owner's prompt), `WorktreeCreate` (gates
  nothing) and `WorktreeRemove` (cannot block; the tool's remove is asked at PreToolUse).

## Judgment controls of plan rev 3, D12

Cloud work rests on these as well as on the guard's `cloud-launch`, which stops only a launch an agent issues.

| id | plan rev 3, D12 | enforcer | note |
|---|---|---|---|
| D12-1 | A person typing the command, a session started from the web or the phone, and what the vendor's connection can reach are judgment controls | judgment | `cloud-launch` denies a launch an agent issues, not one a person starts. |
| D12-2 | `/web-setup` is not used while the machine's `gh` token reaches any strict repository | judgment | |
| D12-3 | installed on open repositories only and never on a client or strict repository | judgment | The Claude GitHub App; the one exception is the scratch repository of probe 4.1, which loses it after the probe. |
| D12-4 | its `allow_remote_sessions` policy is off | judgment | Where an organisation exists; none does yet. |
| D12-5 | Auto-fix stays off while the owner's approval is a comment | judgment | |

## Kept from the build

Three relaxations of the build stay as rules of this repository, by the owner's word at delivery (Phase 2 plan,
section 7, act 17), given in the session on 2026-12-03 and recorded in `DECISIONS.md` (item #112). They have no end;
a change to one is a `DECISIONS.md` line. The test fails when one of the three has no row, another id has one, or a
named enforcer does not exist.

| id | rule | enforcer | source | since |
|---|---|---|---|---|
| P5-2 | A host session starts a box (`bin/box run NAME --brief FILE`); the box's Claude token (Keychain entry `agent-box-claude`) stays. | judgment | Phase 1 plan, section 5, row 2; the owner's "Keep the box (Recommended)" | 2026-12-03 |
| P5-4 | `owner done --accept-all`: one confirmation accepts every criterion of the items listed. | `test:tools/tracker/tests/test_phase_verbs.py::test_accept_all_prints_asks_once_ticks_and_records`, judgment | Phase 1 plan, section 5, row 4; the owner's "Keep as a rule (Recommended)" | 2026-12-03 |
| P5-6 | A seat per box: one item in progress per login and seat. | `test:tools/tracker/tests/test_phase_verbs.py::test_the_limit_counts_per_login_and_seat` | Phase 1 plan, section 5, row 6; the owner's "Keep the box (Recommended)" | 2026-12-03 |

## Relaxations

No row. The relaxations of the build (Phase 1 plan, section 5; the standing word S-1 and the delegated owner verbs
S-2; the two local switches L-fleet and L-rules-off) end at delivery (Phase 2 plan, section 11), and their rows left
this file with item #112. Their last table is in this file at commit `7af25c2`; `DECISIONS.md` records each end, the
two switches' with the owner's answer to act 14. One use follows this file's change, as plan section 5, item 3 says:
the owner's `owner done` line for Phase 2's items (act 16) is the last use of P5-3, which ends with it. A relaxation
added later gets a table here with the columns id, relaxation,
source, ends (a date) and state (`in force`, or `ended` and its end), and the test fails once a row in force is past
its end.
