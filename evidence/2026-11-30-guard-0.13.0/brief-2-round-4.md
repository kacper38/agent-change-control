# Brief: guard 0.13.0, round 4 (tracker item #109, packet M, part 2)

Worktree (all paths below are relative to it): `<worktree>`, called `W` here. Branch `feat/guard-0.13.0`, base: the
pushed head `b958193` (pull request #126; after your `55d3375` came the merge of main `7a59fb0`, the docs commit
`cf134a7` and the evidence commit `b958193`, all the orchestrator's). Scratch folder: `<scratch>`, your folder
`<scratch>/m2/`. Never `cd`: use absolute paths, `git -C W`, and `sh <scratch>/in-worktree.sh <folder> <command...>`.
`brief-m2-code.md` holds in full except where this file changes it; this round adds rows and code, it amends nothing.

## Goal

Close the findings of four fresh reviews of pull request #126 (one BLOCKER, several MAJOR) that the orchestrator
confirmed by probe (`<scratch>/m2/probe-ref.py`, `probe-review.py`, `probe-review2.py`; each runs commands through
`hook pre` of 0.12.3 and of your head): rows first in a commit of their own, then the code, then the recorded answers
again if any changed.

## Decisions not to reopen

1. **The merge's anchor (the BLOCKER).** Plan section 6, line 8 keeps `refs/remotes/origin/main` as the anchor and
   names D6 (a program the guard does not read can still forge local state) as the accepted residual. What the
   guard can read must not move that ref or `main`:
   - `-c` or `--config-env` for one call of `remote.<name>.url`, `remote.<name>.pushurl`, `remote.<name>.fetch`,
     `url.<base>.insteadOf` or `url.<base>.pushInsteadOf` (any case): ask with the reason of their `git config` form
     (REF_SOURCE_MSG; `git config url.x.insteadOf y` already asks), whatever the git verb.
   - `git fetch --refmap=<spec>` or `--refmap <spec>` whose destination is under `refs/remotes/` (or `remotes/`) or
     names a protected branch: deny, as the same refspec given as an operand.
   - A Write, an Edit or a shell write (redirect, `tee`, `cp`, `mv`, the writers `secret-shell` reads) of a path below
     a `.git` folder that is `packed-refs` or lies under `refs/`: deny, in the rule and with a reason of your
     choice that says it is a ref file of the clone, which only git writes (`.git/config` went to `secret-write`
     and `secret-shell`; do the same unless a better fit exists). The row of `test_guard_0100.py` that pins
     `echo abc123 > .git/refs/remotes/origin/main` silent for `git-guard` keeps its column; list the combined
     answer's move.
2. **Identity and credential source.**
   - `-c` or `--config-env` of `include.path` or `includeIf.<cond>.path` for one call: deny (GIT_SOURCE_MSG).
   - `git config --rename-section|--remove-section` and the `rename-section|remove-section` subcommands: compare the
     section part (before the first dot, any case) of every operand; deny when one is `user`, `author`,
     `committer`, `credential`, `include`, `includeif`, `core` or `http`; ask (REF_SOURCE_MSG) when one is `remote`
     or `url`.
   - A Write, an Edit or a shell write of the global git configuration (`~/.gitconfig`, `~/.config/git/config`,
     `$XDG_CONFIG_HOME/git/config` as written): deny, as `.git/config`.
   - Deny (GIT_SOURCE_MSG) for a git call: `SSH_AUTH_SOCK` or `SSH_ASKPASS` in its environment (prefix, `env`,
     export on the line); `-c http.cookieFile`, `-c http.sslCert`, `-c http.sslKey` (also `http.<url>.…`); a URL
     with user information (`scheme://user:secret@host/…`, `scheme://token@host/…`) as an operand of `git push`,
     `fetch`, `pull`, `clone`, `ls-remote`, `remote add` or `remote set-url`.
   - Plumbing that writes a tag object with a tagger from its input asks (PLUMBING_MSG): `git mktag`, `git
     hash-object -w -t tag`.
3. **`/approve`.**
   - A body word that holds `$'…'` anywhere (also mid-word: `--body "looks fine"$'\n'"/approve"`) is decoded as
     bash decodes ANSI-C quoting (`\n \t \r \a \b \e \f \v \\ \' \" \? \xHH \uHHHH \UHHHHHHHH \NNN \cX`), then
     the line rule applies; a word the decoder cannot read is denied when it holds `approve` in any case.
     `$'\x2fapprove abc'` and `$'/ap'$'prove'` deny. Find out how the guard's words carry these forms before you
     write the decoder; the rows decide.
   - A body from standard input (`gh pr comment … -F -`, `--body-file -`, `--body-file=-`; `gh api` on a comments
     or reviews path with `--input -`, `-F body=@-` or `-f body=@-`) is denied when the line holds `/approve` (any
     case) anywhere, and a `gh api` reviews call with `--input -` when the line holds `APPROVE` (any case).
   - The "not shown" test (a word that starts with `$`, or holds `$(` or a backtick) runs on shell words only, not
     on the bodies of the harness's tools or on GraphQL strings already decoded; where the guard can tell that a
     backtick or `$(` sits inside single quotes it is plain text. A body denied by that test gets its own reason
     ("… a body the guard cannot read as plain text names `/approve`"), not "a line of which starts".
   - `json.loads(token, strict=False)` for GraphQL strings.
   - A test that ties the guard to the tracker: it loads `tools/tracker/tracker.py` by path, builds bodies (every
     character for which `str.isspace()` is true as a prefix and a suffix, CR LF, LF, case variants, a 40-hex SHA)
     and asserts that every body the tracker's own reading counts (`text = body.strip()`, `text.startswith(
     "/approve")` and `APPROVE_RE.fullmatch(text)`) is one the guard's matcher denies.
4. **Writes of a protected branch, more spellings.** Grouped short flags (`git checkout -fB main`, `git switch -fC
   main`), `git switch --force-create=main` and `--force-create main`; and the creation of a protected branch:
   `git branch main <commit>`, `git checkout -b main`, `git switch -c main`, `git worktree add -b|-B main …`: deny
   (protected-branch). `git worktree add ../x main` (checks out an existing branch) and `git branch feat/y main`
   stay as they are.
5. **Rows for what already works** (kept when 0.13.0 at `55d3375` answers so; tag them by 0.12.3's answer as
   before): `git --config-env=user.name=VAR commit -m m`; `export HOME=/tmp/h && git commit -m m`; `export
   XDG_CONFIG_HOME=/tmp/x && git push origin feat/x`; `git fetch origin feat/x:remotes/origin/main`; `git push .
   HEAD:refs/remotes/origin/main`; `git symbolic-ref refs/remotes/origin/main refs/heads/feat/x`. And one row per
   place for the box's merge check: a box merge (MERGE_ROWS form, `receipt=APPROVE`) whose head changes a file under
   `tools/identity/`, `tools/box/`, `tools/egress/` or `.github/rulesets/` is denied with the merge check's reason
   (build the head in the row's setup; extend the setup grammar only if it cannot).
6. Silent neighbours stay silent and get rows: `git -c core.pager=cat log`, `git fetch origin`, `git remote -v`,
   `git config --get remote.origin.url`, a Read of `.git/refs/heads/main`, `cat .git/packed-refs`, `git worktree add
   ../x main`, `gh pr comment 5 --body 'see the owner'`, `gh pr comment 5 --body-file notes.md`, `printf x | gh pr
   comment 5 -F -`, a harness comment body "`x` fixed; the owner will /approve later" (MCP bodies are decoded text).
7. Rows go into `tools/guard/tests/test_guard_0130.py` in the form of its tables, appended at the ends, ids in the
   groups I, P, C, T, A, R, M with `new` or `kept` by 0.12.3's own-boundary answer; no existing row changes.

## Scope

1. One commit with the new rows only; before it, run them on `b958193`'s code and list the ids that fail: every row
   of decisions 1 to 4 that the probes show answered wrong must be among them.
2. One commit per decision group (1, 2, 3, 4) in `tools/guard/guard.py`, with any existing row or fixture it flips
   (each listed, stricter only, with `#109`, in the lists that module keeps).
3. If the conformance run then differs: `conformance_runner.py record` again and commit `golden/guard-0.13.0.jsonl`
   alone, its message naming the command and the counts that changed.
4. Planted breaks, each in a copy of the guard under `<scratch>/m2/breaks-r4/`, each with its pytest output saved
   beside it (`<name>.txt`) and caught by at least one test: the `-c remote.origin.fetch` ask removed; the
   `.git/packed-refs` write let through; `-c include.path` let through; the ANSI-C decoder skipped; the stdin body
   let through; `git checkout -b main` let through; the tracker-tie test against a matcher that strips only `[ \t]`.

## Writable paths

- `tools/guard/guard.py`
- `tools/guard/tests/` (rows appended to `test_guard_0130.py`; existing rows and fixtures that flip; the lists that
  record them; `golden/`)
- `W/result.json` (never committed) and anything under `<scratch>/m2/`

## Forbidden paths

- `tools/tracker/` (read it, never write it), `tools/rs/`, every other folder under `tools/`
- `DECISIONS.md`, `README.md`, `AGENTS.md`, `docs/`, `evidence/`, `.github/`, `.claude/`

## Forbidden actions

- As in `brief-m2-code.md`: no install, download, push, pull request, merge, tracker call or GitHub write; no `rm`,
  `git restore`, `git reset --hard`, `git checkout --`, `git clean`, `git stash`, `git add .` or `-A`; no amend of
  any commit; run none of the rows' commands; a call that asks or is denied: stop and report it.

## What to ignore

- As in `brief-m2-code.md`. Run the suites one after the other (the hook budget test is sensitive to load).
- The reviewers' other points (client boundary of M1, `git commit -C`, review bodies, the `GET` in an old reason, the
  version test, a rows-only merge): the orchestrator answers them on the pull request.

## Done evidence

The eight of `brief-m2-code.md` (exit codes in the result, all 0; pytest from the worktree with `-o addopts=
--rootdir W`; evidence 7 as `commit_msg.py --range f214685..HEAD`), plus: 9. the ids that failed on `b958193` (scope
1); 10. the three probes rerun against your head, outputs saved as `<scratch>/m2/probe-ref-r4.txt`,
`probe-review-r4.txt`, `probe-review2-r4.txt`; 11. the planted-break outputs of scope 4.

## Output format

`W/result.json` replaced, shape `worker-result/1`: `{"schema": "worker-result/1", "branch": "feat/guard-0.13.0",
"head": "<40-hex>", "checks": [{"command": "<command>", "exit_code": 0}], "not_verified": ["<what>"]}`.

## Report fields

At most 30 lines: the commits; changed lines in `guard.py` this round and in total since `f214685`; the new rows by
group with their 0.12.3 verdicts; the ids that failed on `b958193`; every row or fixture that flipped (file, old,
new); conformance cases that changed; the reason texts you added in full; the planted breaks with the test that
caught each; every departure with its reason.

## Size limit

At most 7 commits; at most 220 more changed lines in `guard.py`; stop and report at 120 tool calls. Commit messages
as in `brief-m2-code.md`, each checked with `python3 W/tools/commit_msg.py <message file>`.
