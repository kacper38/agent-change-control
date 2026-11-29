# Round 6 for part 1 of item #119: two more cases for one test

Asked of the first worker after the delta review of the fixes (`bin/fresh-review --base 520f1f0` at `745cdb2`, 3
MINOR; one is yours, the other two are the orchestrator's record). Paths and rules are those of
`brief-1-toolchain.md`; what is not named here does not change.

## The finding

The refusal of round 5 in `build.sh` walks three globs: `.cargo/*`, `.cargo/.[!.]*` and `.cargo/..?*`.
`test_anything_but_config_toml_in_tools_rs_cargo_is_refused` plants a plain name (`config`) and a dot name that is
a link (`.extra.toml`). Nothing plants a name that only the third glob finds (`..x`), and nothing plants a folder.

## What changes

Two more cases of that test: a file named `..x`, and a folder (`sub`, empty). Each is refused for `build` and
`fmt`, named in the message, and no cargo starts. `build.sh` does not change; if one of the two is not refused,
stop and report it instead of changing the script.

## Done evidence

All with exit code 0: `ruff check W/tools`; `PY 3.13` and `PY 3.9` on `W/tools/rs`; `git -C W status --porcelain`
shows only `?? result.json` and the untracked evidence folder; `git -C W diff --name-only 580cf8d..HEAD` names only
`tools/rs/tests/test_build_sh.py`. `result.json` for the new head.

## Report

At most 6 lines: the commit, the test count, anything done otherwise and why.

## Size limit

One commit, at most 12 changed lines, all in `tools/rs/tests/test_build_sh.py`; nothing rewritten, nothing pushed.
Stop and report at 25 tool calls.
