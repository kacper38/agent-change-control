# Brief: guard 0.13.0, the guard parts of the agent identity and the owner's approval (tracker item #109)

Worktree (all paths below are relative to it): `<worktree>`, called `W` here. Branch `feat/guard-0.13.0`, cut from
`origin/main` as fetched when the packet starts; the spawn message names that commit, called `BASE` here. Scratch
folder for everything that is not committed: `<scratch>`. Your shell starts in another checkout: never `cd`; use
absolute paths and `git -C W`. The spawn message says what `<worktree>` and `<scratch>` stand for.

Written in a cloud session on 2026-11-30 at `main` `f214685` (guard 0.12.3), which cannot build this packet: there an
edit under `tools/guard/` is denied. It is built on the host, as `docs/PLAN-2026-11-phase-2.md` section 3 says
(pull request M). Beside this brief:

- `today-commands.txt`: 137 shell lines, the seeds of the rows below.
- `today-0.12.3-host.txt`: what guard 0.12.3 answers to each as a host session (104 silent, 18 ask, 15 deny),
  written by `evidence/2026-11-28-rust-toolchain/guard-probe.py`. The "today" words in this brief come from it.

## Goal

Guard 0.13.0: a session cannot act under another identity than the clone's, cannot drop or replace its GitHub
token, cannot read the App's key, cannot approve a pull request, and cannot move the refs the guard reads. In
return, and only once the committed `.claude/guard.json` on `origin/main` holds `approval: required`, the
exact-head merge on the host runs without an ask. Four more places join `guard-config`. This is the guard half of
plan rows 2.1 and 2.2; without it the App's identity and the owner's approval are conventions a session can step
around.

## Decisions not to reopen

Settled by the plan (`docs/PLAN-2026-11-phase-2.md`, section 2 row 2.1b, section 4, section 6 lines 4, 7 and 8) and
by item #109, whose text is frozen:

- No new rule name and no new knob. Each row joins the rule that judges its neighbours today: identity, plumbing
  and refs in `git-guard` and `protected-branch`; token and key in `secret-shell`; approval and merge in
  `tracker-guard`; the four places in `guard-config`; the harness's GitHub tools follow through their shell twins
  in `github-tools`. A reason starts with its rule's name, says what the call does and why a session never does
  it, as the rule's other reasons do.
- Never weaker. Every row and fixture that asks or denies at 0.12.3 keeps its verdict or gets a stricter one, and
  a reason that exists today stays byte for byte. The one exception is the merge below.
- "Another identity" means the committer. `cherry-pick`, `rebase`, `am`, `commit -C` and `commit --amend` stay
  silent: they keep another person's authorship and write the clone's committer.
- `python3 tools/identity/app_token.py setup` is the one accepted writer of the clone's identity. It is silent
  because the guard reads the command and not what the script does; no rule names it. The file does not exist
  yet (pull request L); a row pins the silence.
- The merge: on the host `gh pr merge N --match-head-commit <40-hex SHA>` runs with no ask, and is logged, only
  when `.claude/guard.json` as `refs/remotes/origin/main` holds it has `"approval": "required"`. The hook never
  calls the network. The key is not written in this pull request (plan step 2.7 writes it).
- The box and cloud profiles do not change for the merge: a box still needs its receipt and its path check, and a
  cloud session's ask is still a deny.
- `tools/orchestration/` and `tools/review/` stay out of `guard-config`.
- The version is 0.13.0. The rows of 0.12.3 (item #119) come along unchanged.
- No held-out rows for this version: #109 does not ask for them, and the owner did not object when the
  session said so on 2026-11-30.
- Standard library only, Python 3.9 to 3.13, and the hook stays inside its 3.5 s budget.

Decided in this brief, each for the owner to strike before the packet starts:

1. **`git replace` stays a deny.** #109 says plumbing "asks", and `git replace <object> <replacement>` is denied
   today by `git-guard`. Never weaker wins; the criterion is read as "at least asks".
2. **The identity and credential keys are read on every git call, whatever its subcommand.** `git -c user.name=x
   log` is denied like `git -c user.name=x commit`. Why: `merge`, `revert`, `pull`, `stash`, `tag -a` and `notes`
   write commits too, and a table of such subcommands would be a second list to keep right.
3. **The keys:** `user.*`, `author.*`, `committer.*`, `commit.gpgsign`, `credential.*` and `core.askpass`, in any
   case, at any scope (`--local`, `--global`, `--system`, `--worktree`, `-f`). `author.*`, `committer.*` and
   `core.askpass` are not in the plan's words; they are the same acts under another name (git 2.22 reads
   `author.name`; `core.askPass` is `GIT_ASKPASS` as a setting).
4. **A token assignment is denied whatever command follows it.** `GH_TOKEN=abc python3 -m pytest tools/tracker`
   is denied like `GH_TOKEN=abc gh pr list`. Why: the guard does not know which programs call `gh`. The replay
   says what this costs (report field).
5. **A comment body the guard cannot read asks.** A body from standard input, from an editor or from a file that
   is not a readable regular file of at most 1 MB asks; a readable file is read with the reader the guard already
   uses for scripts, and judged like `--body`.
6. **Any `security` call that names the Keychain entry `agent-app-key` is denied**, a read without `-w`, a delete
   and an `add-generic-password -U` too: the last two replace or remove the key.
7. **Moving `main` by any porcelain is denied, not only by `update-ref` and `branch -f`:** `checkout -B`,
   `switch -C`, `branch -M` and `-C` onto a protected branch, and a refspec whose destination is one. The plan
   names three forms and gives the reason ("a session that moves that ref or `main`"); the reason covers these.

## Scope

Each row kind below is tested "against its silent neighbours": a row that must stay silent stands beside every row
that changes. Every shell row comes as a bare command, as a prefix assignment where it is one, behind `export` and
`env`, by a path (`/usr/bin/git`), in capitals where the tool takes them, inside `sh -c`, in a pipeline and after
`&&`, exactly as far as the rule's reader reads its other rows today. No new reader.

1. **Rows first**, in `tools/guard/tests/test_guard_0130.py` after the pattern of `test_guard_0123.py`, with ids
   per kind, as data: nothing the rows name is run. They are the branch's first commit, before any change to
   `guard.py`; the commit message says the suite is red until the rule commits. Fixtures for both harness shapes
   come from `make_fixtures.py`.

2. **Identity (deny; all silent today).**
   - `git -c <key>=…`, `git --config-env=<key>=…`, for the keys of decision 3, on any subcommand.
   - `git commit --author=…` and `--author …`.
   - `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`, `GIT_COMMITTER_NAME`, `GIT_COMMITTER_EMAIL` set as a prefix, by
     `export`, by `env`, and by `declare -x` or `typeset -x` if the reader reads those today.
   - `git config` that sets, adds, unsets or edits one of the keys, or removes or renames the sections `user`,
     `author`, `committer` or `credential`; `git config --edit`.
   - A write to the clone's git configuration: `.git/config` and `config.worktree`, by a redirection, `tee`,
     `sed -i`, `cp` or `mv` onto it, as far as `guard-config`'s shell reader reads a write today, and by the
     tools `Write`, `Edit` and `MultiEdit`.
   - Silent neighbours: `git log --author=…`, `git config --get user.name`, `git config user.name` (a read),
     `git config --list`, `git commit -m m`, `git commit --amend --no-edit`, `git commit --amend --reset-author`,
     `git push origin feat/x`, `cat .git/config`, `app_token.py setup`, and the porcelain of the settled list.
   - Unchanged: `git config` on a remote's url or refspec still asks with its old reason.

3. **Plumbing (ask; silent today, except `replace`).** `git commit-tree` with or without an identity variable,
   `git hash-object -w -t commit`, `git fast-import`. `git replace` keeps its deny and its reason. Silent
   neighbours: `git hash-object -w <file>` (a blob), `git hash-object -t commit` without `-w`, `git replace -l`.

4. **Token (deny).**
   - New: `GH_TOKEN=<value>` and `GITHUB_TOKEN=<value>` as prefix, `export` and `env`; `GH_CONFIG_DIR=`,
     `GIT_ASKPASS=`, and any variable whose name starts with `GIT_CONFIG_`; `git -c credential.helper=…` (also
     with an empty value); `gh auth login`, `logout`, `switch`, `refresh` and `setup-git`.
   - Kept, with their reasons: an empty `GH_TOKEN=`, `env -u GH_TOKEN`, `unset GH_TOKEN`, `env -i` in front of
     `gh` or `git`, `gh auth token`, `gh auth status --show-token`.
   - Silent neighbours: `gh auth status`, `gh auth --help`, `echo GH_TOKEN=abc`, `grep -rn GH_TOKEN= tools/box`,
     a variable that only holds the name (`MY_GH_TOKEN=abc`, `GH_TOKEN_FILE=/tmp/t`).

5. **Key (deny).** Decision 6; `security export` in any form; `security dump-keychain` keeps its reason. Silent
   neighbours: `security list-keychains`, `security find-generic-password -s other-entry` without `-w`, and the
   name as another tool's argument (`grep -rn agent-app-key docs`).

6. **Approval (deny).**
   - `gh pr review … --approve` and `-a`: an ask today, a deny now, with a reason that says an approval is a
     person's act and the check counts it.
   - A comment whose body has a line that starts with `/approve` after leading blanks: `gh pr comment` with
     `--body` or `-b` (silent today), `gh pr review --comment -b` (silent today), a body file by decision 5. Any
     line of the body counts, not only the first. `gh issue comment` and the issues-comments API keep their
     `tracker-guard` deny and reason.
   - The reviews API: `gh api` with a mutating method on `…/pulls/N/reviews` or `…/pulls/N/reviews/ID/events`
     and a field `event` of `APPROVE` in any case (silent today); `--input <file>` asks. `curl`, `wget`, `http`,
     `https` and `xh` on the same paths of `api.github.com` with `APPROVE` in a body on the line are denied; a
     body from a file asks.
   - GraphQL: a mutation whose name holds `PullRequestReview` and whose document holds `APPROVE` is denied; any
     other mutation asks as today.
   - The harness's tools: the three review tools with `event` `APPROVE` follow their twin to a deny; the same
     tools with a body that has an `/approve` line are denied; `add_issue_comment` keeps its deny.
   - Silent neighbours: `gh pr review 5 --comment -b looks-fine`, `gh pr comment 5 --body "see /approve below"`,
     `gh pr comment 5 --body "ready for review"`, a `GET` on the reviews path, a review tool with `COMMENT`.

7. **Refs (deny).**
   - Kept: `git update-ref` on `refs/heads/<protected>` and on `refs/remotes/…`, each with its reason;
     `git update-ref --stdin` keeps its ask, or its deny with `refs/remotes/` on the line.
   - New: `git branch -f|--force`, `-M` and `-C` whose target is a protected branch; `git checkout -B` and
     `git switch -C` onto one; a refspec of `git fetch` or `git pull` whose destination is a protected branch
     (`feat/x:main`, `main:main`, `+…:refs/heads/main`) or lies under `refs/remotes/` (an ask today); `git fetch
     --refmap=…` with any value.
   - Silent neighbours: `git fetch`, `git fetch origin`, `git fetch --all`, `git remote update`, `git pull`,
     `git pull origin main`, `git fetch origin feat/x:feat/copy`, `git branch -f feat/y HEAD`, `git update-ref
     refs/heads/feat/x HEAD`.

8. **Merge.** Take the form check out of `_box_merge_failed` so that host and box read one form: one simple
   command, `gh pr merge`, a number, exactly one `--match-head-commit` with 40 lower-case hex characters, at most
   one of `--merge`, `--squash`, `--rebase`, and no other word.
   - On the host that form is logged and runs with no ask only when the key holds. The key is read with one git
     call in the event's folder: no network, no replace objects, no inherited `GIT_*` variable, a timeout that
     fits the budget.
   - The ask stays, with today's reason, when: the folder is no repository; the ref or the file is missing; the
     file is not a JSON object; `approval` is absent or holds anything but the string `required`; git fails or
     times out; the file holds `identity` alone. Each is a row against a scratch repository built by the test.
   - The key counts from that ref only. Rows: the working tree's `.claude/guard.json` holds it and the ref does
     not (ask); `.claude/guard.local.json` holds it (ask); a `KZ_` variable names it (ask).
   - Unchanged verdicts, as rows: a short hash, no hash, `--auto` (ask); `--admin` (deny); `--delete-branch`,
     `-R`, a `GH_REPO=` prefix, a second command on the line (ask); `gh api -X PUT …/pulls/N/merge` (ask); the
     harness's `merge_pull_request` (ask). Box and cloud rows answer as at 0.12.3.

9. **`guard-config`.** `tools/egress/`, `tools/box/`, `tools/identity/` and `.github/rulesets/` join the class,
   for the file tools and for shell writes; reads stay silent; `tools/orchestration/` and `tools/review/` stay
   silent. Read `_merge_paths_failed` before you build: it calls `guard_config_class`, so a box will refuse to
   merge a head that changes one of the four places. That is wanted (plan section 3) and is a stricter box
   verdict: name the rows that show it.

10. **Never weaker.** A baseline written by guard 0.12.3 taken out of git at `BASE`, after the pattern of the
    newest baseline in `tools/guard/tests/`, and a test that lists every changed verdict with its decision and
    fails on an unlisted change, on a listed change that did not happen and on any move toward silence. Existing
    rows and fixtures that expect the old verdict are changed and listed; no test is removed or skipped.

11. **Version and recorded answers.** `VERSION = "0.13.0"`; the constant in `tools/rs/guard/src/main.rs` follows
    in the same commit. `golden/guard-0.12.3.jsonl` is moved with `git mv` to `guard-0.13.0.jsonl` and recorded
    again in a commit that holds nothing else; `GOLDEN`, the floors and their comments change in the commit
    before it.

12. **Planted breaks**, each tried in a copy of the guard under `<scratch>` and each failing a test: the
    `approval` read answers true for any file; the key is read from the working tree; a short hash passes the
    form; `-c user.name=` is read on `commit` only; `/approve` is matched on the first line only; one of the
    four places is taken out; `GH_TOKEN=<value>` is denied only in front of `gh`.

## Writable paths

- `tools/guard/guard.py`
- `tools/guard/tests/` (the new test file, the new baseline, `make_fixtures.py`, `fixtures/`, rows that change,
  and under `conformance/` only `conformance_runner.py` for the one constant, `test_conformance.py` for floors
  and comments, and `golden/`)
- the one line of the constant `VERSION` in `tools/rs/guard/src/main.rs`
- `W/result.json` (never committed) and anything under `<scratch>`

## Forbidden paths

- `.claude/` (above all `.claude/guard.json`: `approval` is not written here), `.github/`, `agents/`, `skills/`
- `tools/tracker/`, `tools/box/`, `tools/egress/`, `tools/orchestration/`, every other folder under `tools/`,
  and the rest of `tools/rs/`
- `DECISIONS.md`, `README.md`, `AGENTS.md`, `docs/`, `evidence/`, `kit.manifest`, `install.sh`, `pyproject.toml`
- everything outside `W` and `<scratch>`

Prose is the orchestrator's: `README.md`, `docs/SYSTEM.md` and the `DECISIONS.md` line of #109 are written from
your report.

## Forbidden actions

- No install and no download: no `pip`, `npm`, `uv add`, `brew`, `curl`, `wget`, `cargo`, `rustup` or `rustc`
  call. The Rust program is built only with `sh W/tools/rs/build.sh build` and `test`.
- No push, no pull request, no merge, no comment on an issue or a pull request, no tracker call.
- Nothing a row names is run: no `gh auth`, no `security`, no `git config` on a key of decision 3, no
  `git update-ref`, in `W` or anywhere else. Test repositories are built by the tests under pytest's own
  temporary folder.
- No `rm`, `git restore`, `git reset --hard`, `git checkout --`, `git clean` or `git stash`; no `git add .` and no
  `git add -A`: stage by path.
- No change that makes the guard answer weaker than 0.12.3 for any input, beyond the merge of scope 8.
- A call that asks for permission or is denied: stop and report it; do not look for another way.

## What to ignore

- `ruff check W/evidence` reports old files of other items; the gate is `ruff check W/tools`.
- The conformance tests take five to ten minutes.
- The session that runs you is judged by the guard of the main checkout (0.12.3), not by the one you change.
- `tools/identity/` and `.github/rulesets/` do not exist yet; the rows name paths, not files.
- Pull request #123 (tracker 0.4.0) may land while you work; it touches no file of yours.
- Not built here, to be named in the report as limits and not chased: a setting that carries a credential by
  another road (`http.<url>.extraheader`, `include.path`, `includeIf`); the token cache file pull request L will
  write; inline review comments, which the three "pending review" tools write; a repository whose default branch
  is not `main`; `bin/box`, which is not one of the four places.

## Done evidence

Run each and give its exit code in the result; all must be 0. `PY` is `uv run --offline --no-project --with pytest
--python`, and `-o addopts= --rootdir W` goes on every pytest line.

1. `ruff check W/tools`
2. `PY 3.13 python -m pytest W/tools` (the whole suite; it grows by your tests and loses none)
3. `PY 3.9 python -m pytest W/tools/guard/tests`
4. `python3 W/tools/guard/guard.py version` prints `0.13.0`
5. `python3 W/tools/guard/tests/conformance/conformance_runner.py run --guard "python3 W/tools/guard/guard.py"`:
   every case matches (give the count)
6. `sh W/tools/rs/build.sh build`, then `sh W/tools/rs/build.sh test`, then the runner with
   `--guard "W/tools/rs/bin/guard" --only cli:version`: no case differs
7. `python3 evidence/2026-11-28-rust-toolchain/guard-probe.py W W <scratch>/tel
   evidence/2026-11-30-guard-0.13.0/today-commands.txt`, run from the main checkout as a host session, its output
   kept in `<scratch>/today-0.13.0-host.txt`: compared line by line with `today-0.12.3-host.txt`, no line is
   weaker
8. `git -C W status --porcelain` shows only `?? result.json`, and `git -C W diff --name-only BASE..HEAD` names
   only writable paths

Not yours, and named in `not_verified`: the 45-day replay over the owner's recorded calls, which the orchestrator
runs on the host against 0.12.3 in both boundaries before the pull request is opened.

## Output format

One JSON object of the shape `worker-result/1` in `W/result.json`: `{"schema": "worker-result/1", "branch":
"feat/guard-0.13.0", "head": "<40-hex commit>", "checks": [{"command": "<command>", "exit_code": 0}],
"not_verified": ["<what was not checked>"]}`. The orchestrator checks it with `python3
tools/orchestration/assert_run.py worker` and runs the done evidence again.

## Report fields

A report of at most 40 lines beside the result:

- the commits, in order, with what each holds;
- the counts of new rows and fixtures per kind, and the conformance cases before and after;
- every existing row or fixture whose verdict changed, with its file, old and new verdict;
- the full reason text of each new deny and ask;
- for each of the seven decisions of this brief: built as written, or what stood in the way;
- the lines of step 7 whose verdict changed, as counts per kind;
- the planted breaks with the test that caught each;
- the named limits of "What to ignore", and any further form you found and did not build;
- every departure from this brief with its reason, and open risks.

## Size limit

At most 8 commits: the rows; one per rule touched (`git-guard` with `protected-branch`, `secret-shell`,
`tracker-guard` with `github-tools`, `guard-config`); the baseline with its test; the version with `GOLDEN` and the
floors; the recorded answers. At most 450 changed lines in `guard.py` and 1,200 new lines of tests outside
fixtures and the baseline; stop and report at 300 tool calls. Commits: subject in the imperative with a scope, at
most 72 characters, the body says why, `Refs #109`, checked with `python3 W/tools/commit_msg.py <message file>`.
