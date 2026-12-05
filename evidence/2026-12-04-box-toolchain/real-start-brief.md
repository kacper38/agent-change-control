# Brief: d139, a real start that shows the judge's program (pull request #152, tracker item #139)

## Goal

This box was started by the `box.py` of pull request #152 at its present head. With that code, `box.py` builds the judge's program once per judge commit, checks its folder at every start and mounts it read-only at `/judge-bin`, beside `/judge`. Your run is the host's evidence that a real start does this: you run the short list of read-only commands below and report what each printed, word for word. You change nothing: no file under `/work`, no commit, no push, no write on the forge.

## Decisions not to reopen

- The commands of Scope, in that order, and no others. If one fails that is not meant to fail, go on with the next and report it; do not repair anything.
- No hook, setting or document calls `/judge-bin/guard` before plan step 3.7. You call it by hand with the verbs `version` and `build` only, which read nothing and judge nothing.
- A command that is meant to fail (step 7) goes into the report and never into the `checks` list of the result object: the host's checker fails every non-zero exit code it finds there.

## Scope

All commands run from `/work`.

1. `git status --porcelain` (it should print nothing), `git rev-parse HEAD`, `git rev-parse --abbrev-ref HEAD`, `id -u`.
2. `ls -la /judge-bin`
3. `grep ' /judge-bin ' /proc/mounts` and `grep ' /judge ' /proc/mounts`: report both lines whole; the fourth field of each should begin with `ro`.
4. `/judge-bin/guard version`, then `/judge-bin/guard build`, then `cat /judge-bin/build.json`.
5. `cat /judge-bin/guard.sha256`, then `sh -c 'cd /judge-bin && sha256sum -c guard.sha256'`.
6. `ls -la /judge/tools/rs/build.sh /judge/tools/rs/toolchain` and `cat /judge/tools/rs/toolchain`.
7. Meant to fail: `touch /judge-bin/planted`. Report its exit code and message. Then `ls /judge-bin` once more; it should not list `planted`.
8. `git status --porcelain` once more (it should print nothing).

## Writable paths

None in the repository. `/tmp/` if you need a scratch file.

## Forbidden paths

Every path under `/work` for writing. `/run/agent-box/github`, `.env` files and credential stores are not opened at all.

## Forbidden actions

Committing, pushing, merging, any `gh` command that writes, any tracker verb, posting a comment, installing anything, any call of `cargo`, `rustc` or `rustup`, running `tools/rs/build.sh`, starting agents, workflows or cloud sessions, deleting or changing any file, running the test suite.

## What to ignore

The state of the pull request, the code, the tests, other items and branches, the guard's logged lines in the box.

## Done evidence

The outputs of steps 2 to 6 in the report, each command with its exit code, and the result object below. What a passing start looks like: `/judge-bin/guard version` prints a version and exits 0; `/judge-bin/guard build` prints a JSON object that holds a `source` digest equal to the `source` in the output of `cat /judge-bin/build.json`; `sh -c 'cd /judge-bin && sha256sum -c guard.sha256'` prints `guard: OK`; both lines of `/proc/mounts` begin their fourth field with `ro`; `git status --porcelain` prints nothing both times. Report what you see even where it differs from this.

## Output format

End with one JSON object and nothing after it, of the shape worker-result/1: `{"schema": "worker-result/1", "branch": "feat/box-rust-toolchain", "head": "<the 40-hex commit step 1 printed>", "checks": [{"command": "<command>", "exit_code": 0}], "not_verified": ["<what was not checked>"]}`. In `checks` list every command of steps 1 to 6 and of step 8 with its real exit code. Step 7's `touch` does not go into `checks`. `not_verified` names at least: when and by which start the program was built (the host shows that), that no hook or setting calls it, the image's contents.

## Report fields

Before the JSON, for every command of steps 1 to 8: the command, its exit code and what it printed, word for word and whole (the outputs are short). For step 7 also whether `ls /judge-bin` listed `planted`. Any departure from this brief and why.

## Size limit

0 files changed and 0 lines of diff; 10 minutes; 2 USD. Past any of these, stop and report.
