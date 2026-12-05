# Secret scan of the added lines (item #146, plan rev 4, row 4.6), 2026-12-05

Built in a box by an Opus session on the branch `feat/secret-scan`, from `main` at
`2a485d36f1b73f1de026be16d72ab26b1ff2f49a`. No value and no line's text is in this file: a finding is named by
commit, path, line, pattern and shape only.

## Files

- `ci-step.patch`: the step of the job `guards`, written by `git diff` from the working tree; the host applies it
  with `git apply --index` in one commit and the owner pushes it.

## Calibration

`python3 tools/scan/secret_scan.py range 47ffc1a98893c3a56ead7c8c07ab6ea11a4a3bf7..origin/main`, with `origin/main`
at `2a485d3`. `origin/main~200` does not exist (the first-parent chain holds 190 commits), so the range starts at the
oldest commit the clone holds, as the brief allows. Read: 870 commits that are no merge, 1,430,782 added lines
(each commit's and the range's as a whole) and 12,546 message lines; 30 binary files skipped. 20 seconds.

| pattern | before (the table un-narrowed) | after (the scan) |
|---|---|---|
| `openai-anthropic-key` | 8 | 0 |
| `github-token` | 1 | 1 |
| `private-key` | 1 | 1 |
| every other pattern and the canary | 0 | 0 |
| all | 10 | 2 |

Class (i), a false positive of a pattern: the eight `openai-anthropic-key` findings, each `sk-` with a letter directly
before it. Paths: `tools/rs/vendor/memchr-2.8.3/src/vector.rs` (1), two files of
`evidence/2026-11-28-rust-toolchain/` (6), `DECISIONS.md` (1). The narrowing of the brief's step 5 takes each out;
no further narrowing and no pattern left out. `test_a_name_with_sk_inside_a_word_is_no_key` holds their eight
shapes.

Class (ii), a token-shaped literal in a test, left as it is (count: 2, under the limit of ten):

- commit `2952c2c4e571`, `tools/guard/tests/test_cli.py` line 70, `github-token`; still on `main` at that line.
- commit `0202cf1860dc`, `tools/identity/tests/test_app_token.py` line 111, `private-key`; no longer on `main`.

Class (iii), a key's shape anywhere else: none.

## The forge's settings, read as the App

`python3 tools/scan/secret_scan.py forge` on 2026-12-05 at 21:00 UTC, under the App's installation token:

```
GAP security_and_analysis is not in the forge's answer: this token cannot see the setting; run it under the owner's login
```

Exit code 1, as plan rev 4, section 1 expects: the App's token does not see the setting. Nothing was switched.

## What remains

1. The host's commit: `git apply --index evidence/2026-12-05-secret-scan/ci-step.patch` and nothing else, with the
   subject `ci(guards): scan the added lines for secrets (#146)`; then
   `tools/tests/test_workflows.py::test_guards_scans_the_added_lines_for_secrets` turns green, and the owner pushes.
   If `ci.yml` changed on `main` and the patch no longer applies, that test says what the step must hold.
2. The planted run: a branch from that head, `python3 tools/scan/secret_scan.py plant <a new file>`, one commit, a
   pull request into `feat/secret-scan` that is never merged. `guards` must be red with one finding `canary`; the
   run's address and that line go into this folder; the pull request is closed.
3. The owner switches on secret scanning and push protection; then `python3 tools/scan/secret_scan.py forge` under
   his login must exit 0, and its output goes into this folder.
4. The first run on `main` after the merge shows the pushed range read (the summary line of the step).
