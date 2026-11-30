# Brief: the approval and decision-line checks, with the ruleset as a committed file (tracker item #107)

Worktree (all paths below are relative to it): `<worktree>`, called `W` here. Branch `feat/approval-checks`, cut from
`origin/main` as fetched when the packet starts; the spawn message names that commit, called `BASE` here. Scratch
folder for everything that is not committed: `<scratch>`. Your shell starts in another checkout: never `cd`; use
absolute paths and `git -C W`. The spawn message says what `<worktree>` and `<scratch>` stand for.

Written in a cloud session on 2026-11-30 at `main` `f214685`, which cannot build this packet: a workflow file, a
file under `tools/guard/` and `.claude/guard.json` are each a denied edit there. It is built on the host, as
`docs/PLAN-2026-11-phase-2.md` section 3 says (pull request K). Beside this brief:

- `probe-f-reading.md`: a first reading of the approval action, by a fetch agent, **not verified**.
- `ruleset-26124070-live.json`: the live ruleset as the API gave it on 2026-11-30.

## Goal

Two checks that run from `main` and post a commit status on a pull request's head: `agent-approval-check`, green
when agent work carries the owner's approval of exactly that head, and `decision-line`, green when a change to a
control comes with an added line in `DECISIONS.md`. With them: the ruleset that will require them, as a file that
can be reviewed and compared with the live one. Nothing is required yet when this merges; plan step 2.7 does that.

## Decisions not to reopen

Settled by the plan (`docs/PLAN-2026-11-phase-2.md`, section 2 row "2.2, 2.6", section 4, section 6 lines 1, 2, 3,
7, 9 and 10, section 8) and by item #107, whose text is frozen:

- One workflow file, `.github/workflows/agent-approval-check.yml`, for both jobs. It starts on `workflow_run`
  (after `ci`, for runs of a pull request) and on `issue_comment` (a body that starts `/approve`). Never
  `pull_request_target`, never `pull_request`. Top-level `permissions: {}`.
- Both jobs run the code of `main` only. No step checks out, fetches or runs anything of the pull request; the
  pull request is read through the API as data.
- Nothing a person wrote reaches a shell line: no `${{ … }}` of a comment body, a title, a branch name or a login
  inside `run:`. Such values arrive through the event file or `env:` and are read by a script.
- The identities are the key `identity` of `.claude/guard.json` on `main`. Without that key both jobs post no
  status and print `not configured`.
- Agent work: the pull request's opener, any commit's author or any commit's committer is in `identity`.
- An approval is what plan step 2.0 counts, so that the tracker and the check agree: a comment `/approve <40-hex
  SHA>` equal to the head, by a login that is no bot and has write access, never edited; or an approving review
  whose `commit_id` is that head.
- The ruleset file: three required checks (`ci`, `agent-approval-check`, `decision-line`), each pinned to app
  15368; stale approvals dismissed on a push; the approval count stays 0; no bypass actor;
  `require_extra_approval_for_unattributed_changes` stays as the live ruleset has it (plan section 6, line 13).
  Everything else as in `ruleset-26124070-live.json`. It is not applied here.
- `decision-line` takes the guard's own path rules by importing `guard_config_class`, and adds `tools/orchestration/`,
  `tools/review/`, `tools/egress/`, `tools/box/`, `tools/identity/` and `.github/rulesets/`. No second copy of the
  guard's list. It must hold whether guard 0.13.0 (item #109) is on `main` or not.
- The workflow is kit-ready: no repository name, no login and no id written into it; all of that comes from the
  event, the context or `identity`. `kit.manifest` is not touched here (pull request P).
- Held-out rows for `decision_line.py` are the plan's (section 4). The orchestrator writes them and commits their
  hash before this packet starts; you do not see them. Build to the criteria, not to the rows you can see.
- Standard library only, Python 3.9 to 3.13. CI installs `pytest` and `ruff` and nothing else, so no YAML
  library: the workflow test reads the files as text.
- `ci.yml`, `label-lint.yml` and `install.sh` do not change. The owner merges this pull request.

Decided in this brief, each for the owner to strike before the packet starts:

1. **The first commit decides between the action and a script of our own, and the reading says the script.**
   Plan section 6, line 9 replaces the action when an edited comment counts, when `workflow_run` is not served or
   when committers and the opener are not read. `probe-f-reading.md` reports that an edited comment counts, that a
   commit's author is not read, that 12 hex characters are enough and that a review is not compared with the
   head. Confirm or correct each at the source. If one of line 9's conditions holds, build the script; do not
   wrap the action.
2. **The script is `tools/guard/approval_check.py`.** It gates a merge, so it lives where `guard-config` asks
   before a change and `decision-line` wants a line.
3. **Probe (g) cannot be answered inside this pull request.** A status from a job's token needs a workflow on
   `main` that grants `statuses: write`, and this pull request is what adds it. The first commit records what
   GitHub's documentation says and names the live answer as owed on pull request L, where criterion 9 of #107
   reads the statuses' creator. If the live answer is no, the fallback of plan section 8 holds: the file pins
   `ci` only.
4. **`decision-line` counts `additions` of `DECISIONS.md` as the API reports them, not the `patch` text.** GitHub
   leaves `patch` out for a large diff, and `DECISIONS.md` has lines of several thousand characters.
5. **`assert_run.py ruleset` finds the live ruleset by listing.** Exactly one active branch ruleset on the
   default branch must exist; none or two fails. No id is written into the kit.
6. **Fork pull requests get no status.** `workflow_run.pull_requests` is empty for them; the job says so in its
   log. A required check then stays pending, which is the safe side.

## Scope

1. **Probes, the first commit.** `evidence/2026-11-30-approval-checks/probes.md`, written by you: for probe (f)
   each row of `probe-f-reading.md` as confirmed or corrected, with the file, the line and the full SHA you read
   it at, and which full SHA the plan's `9fa68854da5f` is; for probe (g) decision 3. The commit message says
   which way follows.

2. **`tools/guard/decision_line.py`.**
   - Input: the repository, the pull request number and a token from the environment. It lists the changed files
     through the API, 100 a page.
   - A path counts when `filename` or `previous_filename` is on the list; a removed file counts, a rename out of
     a listed path counts, a rename into one counts.
   - It fails when a path counts and `DECISIONS.md` is absent from the listing or has `additions` of 0.
   - It fails when the listing holds 3000 entries (the API's cap: the rest is not seen), when a page cannot be
     read, and when an entry lacks a field it reads. It never passes on what it could not read.
   - A pull request that touches no listed path passes, with or without `DECISIONS.md`.
   - Exit codes and one printed line per verdict; the job turns them into a status.

3. **The approval check**, by the outcome of scope 1.
   - *The script (expected).* `tools/guard/approval_check.py`: finds the pull request and its head; reads opener,
     commits (author and committer, login and address) and decides whether it is agent work; if not, `success`
     with a description that says so; if so, looks for an approval of the settled form and answers `success` or
     `pending`. More than 250 commits (the API's cap for a pull request's commits) is agent work. An approver is
     checked through the collaborator permission API (`write`, `maintain` or `admin`), must not be of type `Bot`
     and must not be in `identity`. A comment counts when its first line matches, `created_at` equals
     `updated_at`, and the hash equals the head in full.
   - *The action (only if scope 1 clears it).* At a full SHA, `required_approvals: 1`, identities passed from
     `identity` by a step that reads the file of `main`.
   - Either way: on `workflow_run` the pull request is the open one of this repository whose head is
     `workflow_run.head_sha`; none or more than one posts nothing and says why. On `issue_comment` it is the
     issue, when it is a pull request. The status goes on the head the API names at that moment, never on a hash
     from a comment.

4. **`.github/workflows/agent-approval-check.yml`.** Two jobs, `approval` and `decision-line`. Each: a job-level
   `permissions:` block with what it needs and no more (`statuses: write`, `pull-requests: read`, `contents:
   read`), `timeout-minutes`, `actions/checkout` at the full SHA `ci.yml` uses, with the default branch as `ref`
   and `persist-credentials: false`. A `concurrency` group per pull request head so that two events do not post
   out of order. Status contexts: `agent-approval-check` and `decision-line`.

5. **`.claude/guard.json`: the key `identity`.** An object with `logins` and `emails`. Known today: the Claude
   App's login and `agent-box@box.invalid`. The App of plan act 2 has no name yet: if the spawn message gives its
   login and address, they go in; if not, say so in the report and pull request L adds them. No other key of the
   file changes.

6. **`.github/rulesets/main.json`** as settled, in the shape the rulesets API takes for an update.

7. **`assert_run.py ruleset`.** Compares the live ruleset with the file, field by field for the fields the file
   holds, and reads that the default workflow token is `read` and cannot approve pull requests. It prints each
   difference. Not wired into `merge-ready` here (pull request O). Tests against recorded API answers, no
   network.

8. **Tests.**
   - `tools/guard/tests/test_decision_line.py`: `guard.py` alone fails; with a `DECISIONS.md` line it passes;
     docs only passes; a rename out of a listed path fails; removals only in `DECISIONS.md` fail; each of the six
     added places; 3000 entries; a missing field; a second page.
   - For the script: not agent work; agent by opener, by author, by committer; approved head; an older head; a
     short hash; an edited comment; a bot's comment; a stranger's comment; a review of the head; a review of an
     older head; no `identity`; no pull request for the head; two pull requests for the head.
   - `tools/tests/test_workflows.py`: every `uses:` has a 40-hex SHA; no workflow names `pull_request_target`;
     every workflow has a top-level `permissions:` block; no workflow but `agent-approval-check.yml` grants
     `statuses` or `checks` write at top or job level, or `write-all`; no `run:` of the new workflow holds
     `${{ github.event`. What the text reader cannot read fails the file.
   - A row for the fresh target: a repository whose `guard.json` has no `identity` sees an inert job.

9. **Planted breaks**, each tried in a copy under `<scratch>` and each failing a test: the hash is compared as a
   prefix; `updated_at` is not read; the committer is not read; `previous_filename` is not read; `additions` of 0
   passes; the 3000 cap passes; a `uses:` with a tag; `statuses: write` added to `ci.yml`.

## Writable paths

- `.github/workflows/agent-approval-check.yml`
- `.github/rulesets/main.json`
- `tools/guard/decision_line.py`, `tools/guard/approval_check.py`, and under `tools/guard/tests/` only the new
  test files and their recorded API answers
- `tools/orchestration/assert_run.py`, `tools/orchestration/tests/`
- `tools/tests/test_workflows.py`
- `.claude/guard.json`: the one key `identity`
- `evidence/2026-11-30-approval-checks/probes.md`
- `W/result.json` (never committed) and anything under `<scratch>`

## Forbidden paths

- `tools/guard/guard.py` and every existing file under `tools/guard/tests/` (item #109 changes them)
- `.github/workflows/ci.yml`, `.github/workflows/label-lint.yml`, `.github/hooks/`, `install.sh`, `kit.manifest`
- every other key of `.claude/guard.json`, and the rest of `.claude/`
- `tools/tracker/`, `tools/box/`, `tools/egress/`, `tools/rs/`, every other folder under `tools/`
- `DECISIONS.md`, `README.md`, `AGENTS.md`, `docs/`, and the other files of `evidence/`
- everything outside `W` and `<scratch>`

Prose is the orchestrator's: `README.md`, `docs/SYSTEM.md` and the `DECISIONS.md` line of #107 are written from
your report.

## Forbidden actions

- No install and no download: no `pip`, `npm`, `uv add`, `brew`, `curl` or `wget`. The action's source is read
  with `gh api` and nothing of it is run.
- No write to GitHub: no push, no pull request, no merge, no comment, no review, no status, no ruleset call, no
  tracker call. Reads through `gh api` only.
- No test that calls the network; API answers are recorded files.
- No `rm`, `git restore`, `git reset --hard`, `git checkout --`, `git clean` or `git stash`; no `git add .` and no
  `git add -A`: stage by path.
- A call that asks for permission or is denied: stop and report it; do not look for another way. An edit of a
  workflow, of `tools/guard/` or of `.claude/guard.json` asks on the host; the owner answers it.

## What to ignore

- `ruff check W/evidence` reports old files of other items; the gate is `ruff check W/tools`.
- The live rows of #107 (pending, `/approve`, green, a push, pending again) happen on pull request L after this
  one is merged. They are not yours.
- Applying the ruleset is the owner's act 12.
- Probe (h), whether GitHub dismisses a review on a push at a count of 0, is open; the script compares the
  review's commit itself, so it does not depend on the answer.
- Pull requests #123 and the one for item #109 may land while you work; neither touches a file of yours.

## Done evidence

Run each and give its exit code in the result; all must be 0. `PY` is `uv run --offline --no-project --with pytest
--python`, and `-o addopts= --rootdir W` goes on every pytest line.

1. `ruff check W/tools`
2. `PY 3.13 python -m pytest W/tools` (the whole suite; it grows by your tests and loses none)
3. `PY 3.9 python -m pytest W/tools/guard/tests/test_decision_line.py W/tools/tests W/tools/orchestration`
4. `python3 -m json.tool W/.github/rulesets/main.json` and `python3 -m json.tool W/.claude/guard.json`
5. `python3 W/tools/orchestration/assert_run.py ruleset --repo W` against the live repository: it exits non-zero
   and prints exactly the differences this pull request intends (two checks more, the pins, stale approvals
   dismissed). Give its output; this one line is expected to fail until act 12, so report its exit code apart
   from the others.
6. `git -C W status --porcelain` shows only `?? result.json`, and `git -C W diff --name-only BASE..HEAD` names
   only writable paths

## Output format

One JSON object of the shape `worker-result/1` in `W/result.json`: `{"schema": "worker-result/1", "branch":
"feat/approval-checks", "head": "<40-hex commit>", "checks": [{"command": "<command>", "exit_code": 0}],
"not_verified": ["<what was not checked>"]}`. Step 5 of the done evidence goes into `not_verified` with its
output, not into `checks`. The orchestrator checks the file with `python3 tools/orchestration/assert_run.py
worker` and runs the done evidence again.

## Report fields

A report of at most 40 lines beside the result:

- the commits, in order, with what each holds;
- probe (f) row by row, and whether the action or the script was built, with the condition that decided it;
- the full SHA of every `uses:`;
- the permissions each job holds, and why each is needed;
- the `identity` key as committed, and whether the App of act 2 is in it;
- the differences step 5 printed;
- the planted breaks with the test that caught each;
- for each of the six decisions of this brief: built as written, or what stood in the way;
- what the checks do not prove, in your words, for the pull request's text;
- every departure from this brief with its reason, and open risks.

## Size limit

At most 7 commits: the probes; `decision_line.py` with its tests; the approval check with its tests; the workflow
with `test_workflows.py`; `identity`; the ruleset file with `assert_run.py ruleset`; one more only if needed. At
most 200 lines for `approval_check.py`, 150 for `decision_line.py`, 100 for the workflow and 900 new lines of
tests outside recorded answers; stop and report at 250 tool calls. Commits: subject in the imperative with a scope,
at most 72 characters, the body says why, `Refs #107`, checked with `python3 W/tools/commit_msg.py <message file>`.
