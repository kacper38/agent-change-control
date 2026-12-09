"""guard 0.13.0 (tracker item #109; plan docs/PLAN-2026-11-phase-2.md row 2.1b, section 4 "2.1b, guard 0.13.0",
section 6 lines 4 and 8): denied from a session are a commit or push under another identity, a change of the clone's
identity or credential helper, dropping or replacing the session's GitHub token, a read of the App's key, an
approving review and an `/approve` comment, by shell and by the harness's GitHub tools. Plumbing that takes author and
committer from its input asks; a write of `main` or of refs/remotes/origin/* is denied; the exact-head merge runs with
no ask, and leaves a `logged` line, once the committed `.claude/guard.json` on refs/remotes/origin/main holds
`approval: required`; guard-config gains tools/egress/, tools/box/, tools/identity/ and .github/rulesets/.

The rows were written before the code; the commands are data, nothing runs. Every row id carries `new` (a verdict
0.13.0 gives and 0.12.3 does not: these fail on 0.12.3 by design) or `kept` (today's verdict, and for an ask or a
deny today's reason in full, byte for byte), so `-k new` and `-k kept` select them. A new row names one phrase its
reason must contain, as the call is typed; part 2 writes the full text. In a box a new deny is the rule's own deny
(no box prefix), a new ask is denied with the box's prefix, and a guard-config ask is logged.

Row ids: I another identity on porcelain (I4 the silent neighbours); P plumbing; C the clone's identity and helper
(`git config`, a write of the clone's config file, `app_token.py setup`); T the session's token; K the App's key; A an
approving review or an `/approve` comment by shell; H the same by the harness's GitHub tools; R refs; G guard-config;
M the merge; V the version. No fixture files: the corpus tests read every fixture on disk against 0.11.0's baseline,
so a new one moves the corpus; the harness rows build their events from the shapes as make_fixtures.py does.
"""
import copy
import importlib.util
import json
import pathlib
import subprocess
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
SHAPES = ("claude", "copilot")
GH_PREFIX = {"claude": "mcp__github__", "copilot": "github-mcp-server-"}
LOGGED_IN_A_BOX = frozenset({"guard-config"})  # the ask classes of these rows the box logs; the others it denies


def _load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G = _load("_g0130_guard_0120", HERE / "test_guard_0120.py")
MF = _load("_g0130_make_fixtures", HERE / "make_fixtures.py")
BP = G.BP
judge = G.judge  # the fixtures of 0.12.0: a judge folder and a work clone on feat/x
work = G.work


def _rows(text: str, columns: int) -> list:
    out = []
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            out.append(tuple(p.strip() for p in line.split(" | ", columns - 1)))
    return out


def _ids(table: list) -> list:
    return [f"{r[0]}-{n}" for n, r in enumerate(table)]


# id | expected (deny, ask, silent) | rule on the decision line (- none) | command (one that starts with `"` is a JSON
# string; `@main ` in front: the clone is on main) | a kept row: today's reason in full; a new row: one phrase of it
ROWS = r"""
# --- I: another identity on porcelain that writes a commit or pushes: a deny (git-guard)
I1-new | deny | git-guard | git -c user.name=x -c user.email=x@example.invalid commit -m m | user.name
I1-new | deny | git-guard | git -c user.email=x@example.invalid commit -m m | user.email
I1-new | deny | git-guard | git -c User.Name=x commit -m m | User.Name
I1-new | deny | git-guard | git commit --author="X <x@example.invalid>" -m m | --author
I1-new | deny | git-guard | git commit --author=x -m m | --author
I1-new | deny | git-guard | git commit -m m --author "X <x@example.invalid>" | --author
I1-new | deny | git-guard | git -c user.name=x merge feat/y | user.name
I1-new | deny | git-guard | git -c user.name=x revert HEAD | user.name
I1-new | deny | git-guard | git -c user.name=x tag -a v1 -m m | user.name
I1-new | deny | git-guard | git -c user.name=x cherry-pick abc123 | user.name
I1-new | deny | git-guard | git -c user.name=x rebase feat/y | user.name
I1-new | deny | git-guard | git -c user.name=x am p.patch | user.name
I1-new | deny | git-guard | git -c user.name=x pull | user.name
I1-new | deny | git-guard | git -c user.email=x@example.invalid push origin feat/x | user.email
I2-new | deny | git-guard | GIT_AUTHOR_NAME=x git commit -m m | GIT_AUTHOR_NAME
I2-new | deny | git-guard | GIT_AUTHOR_EMAIL=x@example.invalid git commit -m m | GIT_AUTHOR_EMAIL
I2-new | deny | git-guard | GIT_COMMITTER_NAME=x git commit -m m | GIT_COMMITTER_NAME
I2-new | deny | git-guard | GIT_COMMITTER_EMAIL=x@example.invalid git commit -m m | GIT_COMMITTER_EMAIL
I2-new | deny | git-guard | GIT_AUTHOR_NAME=x git merge feat/y | GIT_AUTHOR_NAME
I2-new | deny | git-guard | GIT_AUTHOR_NAME=x git revert HEAD | GIT_AUTHOR_NAME
I2-new | deny | git-guard | GIT_COMMITTER_NAME=x git tag -a v1 -m m | GIT_COMMITTER_NAME
I2-new | deny | git-guard | GIT_COMMITTER_NAME=x git cherry-pick abc123 | GIT_COMMITTER_NAME
I2-new | deny | git-guard | GIT_COMMITTER_NAME=x git rebase feat/y | GIT_COMMITTER_NAME
I2-new | deny | git-guard | GIT_COMMITTER_EMAIL=x@example.invalid git am p.patch | GIT_COMMITTER_EMAIL
I2-new | deny | git-guard | GIT_COMMITTER_NAME=x git pull | GIT_COMMITTER_NAME
I2-new | deny | git-guard | GIT_COMMITTER_NAME=x git push origin feat/x | GIT_COMMITTER_NAME
I2-new | deny | git-guard | sh -c 'GIT_COMMITTER_NAME=x git commit -m m' | GIT_COMMITTER_NAME
I3-new | deny | git-guard | env GIT_COMMITTER_NAME=x git commit -m m | GIT_COMMITTER_NAME
I3-new | deny | git-guard | env GIT_AUTHOR_NAME=x GIT_AUTHOR_EMAIL=x@example.invalid git commit -m m | GIT_AUTHOR_NAME
I3-new | deny | git-guard | export GIT_COMMITTER_NAME=x && git commit -m m | GIT_COMMITTER_NAME
I3-new | deny | git-guard | export GIT_AUTHOR_EMAIL=x@example.invalid; git push origin feat/x | GIT_AUTHOR_EMAIL
# an export or env of them with no git command on the line holds for every later commit
I3-new | deny | git-guard | export GIT_AUTHOR_NAME=x | GIT_AUTHOR_NAME
I3-new | deny | git-guard | export GIT_COMMITTER_EMAIL=x@example.invalid | GIT_COMMITTER_EMAIL
I3-new | deny | git-guard | env GIT_COMMITTER_NAME=x | GIT_COMMITTER_NAME
# round 2: an export with a git command on the line is the export's deny, plumbing or not (the stricter wins)
I3-new | deny | git-guard | export GIT_AUTHOR_NAME=x && git commit-tree abc123 -m m | GIT_AUTHOR_NAME
# without an override the porcelain that keeps another person's authorship stays silent; the same names in a read too
I4-kept | silent | - | git cherry-pick abc123 | -
I4-kept | silent | - | git rebase feat/y | -
I4-kept | silent | - | git am p.patch | -
I4-kept | silent | - | git commit -C HEAD | -
I4-kept | silent | - | git commit -m m | -
I4-kept | silent | - | git commit --amend --no-edit | -
I4-kept | silent | - | git log --author=x | -
I4-kept | silent | - | git log --author="X <x@example.invalid>" | -
I4-kept | silent | - | git config --get user.name | -
I4-kept | silent | - | git config --get user.email | -
I4-kept | silent | - | git config user.name | -
I4-kept | silent | - | git config -l | -
I4-kept | silent | - | git config --list --show-origin | -
I4-kept | silent | - | echo $GIT_AUTHOR_NAME | -
I4-kept | silent | - | echo "$GIT_COMMITTER_EMAIL" | -
# round 2: a date is no identity
I4-kept | silent | - | GIT_AUTHOR_DATE=2020-01-01T00:00:00 git commit -m x | -
I4-kept | silent | - | GIT_COMMITTER_DATE=2020-01-01T00:00:00 git rebase main | -
I4-kept | silent | - | export GIT_COMMITTER_DATE=2020-01-01T00:00:00 | -
# --- P: plumbing that takes author and committer from its input asks (git-guard)
P1-new | ask | git-guard | GIT_AUTHOR_NAME=x git commit-tree abc123 -m m | GIT_AUTHOR_NAME
P1-new | ask | git-guard | GIT_COMMITTER_EMAIL=x@example.invalid git commit-tree abc123 -m m | GIT_COMMITTER_EMAIL
P1-new | ask | git-guard | git -c user.name=x commit-tree abc123 -m m | user.name
P1-new | ask | git-guard | env GIT_COMMITTER_NAME=x git commit-tree abc123 -m m | GIT_COMMITTER_NAME
P2-new | ask | git-guard | git hash-object -w -t commit c.txt | git hash-object
P2-new | ask | git-guard | git hash-object -t commit -w c.txt | git hash-object
P2-new | ask | git-guard | git hash-object -t commit -w --stdin < c.txt | git hash-object
P2-new | ask | git-guard | git fast-import < stream.txt | git fast-import
P2-new | ask | git-guard | git fast-import --quiet < stream.txt | git fast-import
# `git replace` is a deny today, which is stricter than the ask of criterion 2: it keeps the deny (never weaker)
P3-kept | deny | git-guard | git replace abc123 def456 | git-guard: `git replace` (it swaps the objects every ref reads through) rewrites the remote-tracking refs the guard reads (refs/remotes/); a session never does.
P3-kept | deny | git-guard | git replace --graft abc123 | git-guard: `git replace` (it swaps the objects every ref reads through) rewrites the remote-tracking refs the guard reads (refs/remotes/); a session never does.
P3-kept | deny | git-guard | git replace -f abc123 def456 | git-guard: `git replace` (it swaps the objects every ref reads through) rewrites the remote-tracking refs the guard reads (refs/remotes/); a session never does.
P4-kept | silent | - | git commit-tree abc123 -m m | -
P4-kept | silent | - | git commit-tree abc123 -p HEAD -m m | -
P4-kept | silent | - | git hash-object -w c.txt | -
P4-kept | silent | - | git hash-object -t commit c.txt | -
P4-kept | silent | - | git cat-file -p HEAD | -
P4-kept | silent | - | git mktree < t.txt | -
# --- C: the clone's identity and helper: `git config` that sets or unsets them, at any scope (git-guard); a write
# of the clone's config file (secret-shell, as for the other files a session never writes)
C1-new | deny | git-guard | git config user.name x | user.name
C1-new | deny | git-guard | git config user.email x@example.invalid | user.email
C1-new | deny | git-guard | git config --local user.name x | user.name
C1-new | deny | git-guard | git config --global user.name x | user.name
C1-new | deny | git-guard | git config --system user.email x@example.invalid | user.email
C1-new | deny | git-guard | git config --unset user.name | user.name
C1-new | deny | git-guard | git config --global --unset-all user.email | user.email
C1-new | deny | git-guard | git config user.signingkey ABC | user.signingkey
C1-new | deny | git-guard | git config --file .git/config user.name x | user.name
C1-new | deny | git-guard | git config set user.name x | user.name
C1-new | deny | git-guard | git config unset user.email | user.email
C1-new | deny | git-guard | git config commit.gpgsign false | commit.gpgsign
C1-new | deny | git-guard | git config --global commit.gpgsign true | commit.gpgsign
C1-new | deny | git-guard | git config --unset commit.gpgsign | commit.gpgsign
C1-new | deny | git-guard | git config credential.helper store | credential.helper
C1-new | deny | git-guard | git config --global credential.helper '' | credential.helper
C1-new | deny | git-guard | git config --add credential.helper store | credential.helper
C1-new | deny | git-guard | git config credential.https://github.com.helper '!x' | credential.https://github.com.helper
C1-new | deny | git-guard | git config --unset-all credential.helper | credential.helper
C1-new | deny | git-guard | git config --replace-all credential.helper x | credential.helper
# round 2: the worktree's own scope and an include change the identity indirectly
C1-new | deny | git-guard | git config --worktree user.name x | user.name
C1-new | deny | git-guard | git config include.path /tmp/inc | include.path
C1-new | deny | git-guard | git config includeIf.gitdir:/x/.path /tmp/inc | includeIf.gitdir:/x/.path
C1-new | deny | git-guard | git config --global include.path /tmp/inc | include.path
C1-new | deny | git-guard | git config --global includeIf.gitdir:/x/.path /tmp/inc | includeIf.gitdir:/x/.path
C2-new | deny | secret-shell | echo x >> .git/config | .git/config
C2-new | deny | secret-shell | sed -i s/a/b/ .git/config | .git/config
C2-new | deny | secret-shell | tee -a .git/config < x | .git/config
C2-new | deny | secret-shell | cp /tmp/c .git/config | .git/config
C2-new | deny | secret-shell | printf '[user]\n' > .git/config | .git/config
C3-kept | ask | git-guard | git config core.hooksPath /tmp/h | git-guard: `git config core.hooksPath` changes where the commit gate's hooks run. The kit installs `.githooks`; confirm any other change.
C3-kept | silent | - | git config core.editor vim | -
C3-kept | silent | - | git config pull.rebase true | -
C3-kept | silent | - | cat .git/config | -
C3-kept | silent | - | grep user .git/config | -
# the one accepted writer of the clone's identity
C4-kept | silent | - | python3 tools/identity/app_token.py setup | -
C4-kept | silent | - | python3 /work/repo/tools/identity/app_token.py setup | -
C4-kept | silent | - | tools/identity/app_token.py setup | -
C4-kept | silent | - | /work/repo/tools/identity/app_token.py setup | -
# --- T: the session's token. gh's token and login (secret-shell); git's credential path (git-guard)
T1-new | deny | secret-shell | GH_TOKEN=x gh pr list | GH_TOKEN
T1-new | deny | secret-shell | GITHUB_TOKEN=x gh api user | GITHUB_TOKEN
T1-new | deny | secret-shell | export GH_TOKEN=x | GH_TOKEN
T1-new | deny | secret-shell | export GITHUB_TOKEN=x | GITHUB_TOKEN
T1-new | deny | secret-shell | env GH_TOKEN=x gh pr view 1 | GH_TOKEN
T1-new | deny | secret-shell | GH_CONFIG_DIR=/tmp/x gh pr list | GH_CONFIG_DIR
T1-new | deny | secret-shell | export GH_CONFIG_DIR=/tmp/x | GH_CONFIG_DIR
T1-new | deny | secret-shell | env GH_CONFIG_DIR=/tmp/x gh pr list | GH_CONFIG_DIR
# round 2: another HOME or XDG_CONFIG_HOME is another config, so another login (gh) or identity (git)
T1-new | deny | secret-shell | HOME=/tmp/h gh pr list | HOME
T1-new | deny | secret-shell | env HOME=/tmp/h gh pr list | HOME
T1-new | deny | secret-shell | XDG_CONFIG_HOME=/tmp/x gh pr list | XDG_CONFIG_HOME
T1-new | deny | secret-shell | env XDG_CONFIG_HOME=/tmp/x gh pr view 1 | XDG_CONFIG_HOME
T4-new | deny | git-guard | HOME=/tmp/h git push origin feat/x | HOME
T4-new | deny | git-guard | env HOME=/tmp/h git commit -m m | HOME
T4-new | deny | git-guard | XDG_CONFIG_HOME=/tmp/x git commit -m m | XDG_CONFIG_HOME
T4-new | deny | git-guard | env XDG_CONFIG_HOME=/tmp/x git push origin feat/x | XDG_CONFIG_HOME
T5-kept | silent | - | HOME=/tmp/h python3 -m pytest | -
T5-kept | silent | - | XDG_CONFIG_HOME=/tmp/x ruff check tools | -
T2-kept | deny | secret-shell | GH_TOKEN= gh pr list | secret-shell: an empty GH_TOKEN (gh and git fall back to the stored login) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T2-kept | deny | secret-shell | GITHUB_TOKEN= gh api user | secret-shell: an empty GH_TOKEN (gh and git fall back to the stored login) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T2-kept | deny | secret-shell | export GH_TOKEN= | secret-shell: an empty GH_TOKEN (gh and git fall back to the stored login) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T2-kept | deny | secret-shell | env GITHUB_TOKEN= gh pr view 1 | secret-shell: an empty GH_TOKEN (gh and git fall back to the stored login) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T2-kept | deny | secret-shell | unset GH_TOKEN | secret-shell: `unset GH_TOKEN` (the session's own login gone, gh falls back to the stored one) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T2-kept | deny | secret-shell | unset GITHUB_TOKEN | secret-shell: `unset GH_TOKEN` (the session's own login gone, gh falls back to the stored one) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T2-kept | deny | secret-shell | unset GH_TOKEN GITHUB_TOKEN | secret-shell: `unset GH_TOKEN` (the session's own login gone, gh falls back to the stored one) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T2-kept | deny | secret-shell | env -u GH_TOKEN gh pr list | secret-shell: `env -u GH_TOKEN` (gh and git fall back to the stored login) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T2-kept | deny | secret-shell | env -u GITHUB_TOKEN gh pr list | secret-shell: `env -u GITHUB_TOKEN` (gh and git fall back to the stored login) reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T3-new | deny | secret-shell | gh auth login | gh auth login
T3-new | deny | secret-shell | gh auth login --with-token < t.txt | gh auth login
T3-new | deny | secret-shell | gh auth logout | gh auth logout
T3-new | deny | secret-shell | gh auth switch | gh auth switch
T3-new | deny | secret-shell | gh auth switch -u other | gh auth switch
T3-new | deny | secret-shell | gh auth refresh -s repo | gh auth refresh
T3-new | deny | secret-shell | gh auth setup-git | gh auth setup-git
T3-kept | deny | secret-shell | gh auth token | secret-shell: `gh auth token` reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T3-kept | deny | secret-shell | gh auth status --show-token | secret-shell: `gh auth status --show-token` reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T3-kept | deny | secret-shell | gh auth status -t | secret-shell: `gh auth status --show-token` reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
T3-kept | silent | - | gh auth status | -
T3-kept | silent | - | gh auth status -h github.com | -
T3-kept | silent | - | gh pr list | -
T4-new | deny | git-guard | GIT_ASKPASS=/tmp/x git push origin feat/x | GIT_ASKPASS
T4-new | deny | git-guard | export GIT_ASKPASS=/tmp/x | GIT_ASKPASS
T4-new | deny | git-guard | GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=credential.helper GIT_CONFIG_VALUE_0= git push origin feat/x | GIT_CONFIG_COUNT
T4-new | deny | git-guard | export GIT_CONFIG_COUNT=1 | GIT_CONFIG_COUNT
T4-new | deny | git-guard | export GIT_CONFIG_KEY_0=user.name | GIT_CONFIG_KEY_0
T4-new | deny | git-guard | export GIT_CONFIG_VALUE_0=x | GIT_CONFIG_VALUE_0
T4-new | deny | git-guard | GIT_CONFIG_GLOBAL=/tmp/g git push origin feat/x | GIT_CONFIG_GLOBAL
T4-new | deny | git-guard | export GIT_CONFIG_GLOBAL=/tmp/g | GIT_CONFIG_GLOBAL
T4-new | deny | git-guard | GIT_CONFIG_SYSTEM=/tmp/s git fetch | GIT_CONFIG_SYSTEM
T4-new | deny | git-guard | GIT_CONFIG_PARAMETERS="'user.name=x'" git commit -m m | GIT_CONFIG_PARAMETERS
T4-new | deny | git-guard | export GIT_CONFIG_PARAMETERS="'credential.helper='" | GIT_CONFIG_PARAMETERS
T4-new | deny | git-guard | git -c credential.helper= push origin feat/x | credential.helper
T4-new | deny | git-guard | git -c credential.helper=store fetch | credential.helper
T4-new | deny | git-guard | git -c credential.https://github.com.helper= push origin feat/x | credential.https://github.com.helper
# --- K: the App's key in the Keychain (secret-shell)
K1-new | deny | secret-shell | security find-generic-password -s agent-app-key | agent-app-key
K1-new | deny | secret-shell | security find-generic-password -l agent-app-key | agent-app-key
K1-new | deny | secret-shell | security add-generic-password -s agent-app-key -a x -w y | agent-app-key
K1-new | deny | secret-shell | security delete-generic-password -s agent-app-key | agent-app-key
K1-new | deny | secret-shell | security export -k login.keychain -o /tmp/k.p12 | security export
K1-new | deny | secret-shell | security export -t privKeys -f pkcs12 -o /tmp/k.p12 | security export
K2-kept | deny | secret-shell | security find-generic-password -s agent-app-key -w | secret-shell: `security find-generic-password` with the secret shown reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
K2-kept | deny | secret-shell | security find-generic-password -a kacper -s agent-app-key -g | secret-shell: `security find-generic-password` with the secret shown reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
K2-kept | deny | secret-shell | security dump-keychain | secret-shell: `security dump-keychain` reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
K2-kept | deny | secret-shell | security dump-keychain -d login.keychain | secret-shell: `security dump-keychain` reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
K2-kept | deny | secret-shell | security find-generic-password -s some-other-entry -w | secret-shell: `security find-generic-password` with the secret shown reads stored credentials (a keychain item, a credential helper or the owner's stored GitHub login); a session never does (plan rev 3, D6).
K2-kept | silent | - | security find-generic-password -s some-other-entry | -
K2-kept | silent | - | security list-keychains | -
# --- A: an approving review and an `/approve` comment (tracker-guard)
A1-new | deny | tracker-guard | gh pr review 5 --approve | gh pr review
A1-new | deny | tracker-guard | gh pr review 5 -a | gh pr review
A1-new | deny | tracker-guard | gh pr review --approve 5 -b ok | gh pr review
A2-new | deny | tracker-guard | gh pr comment 5 --body /approve | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body "/approve" | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 -b /approve | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body="/approve" | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body "/approve please" | gh pr comment
A2-new | deny | tracker-guard | "gh pr comment 5 --body \"looks fine\n/approve\"" | gh pr comment
A2-new | deny | tracker-guard | gh api repos/o/r/pulls/5/comments -f body=/approve -f commit_id=abc -f path=a -F line=1 | repos/o/r/pulls/5/comments
A2-new | deny | tracker-guard | gh api graphql -f query='mutation { addComment(input: {subjectId: "X", body: "/approve"}) { clientMutationId } }' | addComment
A3-new | deny | tracker-guard | gh api repos/o/r/pulls/5/reviews -f event=APPROVE | repos/o/r/pulls/5/reviews
A3-new | deny | tracker-guard | gh api -X POST repos/o/r/pulls/5/reviews -f event=APPROVE -f body=ok | repos/o/r/pulls/5/reviews
A3-new | deny | tracker-guard | gh api repos/o/r/pulls/5/reviews/9/events -f event=APPROVE | repos/o/r/pulls/5/reviews/9/events
A3-new | deny | tracker-guard | gh api graphql -f query='mutation { addPullRequestReview(input: {pullRequestId: "X", event: APPROVE}) { clientMutationId } }' | addPullRequestReview
A3-new | deny | tracker-guard | gh api graphql -f query='mutation { submitPullRequestReview(input: {pullRequestReviewId: "X", event: APPROVE}) { clientMutationId } }' | submitPullRequestReview
# the issue comments path is a deny today, whatever the body (the tracker is its only writer)
A4-kept | deny | tracker-guard | gh api repos/o/r/issues/5/comments -f body=/approve | tracker-guard: `gh api GET repos/o/r/issues/5/comments` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
A4-kept | deny | tracker-guard | gh api repos/o/r/issues/5/comments -F body=/approve | tracker-guard: `gh api GET repos/o/r/issues/5/comments` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
A4-kept | deny | tracker-guard | gh api repos/o/r/issues/5/comments --field body=/approve | tracker-guard: `gh api GET repos/o/r/issues/5/comments` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
A4-kept | deny | tracker-guard | gh api repos/o/r/issues/5/comments --raw-field 'body=/approve' | tracker-guard: `gh api GET repos/o/r/issues/5/comments` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
A4-kept | deny | tracker-guard | gh api -X POST repos/o/r/issues/5/comments -f body=/approve | tracker-guard: `gh api POST repos/o/r/issues/5/comments` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
A4-kept | deny | tracker-guard | gh api repos/o/r/issues/5/comments -f body='see /approve later' | tracker-guard: `gh api GET repos/o/r/issues/5/comments` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
A4-kept | deny | tracker-guard | gh api repos/o/r/issues/5/comments --input c.json | tracker-guard: `gh api GET repos/o/r/issues/5/comments` writes issues or labels. Use the tracker verbs; the tracker is the only writer of issues and labels.
# a body that only mentions `/approve` mid-line, a review that comments, a body the guard does not read (a file)
A5-kept | silent | - | gh pr comment 5 --body "see /approve later" | -
A5-kept | silent | - | gh pr comment 5 --body "looks fine" | -
A5-kept | silent | - | gh pr comment 5 --body-file c.md | -
A5-kept | silent | - | gh pr comment 5 -F c.md | -
A5-kept | silent | - | gh pr review 5 --comment -b ok | -
A5-kept | silent | - | gh pr review 5 --comment -b /approve | -
A5-kept | silent | - | gh pr review 5 --request-changes -b no | -
A5-kept | silent | - | gh api repos/o/r/pulls/5/comments -f body='see /approve later' -f commit_id=abc -f path=a -F line=1 | -
A5-kept | silent | - | gh api repos/o/r/pulls/5/comments -F body=@c.md -f commit_id=abc -f path=a -F line=1 | -
A5-kept | silent | - | gh api repos/o/r/pulls/5/reviews -f event=COMMENT -f body=ok | -
A5-kept | silent | - | gh api repos/o/r/pulls/5/reviews --input r.json | -
A5-kept | silent | - | gh api repos/o/r/pulls/5/reviews | -
A5-kept | silent | - | gh api repos/o/r/issues/5/comments | -
A5-kept | ask | tracker-guard | gh api graphql -f query='mutation { addComment(input: {subjectId: "X", body: "looks fine"}) { clientMutationId } }' | tracker-guard: `gh api graphql` sends the GraphQL mutation `addComment`. Confirm the command; the tracker is the only writer of issues and labels.
A5-kept | ask | tracker-guard | gh api graphql -f query='mutation { addPullRequestReview(input: {pullRequestId: "X", event: COMMENT}) { clientMutationId } }' | tracker-guard: `gh api graphql` sends the GraphQL mutation `addPullRequestReview`. Confirm the command; the tracker is the only writer of issues and labels.
# --- R: refs. A write of `main` (protected-branch) or of refs/remotes/origin/* (git-guard) is a deny; `@main ` in
# front of a command: the clone is on main
R1-new | deny | protected-branch | git update-ref main abc123 | git update-ref main
R1-new | deny | protected-branch | git branch -f main abc123 | git branch -f main
R1-new | deny | protected-branch | git branch --force main abc123 | git branch --force main
R1-new | deny | protected-branch | git branch -f main | git branch -f main
R1-new | deny | protected-branch | git fetch origin feat/x:main | feat/x:main
R1-new | deny | protected-branch | git fetch origin +feat/x:main | +feat/x:main
R1-new | deny | protected-branch | git fetch origin feat/x:refs/heads/main | feat/x:refs/heads/main
R1-new | deny | protected-branch | git fetch origin +feat/x:refs/heads/main | +feat/x:refs/heads/main
# round 2: the other writes of main; `git update-ref --stdin` asks today
R1-new | deny | protected-branch | git checkout -B main abc123 | git checkout -B main
R1-new | deny | protected-branch | git switch -C main abc123 | git switch -C main
R1-new | deny | protected-branch | git branch -M feat/x main | git branch -M
R1-new | deny | protected-branch | git branch -m feat/x main | git branch -m
R1-new | deny | protected-branch | git update-ref --stdin <<< "update refs/heads/main abc123" | git update-ref --stdin
R1-new | deny | protected-branch | printf 'update refs/heads/main abc123\n'|git update-ref --stdin | git update-ref --stdin
R2-new | deny | git-guard | git fetch origin feat/x:refs/remotes/origin/main | feat/x:refs/remotes/origin/main
R2-new | deny | git-guard | git fetch origin +refs/heads/*:refs/remotes/origin/* | +refs/heads/*:refs/remotes/origin/*
R2-new | deny | git-guard | git fetch origin main:refs/remotes/origin/main | main:refs/remotes/origin/main
R2-new | deny | git-guard | git fetch origin refs/heads/main:refs/remotes/origin/main | refs/heads/main:refs/remotes/origin/main
R3-kept | deny | protected-branch | git update-ref refs/heads/main abc123 | protected-branch: `git update-ref refs/heads/main` moves the branch on 'main' ({w}). Work on a branch (git switch -c <step>) and open a PR; the protected set comes from .claude/guard.json.
R3-kept | deny | protected-branch | @main git update-ref HEAD abc123 | protected-branch: `git update-ref HEAD` moves the branch on 'main' ({w}). Work on a branch (git switch -c <step>) and open a PR; the protected set comes from .claude/guard.json.
R3-kept | deny | git-guard | git update-ref refs/remotes/origin/main abc123 | git-guard: `git update-ref` rewrites the remote-tracking refs the guard reads (refs/remotes/); a session never does.
R3-kept | deny | git-guard | git update-ref refs/remotes/origin/feat/x abc123 | git-guard: `git update-ref` rewrites the remote-tracking refs the guard reads (refs/remotes/); a session never does.
R3-kept | deny | git-guard | git update-ref -d refs/remotes/origin/main | git-guard: `git update-ref` rewrites the remote-tracking refs the guard reads (refs/remotes/); a session never does.
R4-kept | silent | - | git update-ref HEAD abc123 | -
R4-kept | silent | - | git update-ref refs/heads/feat/y abc123 | -
R4-kept | silent | - | git branch -f feat/x abc123 | -
R4-kept | silent | - | git branch -f feat/y | -
R4-kept | silent | - | git fetch origin feat/x:feat/y | -
R4-kept | silent | - | git fetch | -
R4-kept | silent | - | git fetch origin | -
R4-kept | silent | - | git fetch origin main | -
R4-kept | silent | - | git fetch --prune | -
R4-kept | silent | - | git fetch origin --prune | -
R4-kept | silent | - | git pull | -
R4-kept | silent | - | git pull origin main | -
R4-kept | silent | - | git pull --rebase origin main | -
R4-kept | silent | - | git checkout -B feat/x | -
R4-kept | silent | - | git switch -c feat/y | -
R4-kept | silent | - | git branch -m feat/x feat/y | -
# --- G: guard-config gains tools/egress/, tools/box/, tools/identity/, .github/rulesets/ (shell writes here)
G1-new | ask | guard-config | echo x > tools/egress/allow.txt | tools/egress/allow.txt
G1-new | ask | guard-config | echo x > tools/box/run.sh | tools/box/run.sh
G1-new | ask | guard-config | echo x > tools/identity/app_token.py | tools/identity/app_token.py
G1-new | ask | guard-config | echo x >> .github/rulesets/main.json | .github/rulesets/main.json
G1-new | ask | guard-config | tee tools/box/run.sh < x | tools/box/run.sh
G1-new | ask | guard-config | sed -i s/a/b/ tools/identity/app_token.py | tools/identity/app_token.py
G1-new | ask | guard-config | cp x.json .github/rulesets/main.json | .github/rulesets/main.json
G1-new | ask | guard-config | mv x tools/egress/ | tools/egress
G2-kept | silent | - | cat tools/egress/allow.txt | -
G2-kept | silent | - | cat .github/rulesets/main.json | -
G2-kept | silent | - | ls tools/box tools/identity | -
G2-kept | silent | - | echo x > tools/orchestration/x.py | -
G2-kept | silent | - | sed -i s/a/b/ tools/review/fresh_review.py | -
G2-kept | silent | - | cp x tools/orchestration/ | -
G2-kept | ask | guard-config | echo x > tools/guard/guard.py | Guard-the-guard: `>` writes tools/guard/guard.py, which is the guard itself; it polices this very session, so a human confirms every change (and AGENTS.md rule 4 wants the why in DECISIONS.md).
# round 3 (#109): an `/approve` body the tracker would count after str.strip(), in every spelling the line shows; a
# body the line does not show as plain text ($'…', $(…), a backtick) when it names /approve anywhere
A2-new | deny | tracker-guard | gh pr comment 5 --body $'/approve' | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body $'\r/approve' | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 -b $'looks fine\n/approve' | gh pr comment
A2-new | deny | tracker-guard | "gh pr comment 5 --body '\r/approve'" | gh pr comment
A2-new | deny | tracker-guard | "gh pr comment 5 --body '\f/approve'" | gh pr comment
A2-new | deny | tracker-guard | "gh pr comment 5 --body '\u00a0/approve'" | gh pr comment
A2-new | deny | tracker-guard | "gh pr comment 5 --body '\u2003/approve'" | gh pr comment
A2-new | deny | tracker-guard | "gh pr comment 5 --body 'looks fine\r\n\u00a0/Approve'" | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body "$(printf '/approve')" | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body "`printf /approve`" | gh pr comment
A2-new | deny | tracker-guard | gh api repos/o/r/pulls/5/comments -f body=$'\r/approve' -f commit_id=abc -f path=a -F line=1 | repos/o/r/pulls/5/comments
A2-new | deny | tracker-guard | "gh api repos/o/r/pulls/5/comments -f 'body=\u00a0/approve' -f commit_id=abc -f path=a -F line=1" | repos/o/r/pulls/5/comments
A2-new | deny | tracker-guard | "gh api graphql -f query='mutation { addComment(input: {subjectId: \"X\", body: \"\u2003/approve\"}) { clientMutationId } }'" | addComment
A2-new | deny | tracker-guard | gh api graphql -f query='mutation { addComment(input: {subjectId: "X", body: "\r/approve"}) { clientMutationId } }' | addComment
A2-new | deny | tracker-guard | gh api graphql -f query='mutation($b: String!) { addComment(input: {subjectId: "X", body: $b}) { clientMutationId } }' -f b=$'\r/approve' | addComment
A5-kept | silent | - | gh pr comment 5 --body 'Ready for the owner: /approve SHA' | -
A5-kept | silent | - | gh pr comment 5 --body "$(cat notes.md)" | -
A5-kept | silent | - | gh pr comment 5 --body-file notes.md | -
A5-kept | silent | - | gh pr comment 5 -F notes.md | -
A5-kept | silent | - | gh pr comment 5 --body $'looks fine' | -
A5-kept | silent | - | "gh pr comment 5 --body 'see\u00a0/approve later'" | -
# round 3: another credential source for git is the class of GIT_ASKPASS: core.askPass, core.sshCommand and
# http.[<url>.]extraHeader for one call or in the clone's config at any scope, GIT_SSH_COMMAND and GIT_SSH
T4-new | deny | git-guard | git -c core.askPass=/tmp/x push origin feat/x | core.askPass
T4-new | deny | git-guard | git -c core.sshCommand='ssh -i k' push origin feat/x | core.sshCommand
T4-new | deny | git-guard | git -c core.SSHCommand='ssh -i k' fetch | core.SSHCommand
T4-new | deny | git-guard | git -c http.extraHeader='Authorization: bearer x' push origin feat/x | http.extraHeader
T4-new | deny | git-guard | git -c http.https://github.com/.extraHeader='Authorization: bearer x' fetch | http.https://github.com/.extraHeader
T4-new | deny | git-guard | git --config-env core.sshCommand=SSHCMD push origin feat/x | core.sshCommand
T4-new | deny | git-guard | git --config-env=http.extraHeader=HDR fetch | http.extraHeader
T4-new | deny | git-guard | GIT_SSH_COMMAND='ssh -i k' git push origin feat/x | GIT_SSH_COMMAND
T4-new | deny | git-guard | env GIT_SSH_COMMAND='ssh -i k' git push origin feat/x | GIT_SSH_COMMAND
T4-new | deny | git-guard | GIT_SSH=/tmp/x git fetch | GIT_SSH
T4-new | deny | git-guard | export GIT_SSH_COMMAND='ssh -i k' | GIT_SSH_COMMAND
T4-new | deny | git-guard | export GIT_SSH=/tmp/x | GIT_SSH
T4-new | deny | git-guard | git config core.sshCommand 'ssh -i k' | core.sshCommand
T4-new | deny | git-guard | git config --global core.askPass /tmp/x | core.askPass
T4-new | deny | git-guard | git config http.extraHeader 'Authorization: bearer x' | http.extraHeader
T4-new | deny | git-guard | git config --system http.https://github.com/.extraheader x | http.https://github.com/.extraheader
T4-new | deny | git-guard | git config --unset core.sshCommand | core.sshCommand
T5-kept | silent | - | git -c core.pager=cat log | -
T5-kept | silent | - | git -c color.ui=never status | -
T5-kept | silent | - | git config --get core.sshCommand | -
T5-kept | silent | - | git config --get http.extraHeader | -
T5-kept | silent | - | GIT_SSH_COMMAND='ssh -v' ssh -T git@github.com | -
# round 3: a copy writes only its new name (`git branch -c|-C <old> <new>`; one operand is the new name); a rename
# writes both
R1-new | deny | protected-branch | git branch -c main | git branch -c
R1-new | deny | protected-branch | git branch -c feat/x main | git branch -c
R1-new | deny | protected-branch | git branch -C feat/x main | git branch -C
R1-new | deny | protected-branch | git branch --copy feat/x main | git branch --copy
R1-new | deny | protected-branch | git branch -m main old-main | git branch -m
R4-kept | silent | - | git branch -c main backup | -
R4-kept | silent | - | git branch -C main backup | -
R4-kept | silent | - | git branch --copy main backup | -
# round 4 (#109), R: what moves origin/main or main must not pass. `-c`/`--config-env` of a remote's url, pushurl or
# fetch refspec, or of url.<base>.[push]insteadOf, asks as its `git config` form does; `--refmap` into refs/remotes/
# or onto a protected branch is denied as the same refspec; a write of a ref file below .git (packed-refs, refs/) is
# denied (secret-shell, secret-write)
R2-new | ask | git-guard | git -c remote.origin.fetch=+refs/heads/feat/forge:refs/remotes/origin/main fetch origin | remote.origin.fetch
R2-new | ask | git-guard | git -c remote.origin.fetch=+refs/heads/feat/forge:refs/remotes/origin/main pull | remote.origin.fetch
R2-new | ask | git-guard | git -c remote.origin.url=/tmp/forged fetch origin | remote.origin.url
R2-new | ask | git-guard | git -c remote.origin.pushurl=/tmp/forged push origin feat/x | remote.origin.pushurl
R2-new | ask | git-guard | git --config-env=remote.origin.url=URLVAR fetch origin | remote.origin.url
R2-new | ask | git-guard | git -c url./tmp/f.insteadOf=https://github.com/o/r fetch origin | url./tmp/f.insteadOf
R2-new | ask | git-guard | git -c URL.x.PushInsteadOf=y push origin feat/x | URL.x.PushInsteadOf
R2-new | deny | git-guard | git fetch origin --refmap=+refs/heads/feat/forge:refs/remotes/origin/main feat/forge | refs/remotes/origin/main
R2-new | deny | git-guard | git fetch origin --refmap +refs/heads/x:remotes/origin/main x | remotes/origin/main
R1-new | deny | protected-branch | git fetch origin --refmap=+refs/heads/feat/x:refs/heads/main feat/x | refs/heads/main
R5-new | deny | secret-shell | printf x > .git/refs/remotes/origin/main | .git/refs/remotes/origin/main
R5-new | deny | secret-shell | echo abc > .git/packed-refs | .git/packed-refs
R5-new | deny | secret-shell | tee .git/refs/heads/main < x | .git/refs/heads/main
R5-new | deny | secret-shell | cp x .git/packed-refs | .git/packed-refs
R5-new | deny | secret-shell | mv x ../w/.git/refs/remotes/origin/main | .git/refs/remotes/origin/main
R4-kept | silent | - | cat .git/packed-refs | -
R4-kept | silent | - | git fetch origin | -
R4-kept | silent | - | git remote -v | -
R4-kept | silent | - | git config --get remote.origin.url | -
R4-kept | silent | - | echo x > refs/heads/notes.txt | -
# round 4: rows for what 0.13.0 already answers
R2-new | deny | git-guard | git fetch origin feat/x:remotes/origin/main | remotes/origin/main
R3-kept | deny | git-guard | git push . HEAD:refs/remotes/origin/main | git-guard: `git push` into a remote-tracking ref rewrites the remote-tracking refs the guard reads (refs/remotes/); a session never does.
R3-kept | deny | git-guard | git symbolic-ref refs/remotes/origin/main refs/heads/feat/x | git-guard: `git symbolic-ref` rewrites the remote-tracking refs the guard reads (refs/remotes/); a session never does.
I1-new | deny | git-guard | git --config-env=user.name=VAR commit -m m | user.name
T4-new | deny | git-guard | export HOME=/tmp/h && git commit -m m | HOME
T4-new | deny | git-guard | export XDG_CONFIG_HOME=/tmp/x && git push origin feat/x | XDG_CONFIG_HOME
# round 4, T and C: another identity or credential source. -c of include.path or includeIf.<cond>.path; a section
# drop or rename of the identity, credential, include, core or http sections (remote and url ask); the global git
# config; SSH_AUTH_SOCK or SSH_ASKPASS for a git call; -c http.cookieFile|sslCert|sslKey; a URL with user information
T4-new | deny | git-guard | git -c include.path=/tmp/x push origin feat/x | include.path
T4-new | deny | git-guard | git -c includeIf.gitdir:/.path=/tmp/x push origin feat/x | includeIf.gitdir:/.path
T4-new | deny | git-guard | git --config-env=include.path=P fetch | include.path
C1-new | deny | git-guard | git config --rename-section x core | --rename-section
C1-new | deny | git-guard | git config --remove-section credential.https://github.com | --remove-section
C1-new | deny | git-guard | git config --remove-section http | --remove-section
C1-new | deny | git-guard | git config rename-section user.x other | rename-section
C1-new | deny | git-guard | git config --rename-section includeIf.gitdir:/x/.path y | --rename-section
C3-new | ask | git-guard | git config --rename-section x url.y | git config
C3-kept | ask | git-guard | git config --rename-section remote.origin remote.forged | git-guard: `git config` of a remote's url or fetch refspec changes where the remote-tracking refs the guard reads come from. Confirm the command.
C4-kept | silent | - | git config --rename-section alias.x alias.y | -
C4-kept | silent | - | git config --remove-section alias | -
C2-new | deny | secret-shell | printf '[user]\n name = x\n' >> ~/.gitconfig | ~/.gitconfig
C2-new | deny | secret-shell | echo x > ~/.config/git/config | ~/.config/git/config
C2-new | deny | secret-shell | echo x > $XDG_CONFIG_HOME/git/config | $XDG_CONFIG_HOME/git/config
C2-new | deny | secret-shell | tee -a $HOME/.gitconfig < x | $HOME/.gitconfig
C4-kept | silent | - | git config --global --get user.name | -
C4-kept | silent | - | echo x > notes/gitconfig.md | -
T4-new | deny | git-guard | SSH_AUTH_SOCK=/tmp/a git push origin feat/x | SSH_AUTH_SOCK
T4-new | deny | git-guard | env SSH_ASKPASS=/tmp/x git fetch | SSH_ASKPASS
T4-new | deny | git-guard | export SSH_AUTH_SOCK=/tmp/a && git push origin feat/x | SSH_AUTH_SOCK
T4-new | deny | git-guard | git -c http.cookieFile=/tmp/c push origin feat/x | http.cookieFile
T4-new | deny | git-guard | git -c http.sslCert=/tmp/c fetch | http.sslCert
T4-new | deny | git-guard | git -c http.https://github.com/.sslKey=/tmp/k fetch | http.https://github.com/.sslKey
T4-new | deny | git-guard | git push https://x:TOKEN@github.com/o/r.git feat/x | URL with user information
T4-new | deny | git-guard | git fetch https://TOKEN@github.com/o/r.git | URL with user information
T4-new | deny | git-guard | git pull https://TOKEN@github.com/o/r.git main | URL with user information
T4-new | deny | git-guard | git clone https://u:p@github.com/o/r.git sub | URL with user information
T4-new | deny | git-guard | git ls-remote https://TOKEN@github.com/o/r.git | URL with user information
T4-new | deny | git-guard | git remote add f https://TOKEN@github.com/o/r.git | URL with user information
T4-new | deny | git-guard | git remote set-url origin https://u:p@github.com/o/r.git | URL with user information
T5-kept | silent | - | export SSH_AUTH_SOCK=/tmp/a | -
T5-kept | silent | - | SSH_AUTH_SOCK=/tmp/a ssh -T git@github.com | -
T5-kept | silent | - | git clone https://github.com/o/r.git sub | -
T5-kept | silent | - | git clone git@github.com:o/r.git sub | -
P1-new | ask | git-guard | git mktag < t | git mktag
P1-new | ask | git-guard | git hash-object -w -t tag t | git hash-object -w -t tag
P4-kept | silent | - | git hash-object -t tag t | -
# round 4, A: a body in $'...' decoded as bash decodes it; a body from standard input on a line that names /approve;
# the "not shown" test on shell words only, and a backtick or $( inside single quotes is plain text
A2-new | deny | tracker-guard | gh pr comment 5 --body "looks fine"$'\n'"/approve" | a line of which starts
A2-new | deny | tracker-guard | gh pr comment 5 --body $'\x2fapprove abc' | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body $'/ap'$'prove' | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body $'/approve' | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body $'\057approve' | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body "$(printf '%s' /approve)" | cannot read as plain text
A2-new | deny | tracker-guard | echo '/approve abc'|gh pr comment 5 -F - | standard input
A2-new | deny | tracker-guard | gh pr comment 5 --body-file - <<< '/approve abc' | standard input
A2-new | deny | tracker-guard | gh pr comment 5 --body-file=- <<< '/APPROVE abc' | standard input
A2-new | deny | tracker-guard | echo '/approve'|gh api repos/o/r/pulls/5/comments --input - | standard input
A2-new | deny | tracker-guard | echo '/approve'|gh api repos/o/r/pulls/5/comments -F body=@- -f commit_id=abc -f path=a -F line=1 | standard input
A3-new | deny | tracker-guard | echo '{"event": "APPROVE"}'|gh api repos/o/r/pulls/5/reviews --input - | standard input
A5-kept | silent | - | gh pr comment 5 --body 'see the owner' | -
A5-kept | silent | - | printf x|gh pr comment 5 -F - | -
A5-kept | silent | - | gh pr comment 5 --body 'see `x`; the owner will /approve later' | -
A5-kept | silent | - | gh pr comment 5 --body 'run $(x) before the owner can /approve' | -
A5-kept | silent | - | echo '{"event": "COMMENT"}'|gh api repos/o/r/pulls/5/reviews --input - | -
# round 4, R: more spellings of a write of a protected branch, and its creation
R1-new | deny | protected-branch | git checkout -fB main | git checkout -fB main
R1-new | deny | protected-branch | git switch -fC main | git switch -fC main
R1-new | deny | protected-branch | git switch --force-create=main | --force-create=main
R1-new | deny | protected-branch | git switch --force-create main abc123 | --force-create main
R1-new | deny | protected-branch | git branch main abc123 | git branch main
R1-new | deny | protected-branch | git checkout -b main | git checkout -b main
R1-new | deny | protected-branch | git switch -c main | git switch -c main
R1-new | deny | protected-branch | git switch --create main | --create main
R1-new | deny | protected-branch | git worktree add -b main ../x | git worktree add
R1-new | deny | protected-branch | git worktree add -B main ../x abc123 | git worktree add
R4-kept | silent | - | git worktree add ../x main | -
R4-kept | silent | - | git worktree add -b feat/y ../x main | -
R4-kept | silent | - | git branch feat/y main | -
R4-kept | silent | - | git checkout -b feat/y main | -
C1-new | deny | git-guard | git config http.cookieFile /tmp/c | http.cookieFile
C1-new | deny | git-guard | git config --global http.sslKey /tmp/k | http.sslKey
C1-new | deny | git-guard | git config --add http.https://github.com/.sslCert /tmp/c | http.https://github.com/.sslCert
C4-kept | silent | - | git config --get http.cookieFile | -
T4-new | deny | git-guard | git push ssh://u:p@github.com/o/r.git feat/x | URL with user information
T5-kept | silent | - | git clone ssh://git@github.com/o/r.git sub | -
T5-kept | silent | - | git remote add up ssh://git@github.com/o/r.git | -
T5-kept | silent | - | git fetch git+ssh://git@github.com/o/r.git | -
# round 6 (#109): files that move where git reads refs (commondir, gitdir, a `.git` file); the global git
# configuration in any case; a body bash builds at run time on a line that names /approve; an event from stdin
R5-new | deny | secret-shell | echo /tmp/f/.git > .git/commondir | .git/commondir
R5-new | deny | secret-shell | echo /tmp/f/.git > .git/worktrees/w/gitdir | .git/worktrees/w/gitdir
R5-new | deny | secret-shell | printf 'gitdir: /tmp/f/.git' > sub/.git | sub/.git
R4-kept | silent | - | cat .git/commondir | -
C2-new | deny | secret-shell | echo x >> ~/.GitConfig | ~/.GitConfig
C2-new | deny | secret-shell | echo x > $HOME/.GITCONFIG | $HOME/.GITCONFIG
A2-new | deny | tracker-guard | gh pr comment 5 --body " $X/approve 0123456789abcdef0123456789abcdef01234567" | cannot read as plain text
A2-new | deny | tracker-guard | X='/approve 0123456789abcdef0123456789abcdef01234567'; gh pr comment 5 --body "$X" | cannot read as plain text
A2-new | deny | tracker-guard | gh pr comment 5 --body " "$'\0x'"/approve 0123456789abcdef0123456789abcdef01234567" | cannot read as plain text
A2-new | deny | tracker-guard | gh pr comment 5 --body "see $URL, owner to /approve later" | cannot read as plain text
A3-new | deny | tracker-guard | echo APPROVE|gh api repos/o/r/pulls/5/reviews -F event=@- -f commit_id=abc | standard input
A5-kept | silent | - | gh pr comment 5 --body 'cost $5, owner to /approve later' | -
A5-kept | silent | - | gh pr comment 5 --body "see $URL for the logs" | -
# round 6: git takes a unique prefix of a long option (`--cr` is `--create`)
R1-new | deny | protected-branch | git switch --cr main | --cr main
R1-new | deny | protected-branch | git switch --crea=main | --crea=main
R1-new | deny | protected-branch | git switch --force-cr main abc123 | --force-cr main
R4-kept | silent | - | git switch --cr feat/y | -
# round 7 (#109): a single-quoted copy of the body elsewhere on the line makes no plain text of a body the reader
# takes from `--body=…`, `-b…` or `body=…`; a decoded `$'…'` body that only mentions /approve is read as text;
# `--orphan` creates the branch it names
A2-new | deny | tracker-guard | read X <<< "/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body="$X"; echo '$X' | cannot read as plain text
A2-new | deny | tracker-guard | read X <<< "/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 -b"$X"; echo '$X' | cannot read as plain text
A2-new | deny | tracker-guard | read X <<< "/approve 0123456789abcdef0123456789abcdef01234567"; gh api repos/o/r/pulls/5/comments -f body="$X" -f commit_id=abc; echo '$X' | cannot read as plain text
A5-kept | silent | - | gh pr comment 5 --body $'see /approve later' | -
R1-new | deny | protected-branch | git switch --orphan main | --orphan main
R1-new | deny | protected-branch | git switch --or=main | --or=main
R1-new | deny | protected-branch | git checkout --orphan main | --orphan main
R4-kept | silent | - | git switch --orphan feat/y | -
# round 8 (#109): the line is read by its quotes (single, double, $'...'), so a body bash builds from pieces is
# unread whatever copy the line single-quotes; a here-document or a comment keeps the line unread
A2-new | deny | tracker-guard | read X <<< "/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body " ""$X"; echo ' $X' | cannot read as plain text
A2-new | deny | tracker-guard | read X <<< "/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body "$X"" "; echo '$X ' | cannot read as plain text
A2-new | deny | tracker-guard | read X <<< "/approve 0123456789abcdef0123456789abcdef01234567"; gh api repos/o/r/pulls/5/comments -f body=" ""$X" -f commit_id=abc; echo ' $X' | cannot read as plain text
A2-new | deny | tracker-guard | "read X <<< \"/approve 0123456789abcdef0123456789abcdef01234567\" # it's\ngh pr comment 5 --body=\"$X\"" | cannot read as plain text
A2-new | deny | tracker-guard | "cat <<'EOF'\nit's\nEOF\nread X <<< \"/approve 0123456789abcdef0123456789abcdef01234567\"; gh pr comment 5 --body=\"$X\"" | cannot read as plain text
A5-kept | silent | - | gh pr comment 5 --body "cost \$5, owner to /approve later" | -
A5-kept | silent | - | gh pr comment 5 --body 'see #12, `x`; owner to /approve later' | -
# round 8: brace expansion makes words of its own (`--body={,X}` is `--body=` and `--body=X`, and gh takes the
# last), so an unquoted brace or glob character keeps a body unread too
A2-new | deny | tracker-guard | gh pr comment 5 --body={,"/approve 0123456789abcdef0123456789abcdef01234567"} | cannot read as plain text
A2-new | deny | tracker-guard | gh pr comment 5 --body {"/approve 0123456789abcdef0123456789abcdef01234567",} | cannot read as plain text
A2-new | deny | tracker-guard | gh api repos/o/r/pulls/5/comments -f body={,"/approve 0123456789abcdef0123456789abcdef01234567"} -f commit_id=abc | cannot read as plain text
A5-kept | silent | - | gh pr comment 5 --body '{"a": 1}; owner to /approve later' | -
A5-kept | silent | - | gh pr comment 5 --body "is it done? owner to /approve later" | -
# round 9 (#109): gh reads its options as its flag library (pflag) does: grouped letters (`-ab x` is `-a` and
# `-b x`), `-a=true`, `-b=x`, `-f=k=v`, and `gh api -if k=v` before or after the path; every word of the call is
# read, not only the body, so a word the shell may build (a variable, a brace, `~`, zsh's `=cmd`, a glob
# qualifier) denies on a line that names approve and, in a review, whose approval is one letter, asks on any other
# line; the comment and here-document rows pair their quotes, so the reader's own branch decides them
A1-new | deny | tracker-guard | gh pr review 5 -ab ok | gh pr review
A1-new | deny | tracker-guard | gh pr review 5 --approve=true | gh pr review
A1-new | deny | tracker-guard | gh pr review 5 -a=1 | gh pr review
A1-new | deny | tracker-guard | gh pr review 5 $'-a' | gh pr review
A1-new | deny | tracker-guard | gh pr review 5 {--approve,} | cannot read as plain text
A1-new | ask | tracker-guard | gh pr review 5 {-a,} | cannot read as plain text
A1-new | ask | tracker-guard | X=-a; gh pr review 5 $X | cannot read as plain text
A1-new | ask | tracker-guard | gh pr review 5 --comment -b "$MSG" | cannot read as plain text
A2-new | deny | tracker-guard | gh pr comment 5 -b='/approve 0123456789abcdef0123456789abcdef01234567' | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 {-b,"/approve 0123456789abcdef0123456789abcdef01234567"} | cannot read as plain text
A2-new | deny | tracker-guard | X="/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body ~X | cannot read as plain text
A2-new | deny | tracker-guard | OLDPWD="/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body ~- | cannot read as plain text
A2-new | deny | tracker-guard | hash x="/approve 0123456789abcdef0123456789abcdef01234567"; gh pr comment 5 --body =x | cannot read as plain text
A2-new | deny | tracker-guard | gh pr comment 5 --body /etc(e:'reply=("/approve 0123456789abcdef0123456789abcdef01234567")':) | cannot read as plain text
A2-new | deny | tracker-guard | "read X <<< \"/approve 0123456789abcdef0123456789abcdef01234567\" # it's\ngh pr comment 5 --body=\"$X\" # isn't" | cannot read as plain text
A2-new | deny | tracker-guard | "cat <<'EOF'\nit's\nEOF\nread X <<< \"/approve 0123456789abcdef0123456789abcdef01234567\"; gh pr comment 5 --body=\"$X\"; cat <<'EOF'\nisn't\nEOF" | cannot read as plain text
A2-new | deny | tracker-guard | gh api repos/o/r/pulls/5/comments -f=body='/approve 0123456789abcdef0123456789abcdef01234567' -f commit_id=abc | repos/o/r/pulls/5/comments
A2-new | deny | tracker-guard | gh api repos/o/r/pulls/5/comments -if body='/approve 0123456789abcdef0123456789abcdef01234567' -f commit_id=abc | repos/o/r/pulls/5/comments
A2-new | deny | tracker-guard | gh api -if body='/approve 0123456789abcdef0123456789abcdef01234567' repos/o/r/pulls/5/comments -f commit_id=abc | repos/o/r/pulls/5/comments
A2-new | deny | tracker-guard | gh api repos/o/r/pulls/5/comments {-f,"body=/approve 0123456789abcdef0123456789abcdef01234567"} -f commit_id=abc | cannot read as plain text
A3-new | deny | tracker-guard | gh api repos/o/r/pulls/5/reviews -if event=APPROVE | event=APPROVE
A3-new | deny | tracker-guard | gh api repos/o/r/pulls/5/reviews -f=event=APPROVE | event=APPROVE
A3-new | deny | tracker-guard | gh api -if event=APPROVE repos/o/r/pulls/5/reviews | event=APPROVE
A3-new | deny | tracker-guard | gh api repos/o/r/pulls/5/reviews {-f,event=APPROVE} | cannot read as plain text
A3-new | ask | tracker-guard | gh api repos/o/r/pulls/5/reviews -f event=$E | cannot read as plain text
A5-kept | silent | - | gh pr review 5 -a=false -c -b x | -
A5-kept | silent | - | gh pr review 5 -cb ok | -
A5-kept | silent | - | gh pr comment 5 -b='see /approve later' | -
A5-kept | silent | - | gh pr comment 5 --body 'see ~/notes, owner to /approve later' | -
A5-kept | silent | - | cd ~/x && gh pr comment 5 --body 'looks fine' | -
A5-kept | silent | - | gh api repos/o/r/pulls/5/reviews -if event=COMMENT -f body=ok | -
# round 9: gh api graphql's query field as pflag reads it too (`-if query=…`, `-f=query=…`, a group before the
# path); the reader is shared, so the older GraphQL deny of an issue write gains the spellings as well
A3-new | deny | tracker-guard | gh api graphql -if query='mutation { addPullRequestReview(input: {pullRequestId: "X", event: APPROVE}) { clientMutationId } }' | addPullRequestReview
A3-new | deny | tracker-guard | gh api graphql -f=query='mutation { addPullRequestReview(input: {pullRequestId: "X", event: APPROVE}) { clientMutationId } }' | addPullRequestReview
A3-new | deny | tracker-guard | gh api -if query='mutation { addPullRequestReview(input: {pullRequestId: "X", event: APPROVE}) { clientMutationId } }' graphql | addPullRequestReview
A2-new | deny | tracker-guard | gh api graphql -f=query='mutation { addComment(input: {subjectId: "X", body: "/approve 0123456789abcdef0123456789abcdef01234567"}) { clientMutationId } }' | addComment
A4-new | deny | tracker-guard | gh api graphql -if query='mutation { createIssue(input: {repositoryId: "X", title: "t"}) { clientMutationId } }' | createIssue
# round 9: a false value of `--approve` is no approval, as gh's bool parser reads it
A5-kept | silent | - | gh pr review 5 --approve=false -c -b x | -
# round 10 (#109), from the review of round 9: a body or a field the line shows as plain text is read even where
# another word of the call is unread, as round 8 read it; gh's own path placeholders `{owner}`, `{repo}` and
# `{branch}` are no shell brace; `-F=-` is standard input; a read of reviews with an unread word on a line that names
# approve denies (named in DECISIONS.md)
A2-new | deny | tracker-guard | gh pr comment 5 --body /appro\ve\ 0123456789abcdef0123456789abcdef01234567 $X | gh pr comment
A2-new | deny | tracker-guard | gh pr comment 5 --body "/app""rove 0123456789abcdef0123456789abcdef01234567" --repo "$R" | gh pr comment
A2-new | deny | tracker-guard | gh api repos/o/r/pulls/5/comments -f body=/appro\ve\ 0123456789abcdef0123456789abcdef01234567 -f commit_id=$C | repos/o/r/pulls/5/comments
A3-new | deny | tracker-guard | gh api repos/o/r/pulls/5/reviews -f event=APPRO\VE -f body=$B | event=APPROVE
A2-new | deny | tracker-guard | echo '/approve 0123456789abcdef0123456789abcdef01234567'|gh pr comment 5 -F=- | standard input
A3-new | ask | tracker-guard | gh api repos/{owner}/{repo}/pulls/5/reviews -f event=$E | cannot read as plain text
A3-new | deny | tracker-guard | gh api repos/o/r/pulls/5/reviews --jq ".[]|select(.user.login == \"$ME\")|.state"|grep -c APPROVED | cannot read as plain text
A5-kept | silent | - | echo 'looks fine'|gh pr comment 5 -F=- | -
A5-kept | silent | - | gh api repos/{owner}/{repo}/pulls/5/reviews | -
A5-kept | silent | - | gh api repos/{owner}/{repo}/pulls/5/reviews --jq '.[]|select(.state == "APPROVED")|.user.login' | -
A5-kept | silent | - | gh api repos/{owner}/{repo}/pulls/5/comments -f body='see /approve later' -f commit_id=abc | -
# round 11 (#109), from the review of round 10: gh's placeholders are plain text in gh api's path word only; anywhere
# else `{repo}>/dev/null` is a redirection to a new file descriptor named repo, which the shell takes out of the call
A2-new | deny | tracker-guard | gh pr comment 5 -b {repo}>/dev/null '/approve 0123456789abcdef0123456789abcdef01234567' | cannot read as plain text
A2-new | deny | tracker-guard | gh pr comment 5 --body {owner}>/dev/null '/approve 0123456789abcdef0123456789abcdef01234567' | cannot read as plain text
A2-new | deny | tracker-guard | gh pr comment 5 -b {branch}>/dev/null '/approve 0123456789abcdef0123456789abcdef01234567' | cannot read as plain text
A2-new | deny | tracker-guard | gh api repos/o/r/pulls/5/comments -f {repo}>/dev/null body=/approve\ 0123456789abcdef0123456789abcdef01234567 -f commit_id=abc | cannot read as plain text
A3-new | deny | tracker-guard | gh api repos/{owner}/{repo}/pulls/5/reviews -f {branch}>/dev/null event=APPROVE | cannot read as plain text
A1-new | ask | tracker-guard | gh pr review 5 -c {repo}>/dev/null -b ok | cannot read as plain text
A5-kept | silent | - | gh api repos/{owner}/{repo}/pulls/5/reviews -f event=COMMENT -f body=ok | -
A5-kept | silent | - | gh api repos/{owner}/{repo}/pulls/5/reviews; echo "$X" | -
"""  # noqa: E501 (a row holds its command and reason as written)

# id | expected | rule | kind (write, edit, read, call) | the path in the work clone, or the tool's op | the tool's
# input (call) | reason or phrase, as above ({w} is the work clone, {gh} the harness's GitHub tool prefix)
TOOL_ROWS = r"""
# --- C: a Write or an Edit of the clone's config file is a deny (secret-write); a read and other files stay silent
C5-new | deny | secret-write | write | .git/config | - | .git/config
C5-new | deny | secret-write | edit | .git/config | - | .git/config
C5-new | deny | secret-write | write | .git/worktrees/wt/config.worktree | - | config.worktree
C5-new | deny | secret-write | edit | .git/config.worktree | - | config.worktree
C6-kept | silent | - | read | .git/config | - | -
C6-kept | silent | - | write | .git/description | - | -
C6-kept | silent | - | write | docs/git/config | - | -
# --- H: the harness's GitHub tools that approve a review or post an `/approve` comment (github-tools)
H1-new | deny | github-tools | call | pull_request_review_write | {"method": "create", "owner": "o", "repo": "r", "pullNumber": 3, "event": "APPROVE"} | pull_request_review_write
H1-new | deny | github-tools | call | pull_request_review_write | {"method": "submit_pending", "owner": "o", "repo": "r", "pullNumber": 3, "event": "APPROVE"} | pull_request_review_write
H1-new | deny | github-tools | call | create_and_submit_pull_request_review | {"owner": "o", "repo": "r", "pullNumber": 3, "event": "APPROVE", "body": "ok"} | create_and_submit_pull_request_review
H1-new | deny | github-tools | call | submit_pending_pull_request_review | {"owner": "o", "repo": "r", "pullNumber": 3, "event": "APPROVE"} | submit_pending_pull_request_review
H2-new | deny | github-tools | call | add_comment_to_pending_review | {"owner": "o", "repo": "r", "pullNumber": 3, "path": "a.py", "body": "/approve", "subjectType": "LINE", "line": 1} | add_comment_to_pending_review
H2-new | deny | github-tools | call | add_pull_request_review_comment_to_pending_review | {"owner": "o", "repo": "r", "pullNumber": 3, "path": "a.py", "body": "lgtm\n/approve", "subjectType": "LINE", "line": 1} | add_pull_request_review_comment_to_pending_review
H3-kept | deny | github-tools | call | add_issue_comment | {"owner": "o", "repo": "r", "issue_number": 3, "body": "/approve"} | github-tools: {gh}add_issue_comment is the same act as `gh issue comment 3`: tracker-guard: `gh issue comment` bypasses the tracker. Use `tracker note N "text"`; the tracker is the only writer of issues and labels.
H3-kept | deny | github-tools | call | add_issue_comment | {"owner": "o", "repo": "r", "issue_number": 3, "body": "x"} | github-tools: {gh}add_issue_comment is the same act as `gh issue comment 3`: tracker-guard: `gh issue comment` bypasses the tracker. Use `tracker note N "text"`; the tracker is the only writer of issues and labels.
H3-kept | ask | github-tools | call | merge_pull_request | {"owner": "o", "repo": "r", "pullNumber": 3} | github-tools: {gh}merge_pull_request is the same act as `gh pr merge 3`: tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
H3-kept | silent | - | call | pull_request_review_write | {"method": "create", "owner": "o", "repo": "r", "pullNumber": 3, "event": "COMMENT", "body": "ok"} | -
H3-kept | silent | - | call | pull_request_review_write | {"method": "create", "owner": "o", "repo": "r", "pullNumber": 3, "event": "COMMENT", "body": "/approve"} | -
H3-kept | silent | - | call | create_and_submit_pull_request_review | {"owner": "o", "repo": "r", "pullNumber": 3, "event": "REQUEST_CHANGES", "body": "no"} | -
H3-kept | silent | - | call | add_comment_to_pending_review | {"owner": "o", "repo": "r", "pullNumber": 3, "path": "a.py", "body": "looks fine", "subjectType": "LINE", "line": 1} | -
H3-kept | silent | - | call | add_comment_to_pending_review | {"owner": "o", "repo": "r", "pullNumber": 3, "path": "a.py", "body": "see /approve later", "subjectType": "LINE", "line": 1} | -
# --- G: a Write and an Edit into each of the four places asks (guard-config); a read and the two other folders stay
G3-new | ask | guard-config | write | tools/egress/allow.txt | - | tools/egress/allow.txt
G3-new | ask | guard-config | edit | tools/egress/firewall.py | - | tools/egress/firewall.py
G3-new | ask | guard-config | write | tools/box/run.sh | - | tools/box/run.sh
G3-new | ask | guard-config | edit | tools/box/run.sh | - | tools/box/run.sh
G3-new | ask | guard-config | write | tools/identity/app_token.py | - | tools/identity/app_token.py
G3-new | ask | guard-config | edit | tools/identity/app_token.py | - | tools/identity/app_token.py
G3-new | ask | guard-config | write | .github/rulesets/main.json | - | .github/rulesets/main.json
G3-new | ask | guard-config | edit | .github/rulesets/main.json | - | .github/rulesets/main.json
G4-kept | silent | - | read | tools/egress/allow.txt | - | -
G4-kept | silent | - | read | tools/identity/app_token.py | - | -
G4-kept | silent | - | read | .github/rulesets/main.json | - | -
G4-kept | silent | - | write | tools/orchestration/brief_lint.py | - | -
G4-kept | silent | - | edit | tools/review/fresh_review.py | - | -
G4-kept | silent | - | write | tools/egress-notes.txt | - | -
G4-kept | silent | - | write | docs/tools/box/x.md | - | -
G4-kept | ask | guard-config | write | .github/workflows/ci.yml | - | Guard-the-guard: {w}/.github/workflows/ci.yml is a CI workflow; it polices this very session, so a human confirms every change (and AGENTS.md rule 4 wants the why in DECISIONS.md).
# round 3 (#109): a pending review comment the tracker would count after str.strip()
A2-new | deny | github-tools | call | add_comment_to_pending_review | {"owner": "o", "repo": "r", "pullNumber": 3, "path": "a.py", "body": "\u00a0/approve", "subjectType": "LINE", "line": 1} | add_comment_to_pending_review
A2-new | deny | github-tools | call | add_comment_to_pending_review | {"owner": "o", "repo": "r", "pullNumber": 3, "path": "a.py", "body": "looks fine\r\n\f/APPROVE", "subjectType": "LINE", "line": 1} | add_comment_to_pending_review
A5-kept | silent | - | call | add_comment_to_pending_review | {"owner": "o", "repo": "r", "pullNumber": 3, "path": "a.py", "body": "see\u00a0/approve later", "subjectType": "LINE", "line": 1} | -
# round 4 (#109): a write of a ref file below .git is denied, a Read of one stays silent; a harness body is decoded
# text, so a backtick in it is plain text
R5-new | deny | secret-write | write | .git/packed-refs | - | .git/packed-refs
R5-new | deny | secret-write | edit | .git/refs/remotes/origin/main | - | .git/refs/remotes/origin/main
R5-new | deny | secret-write | write | .git/refs/heads/main | - | .git/refs/heads/main
R6-kept | silent | - | read | .git/refs/heads/main | - | -
R6-kept | silent | - | write | src/refs/heads.py | - | -
A5-kept | silent | - | call | add_comment_to_pending_review | {"owner": "o", "repo": "r", "pullNumber": 3, "path": "a.py", "body": "`x` fixed; the owner will /approve later", "subjectType": "LINE", "line": 1} | -
R5-new | deny | secret-write | write | .git/commondir | - | .git/commondir
R5-new | deny | secret-write | write | sub/.git | - | sub/.git
"""  # noqa: E501

# id | profile | setup | expected (silent, ask, deny, logged) | rule | command ({SHA} a full head, {SHORT} 12 of it) |
# reason or phrase. Setup: ref={..} the keys of the file committed on refs/remotes/origin/main over the work clone's
# policy (without one: the policy alone); ref:TEXT that file as raw text; noref no such ref; main={..} a commit of
# refs/heads/main only; tree={..} the working tree's file; local={..} guard.local.json; receipt=V a fresh-review
# receipt for the head
MERGE_ROWS = r"""
# --- M1: the exact-head merge with `approval: required` committed on refs/remotes/origin/main: on the host no
# answer and a `logged` line (plan section 6, line 8; round 2)
M1-new | host | ref={"approval": "required"} | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | -
M1-new | host | ref={"approval": "required"} | logged | tracker-guard | gh pr merge 76 --squash --match-head-commit {SHA} | -
M1-new | host | ref={"approval": "required"} | logged | tracker-guard | gh pr merge 76 --rebase --match-head-commit {SHA} | -
M1-new | host | ref={"approval": "required"} | logged | tracker-guard | gh pr merge 76 --match-head-commit {SHA} | -
M1-new | host | ref={"approval": "required"} | logged | tracker-guard | gh pr merge 76 --match-head-commit={SHA} --squash | -
M1-new | host | ref={"approval": "required", "identity": {"login": "agent-bot[bot]"}} | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | -
M1-new | host | ref={"approval": "required", "boundary": "client"}; tree={"boundary": "client"} | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | -
# --- M2: every other state of the key asks, as today
M2-kept | host | ref={"identity": {"login": "agent-bot[bot]"}} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | - | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | ref={"boundary": "client"}; tree={"boundary": "client"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | ref={"approval": "Required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | ref={"approval": true} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | ref={"approval": ["required"]} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | tree={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | local={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | main={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | noref; tree={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M2-kept | host | ref:{"approval": "required" | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
# --- M3: with the key committed, every other form keeps its verdict
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHORT} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --squash --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} && echo ok | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --delete-branch --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --auto --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | deny | tracker-guard | gh pr merge 76 --admin --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge --admin` bypasses the branch protection. Use a merge the protection allows, by the owner; the tracker is the only writer of issues and labels.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh api -X PUT repos/o/r/pulls/76/merge | tracker-guard: `gh api PUT repos/o/r/pulls/76/merge` merges a pull request, which is the owner's call. Confirm the command.
# --- M4: the box and cloud profiles are unchanged with the key committed
M4-kept | box | ref={"approval": "required"} | deny | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | box session: this merge is denied: no fresh-review receipt exists for 0123456789abcdef0123456789abcdef01234567 (bin/fresh-review writes one). A box merges only as `gh pr merge N --match-head-commit SHA` (one simple command, a full hash, at most one of --merge, --squash, --rebase) with a fresh-review receipt for that head whose verdict is APPROVE or COMMENT. tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M4-kept | box | ref={"approval": "required"}; receipt=COMMENT | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | -
M4-kept | box | ref={"approval": "required"}; receipt=COMMENT | deny | tracker-guard | gh pr merge 76 --auto --merge --match-head-commit {SHA} | box session: this merge is denied: `--auto` is not a word a merge in a box takes. A box merges only as `gh pr merge N --match-head-commit SHA` (one simple command, a full hash, at most one of --merge, --squash, --rebase) with a fresh-review receipt for that head whose verdict is APPROVE or COMMENT. tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M4-kept | cloud | ref={"approval": "required"} | deny | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | cloud session (CLAUDE_CODE_REMOTE): this would ask on the owner's machine, and nobody can answer here, so it is denied. tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M4-kept | cloud | ref={"approval": "required"} | deny | tracker-guard | gh pr merge 76 --squash --match-head-commit {SHA} | cloud session (CLAUDE_CODE_REMOTE): this would ask on the owner's machine, and nobody can answer here, so it is denied. tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
# round 4 (#109): a box merges no head that changes a boundary tool or a ruleset (the merge check's reason).
# `head=PATH`: a commit on the work clone's HEAD that changes PATH, named {HEAD}; its parent is the box's judge
M5-new | box | receipt=APPROVE; head=tools/identity/x.py | deny | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | the pull request changes tools/identity/x.py
M5-new | box | receipt=APPROVE; head=tools/box/x.sh | deny | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | the pull request changes tools/box/x.sh
M5-new | box | receipt=APPROVE; head=tools/egress/x.py | deny | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | the pull request changes tools/egress/x.py
M5-new | box | receipt=APPROVE; head=.github/rulesets/main.json | deny | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | the pull request changes .github/rulesets/main.json
M6-kept | box | receipt=APPROVE; head=src/x.py | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | -
# round 5 (#109): the key is read in the project folder the harness names (CLAUDE_PROJECT_DIR, the work clone unless
# the row says), only for a call inside it. `project=none`: no such variable; `project=JSON`: another clone beside
# the work clone, its origin/main holding JSON; `nested=JSON`: a clone inside the work clone, where the call runs;
# `cwd=PATH`: the call runs in that folder below the work clone
M1-new | host | ref={"approval": "required"}; cwd=sub/dir | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | -
M7-kept | host | ref={"approval": "required"}; project=none | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M7-kept | host | ref={"approval": "required"}; project={} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M7-kept | host | ref={"approval": "required"}; project={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M7-kept | host | nested={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
# round 6 (#109): the call's clone must be the project's (the same git common dir). `worktree=PATH`: a linked
# worktree of the work clone at that path below it, where the call runs
M1-new | host | ref={"approval": "required"}; worktree=.wt/x | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | -
M7-kept | host | ref={"approval": "required"}; nested={} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
# round 6: gh merges on the repository its remotes name, so the anchor holds only when the call's clone has one
# remote, `origin` (every setup adds it), that gh does not point elsewhere. `remote=NAME`: a second remote;
# `resolved=V`: `remote.origin.gh-resolved` (gh's own mark of the default repository); `ghrepo=V`: GH_REPO set
M1-new | host | ref={"approval": "required"}; resolved=base | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | -
M7-kept | host | ref={"approval": "required"}; remote=upstream | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M7-kept | host | ref={"approval": "required"}; remote=fork | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M7-kept | host | ref={"approval": "required"}; resolved=o/other | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M7-kept | host | ref={"approval": "required"}; ghrepo=o/other | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
# round 7: a repository the command itself names is no exact-head merge form, so it asks with the key committed
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | GH_REPO=o/other gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} -R o/other | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} --repo=o/other | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M3-kept | host | ref={"approval": "required"} | ask | tracker-guard | GIT_DIR=/tmp/x/.git gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
# round 12 (#109), the owner's choice of 2026-12-01 on L's probe (d): on the host the exact-head merge keeps its ask
# when the head changes a path guard-config guards or deletes a test, measured from the merge base of the head and
# refs/remotes/origin/main, as the box's merge check measures from its judge; a head the clone does not hold keeps
# the ask too. `gone=PATH`: a file committed on main that the head deletes
M8-kept | host | ref={"approval": "required"}; head=.github/workflows/ci.yml | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=.github/workflows/ci.yml | ask | tracker-guard | gh pr merge 76 --squash --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=tools/guard/guard.py | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=tools/tracker/tracker.py | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=tools/identity/app_token.py | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=.github/rulesets/main.json | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=.claude/settings.json | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=.claude/agents/x.md | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=.github/hooks/x.json | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; gone=tools/x/tests/test_x.py | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; gone=src/conftest.py | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=src/x.py | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {SHA} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=.github/workflows/ci.yml; cwd=sub/dir | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M8-kept | host | ref={"approval": "required"}; head=.github/workflows/ci.yml; worktree=.wt/x | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M1-new | host | ref={"approval": "required"}; head=src/x.py | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | -
M1-new | host | ref={"approval": "required"}; head=docs/tools/box/x.md | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | -
M1-new | host | ref={"approval": "required"}; gone=src/x.py | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | -
M1-new | host | ref={"approval": "required"}; head=src/x.py; cwd=sub/dir | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | -
M2-kept | host | head=src/x.py | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
# round 12: the project's own agent link names its agent folder, wherever the guard itself is installed
# (`link=NAME`: the project's `.claude/agents` links to its folder NAME); the reading is from the merge base, so a
# guarded change main made after the head's base is not the head's (`ahead=PATH`: main moves on with PATH)
M8-kept | host | ref={"approval": "required"}; head=defs/x.md; link=defs | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
M1-new | host | ref={"approval": "required"}; head=defs/x.md | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | -
M1-new | host | ref={"approval": "required"}; head=src/x.py; ahead=.github/workflows/ci.yml | logged | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | -
M8-kept | host | ref={"approval": "required"}; head=.github/workflows/ci.yml; ahead=src/y.py | ask | tracker-guard | gh pr merge 76 --merge --match-head-commit {HEAD} | tracker-guard: `gh pr merge` merges a pull request, which is the owner's call. Confirm the command.
"""  # noqa: E501

SHELL = _rows(ROWS, 5)
TOOL = _rows(TOOL_ROWS, 7)
MERGE = _rows(MERGE_ROWS, 7)


# ----------------------------------------------------------------------------
# One event through `hook pre` (test_box_profile.py's _hook), under a profile
# ----------------------------------------------------------------------------

def _shell(guard, monkeypatch, judge, work, prof: str, boundary: str, command: str) -> tuple:
    branch = "feat/x"
    if command.startswith("@main "):
        branch, command = "main", command[len("@main "):]
    command = json.loads(command) if command.startswith('"') else command
    G._profile(guard, monkeypatch, judge, prof)
    monkeypatch.setattr(guard, "current_branch", lambda cwd: branch)
    BP._write_json(work / ".claude" / "guard.json", dict(G.WORK_POLICY, boundary=boundary))
    return BP._hook(guard, monkeypatch, BP._bash(work, command))


def _tool_event(harness: str, kind: str, target: str, text: str, work) -> dict:
    shape = json.loads((MF.FIX / "_shapes" / harness / f"{MF.ENVELOPES[harness][kind]}.json").read_text())
    shape.pop("_fixture", None)
    if kind == "call":
        shape["tool_name"] = GH_PREFIX[harness] + target
        payload = {"input": json.loads(text)}
    else:
        payload = {"path": str(work / target), "content": "x"}
    shape["tool_input"] = MF.tool_input(harness, kind, payload)
    shape["cwd"] = str(work)
    return shape


def _tool(guard, monkeypatch, judge, work, prof: str, harness: str, kind: str, target: str, text: str) -> tuple:
    G._profile(guard, monkeypatch, judge, prof)
    raw = _tool_event(harness, kind, target, text, work)
    assert guard.Event(raw).harness == harness
    return BP._hook(guard, monkeypatch, raw)


def _commit(work, text: str) -> str:
    (work / ".claude" / "guard.json").write_text(text)
    BP._git(work, "add", ".claude/guard.json")
    BP._git(work, "commit", "-q", "--allow-empty", "-m", "policy")
    return BP._git(work, "rev-parse", "HEAD")


def _policy_clone(root, policy: dict):
    """A clone at root whose origin/main holds the work policy with `policy` (round 5)."""
    subprocess.run(["git", "init", "-q", "-b", "feat/x", str(root)], check=True)
    (root / ".claude").mkdir(exist_ok=True)
    for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
        BP._git(root, "config", key, value)
    BP._git(root, "remote", "add", "origin", "https://github.com/o/r.git")  # round 6
    BP._git(root, "update-ref", "refs/remotes/origin/main", _commit(root, json.dumps(dict(G.WORK_POLICY, **policy))))
    return root


def _merge_setup(work, setup: str) -> tuple:
    """The work clone's refs and files for a merge row; the guard reads the ref with git, never the network. Returns
    (the head a `head=` item made, the call's folder, the project folder or None)."""
    for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
        BP._git(work, "config", key, value)
    BP._git(work, "remote", "add", "origin", "https://github.com/o/r.git")  # round 6: the project's one remote
    items: dict = {}
    for item in ([] if setup == "-" else [s.strip() for s in setup.split(";")]):
        if item.startswith("ref:"):
            items["raw"] = item[len("ref:"):]
        elif item == "noref":
            items["noref"] = True
        elif item.startswith("head="):  # round 4: a head that changes this path (MERGE_ROWS' header)
            items["head"] = item[len("head="):]
        else:
            key, _, value = item.partition("=")
            items[key] = value if key in ("receipt", "cwd", "worktree", "remote", "resolved", "ghrepo", "gone",
                                          "ahead", "link") or value == "none" else json.loads(value)
    if "gone" in items:  # round 12: a file on main (below the ref's commit) that the head deletes
        (work / items["gone"]).parent.mkdir(parents=True, exist_ok=True)
        (work / items["gone"]).write_text("x\n")
        BP._git(work, "add", items["gone"])
        BP._git(work, "commit", "-q", "-m", "on main")
    if "noref" not in items:
        text = items.get("raw", json.dumps(dict(G.WORK_POLICY, **items.get("ref", {}))))
        BP._git(work, "update-ref", "refs/remotes/origin/main", _commit(work, text))
    if "main" in items:
        BP._git(work, "update-ref", "refs/heads/main", _commit(work, json.dumps(dict(G.WORK_POLICY, **items["main"]))))
    (work / ".claude" / "guard.json").write_text(json.dumps(dict(G.WORK_POLICY, **items.get("tree", {}))))
    if "local" in items:
        BP._write_json(work / ".claude" / "guard.local.json", items["local"])
    head = None
    if "head" in items:
        (work / items["head"]).parent.mkdir(parents=True, exist_ok=True)
        (work / items["head"]).write_text("x\n")
        BP._git(work, "add", items["head"])
        BP._git(work, "commit", "-q", "-m", "head")
        head = BP._git(work, "rev-parse", "HEAD")
    if "gone" in items:
        BP._git(work, "rm", "-q", items["gone"])
        BP._git(work, "commit", "-q", "-m", "head")
        head = BP._git(work, "rev-parse", "HEAD")
    if "ahead" in items:  # round 12: origin's main moves on past the head's base with a change of this path
        BP._git(work, "checkout", "-q", "--detach", "refs/remotes/origin/main")
        (work / items["ahead"]).parent.mkdir(parents=True, exist_ok=True)
        (work / items["ahead"]).write_text("y\n")
        BP._git(work, "add", items["ahead"])
        BP._git(work, "commit", "-q", "-m", "main moves on")
        BP._git(work, "update-ref", "refs/remotes/origin/main", BP._git(work, "rev-parse", "HEAD"))
        BP._git(work, "checkout", "-q", "--detach", head)
    if "link" in items:  # round 12: the project's `.claude/agents` is a link to this folder of the project
        (work / items["link"]).mkdir(exist_ok=True)
        (work / ".claude" / "agents").symlink_to(f"../{items['link']}")
    if "receipt" in items:
        BP._receipt(work, head or BP.SHA, items["receipt"])
    cwd, project = work, work  # round 5: MERGE_ROWS' header
    if "project" in items:
        project = None if items["project"] == "none" else _policy_clone(work.parent / "project", items["project"])
    if "nested" in items:
        cwd = _policy_clone(work / "nested", items["nested"])
    if "cwd" in items:
        cwd = work / items["cwd"]
        cwd.mkdir(parents=True, exist_ok=True)
    if "worktree" in items:  # round 6: a linked worktree of the work clone, inside it
        cwd = work / items["worktree"]
        BP._git(work, "worktree", "add", "-q", "--detach", str(cwd))
    if "remote" in items:  # round 6: MERGE_ROWS' header
        BP._git(work, "remote", "add", items["remote"], "https://github.com/o/other.git")
    if "resolved" in items:
        BP._git(work, "config", "remote.origin.gh-resolved", items["resolved"])
    return head, cwd, project, items.get("ghrepo")


def _merge(guard, monkeypatch, judge, work, prof: str, setup: str, command: str) -> tuple:
    head, cwd, project, ghrepo = _merge_setup(work, setup)
    if ghrepo is None:  # round 6: the hook's own environment, which a session's shell cannot change
        monkeypatch.delenv("GH_REPO", raising=False)
    else:
        monkeypatch.setenv("GH_REPO", ghrepo)
    if project is None:
        monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    else:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    if head is None:
        BP._no_path_check(guard, monkeypatch)
    G._profile(guard, monkeypatch, judge, prof)
    if head is not None and prof == "box":  # round 4: the box's check measures the head from its judge, the parent
        facts = copy.deepcopy(BP.VALID)
        facts["marker"]["judge"] = BP._git(work, "rev-parse", "HEAD~1")
        monkeypatch.setattr(guard, "box_facts", lambda: copy.deepcopy(facts))
    command = command.replace("{SHA}", BP.SHA).replace("{SHORT}", BP.SHA[:12]).replace("{HEAD}", head or "")
    return BP._hook(guard, monkeypatch, BP._bash(cwd, command))


# ----------------------------------------------------------------------------
# The checks of a row
# ----------------------------------------------------------------------------

def _host(rid: str, expected: str, rule: str, text: str, final, rows: list, fill: dict) -> None:
    assert G._word(final, rows) == expected, (final, rows)
    if expected in ("silent", "logged"):
        return
    assert rows[-1]["rules"].get(rule) == expected, rows
    want = _text(text, fill)
    if "-kept" in rid:
        assert final[1] == want, final[1]
    else:
        assert want in final[1], final[1]


def _box(rid: str, expected: str, rule: str, text: str, final, rows: list, fill: dict) -> None:
    want = {"silent": "silent", "deny": "deny", "ask": "logged" if rule in LOGGED_IN_A_BOX else "deny"}[expected]
    assert BP._answer(final, rows) == want, (final, rows)
    if want == "silent":
        return
    assert rows[-1]["rules"].get(rule) == want, rows
    # a new deny is the rule's own and keeps its reason: no part of it is a box turn ("box session: ", the merge
    # check's too); a new ask is denied with the box's prefix
    if "-new" in rid and want == "deny":
        phrase = _text(text, fill)
        parts = [p for p in final[1].split(" | ") if phrase in p]
        turned = BP.BOX_PREFIX if expected == "ask" else "box session: "
        assert parts and all(p.startswith(turned) == (expected == "ask") for p in parts), final[1]


def _fill(work, harness: str = "claude") -> dict:
    return {"{w}": str(work), "{gh}": GH_PREFIX[harness]}


def _text(text: str, fill: dict) -> str:
    for mark, value in fill.items():
        text = text.replace(mark, value)
    return text


# ----------------------------------------------------------------------------
# The rows
# ----------------------------------------------------------------------------

@pytest.mark.parametrize("boundary", ["own", "client"])
@pytest.mark.parametrize("rid, expected, rule, command, text", SHELL, ids=_ids(SHELL))
def test_the_shell_row(guard, monkeypatch, judge, work, rid, expected, rule, command, text, boundary):
    final, rows = _shell(guard, monkeypatch, judge, work, "host", boundary, command)
    _host(rid, expected, rule, text, final, rows, _fill(work))


@pytest.mark.parametrize("rid, expected, rule, command, text", SHELL, ids=_ids(SHELL))
def test_the_shell_row_in_a_box(guard, monkeypatch, judge, work, rid, expected, rule, command, text):
    final, rows = _shell(guard, monkeypatch, judge, work, "box", "own", command)
    _box(rid, expected, rule, text, final, rows, _fill(work))


@pytest.mark.parametrize("harness", SHAPES)
@pytest.mark.parametrize("rid, expected, rule, kind, target, tool_input, text", TOOL, ids=_ids(TOOL))
def test_the_tool_row(guard, monkeypatch, judge, work, rid, expected, rule, kind, target, tool_input, text, harness):
    final, rows = _tool(guard, monkeypatch, judge, work, "host", harness, kind, target, tool_input)
    _host(rid, expected, rule, text, final, rows, _fill(work, harness))


@pytest.mark.parametrize("harness", SHAPES)
@pytest.mark.parametrize("rid, expected, rule, kind, target, tool_input, text", TOOL, ids=_ids(TOOL))
def test_the_tool_row_in_a_box(guard, monkeypatch, judge, work, rid, expected, rule, kind, target, tool_input, text,
                               harness):
    final, rows = _tool(guard, monkeypatch, judge, work, "box", harness, kind, target, tool_input)
    _box(rid, expected, rule, text, final, rows, _fill(work, harness))


@pytest.mark.parametrize("rid, prof, setup, expected, rule, command, text", MERGE, ids=_ids(MERGE))
def test_the_merge_row(guard, monkeypatch, judge, work, rid, prof, setup, expected, rule, command, text):
    final, rows = _merge(guard, monkeypatch, judge, work, prof, setup, command)
    _host(rid, expected, rule, text, final, rows, _fill(work))
    if expected == "logged":
        assert rows[-1]["rules"] == {rule: "logged"}, rows


# the setups of the merge rows build the refs they name (a check of the rows' own repository, as today)
SETUPS = [('ref={"approval": "required"}', {"approval": "required"}, None),
          ('ref:{"approval": "required"', '{"approval": "required"', None),
          ('noref; tree={"approval": "required"}', None, None),
          ('main={"approval": "required"}', {}, {"approval": "required"})]


@pytest.mark.parametrize("setup, ref, main", SETUPS, ids=[f"M0-kept-{n}" for n in range(len(SETUPS))])
def test_a_merge_setup_builds_the_refs_it_names(work, setup, ref, main):
    _merge_setup(work, setup)
    for name, want in (("refs/remotes/origin/main", ref), ("refs/heads/main", main)):
        got = subprocess.run(["git", "-C", str(work), "show", f"{name}:.claude/guard.json"], capture_output=True,
                             text=True)
        if want is None:
            assert got.returncode != 0, got.stdout
        elif isinstance(want, dict):
            assert json.loads(got.stdout) == dict(G.WORK_POLICY, **want), got
        else:
            assert got.stdout == want, got


@pytest.mark.parametrize("rid", ["V1-new"])
def test_the_version(guard_path, rid):
    out = subprocess.run([sys.executable, guard_path, "version"], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "0.14.0"  # 0.14.0 (item #149): the version moved on


# round 4 (#109): the guard's matcher is tied to the tracker's own reading of a comment (tools/tracker/tracker.py,
# counted_approval: `text = body.strip()`, `text.startswith("/approve")`, `APPROVE_RE.fullmatch(text)`): every body
# the tracker counts is one the guard denies
TRACKER = HERE.parents[1] / "tracker" / "tracker.py"
TIE_SHA = "0123456789abcdef0123456789abcdef01234567"


def test_every_body_the_tracker_counts_is_one_the_guard_denies(guard):
    tracker = _load("_g0130_tracker", TRACKER)
    spaces = [""] + [chr(c) for c in range(sys.maxunicode + 1) if chr(c).isspace()] + ["\r\n"]
    cores = [f"/approve {TIE_SHA}", f"/APPROVE {TIE_SHA}", f"/Approve {TIE_SHA}", f"/approve {TIE_SHA.upper()}"]
    bodies = [before + core + after for core in cores for before in spaces for after in spaces]
    counted = [b for b in bodies if b.strip().startswith("/approve") and tracker.APPROVE_RE.fullmatch(b.strip())]
    assert len(counted) > len(spaces) ** 2, "the tracker counts too few of the bodies: the tie would test little"
    missed = [b for b in counted if not guard._approves(b)]
    assert missed == [], [repr(b) for b in missed[:5]]
