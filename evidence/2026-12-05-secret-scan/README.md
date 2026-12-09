# Secret scan of the added lines (item #146, plan rev 4, row 4.6), 2026-12-05

Built in a box by an Opus session on the branch `feat/secret-scan`, from `main` at
`2a485d36f1b73f1de026be16d72ab26b1ff2f49a`. No value and no line's text is in this file: a finding is named by
commit, path, line, pattern and shape only.

## Files

- `ci-step.patch`: the step of the job `guards`, written by `git diff` from the working tree; the host applied it
  with `git apply --index` in one commit, `f9ff6a9`, and the owner pushed it.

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

Rerun on 2026-12-08, the same range, with the scan at `61936c3`: its code changed after the calibration, in `4f14fd1`,
`7d3bcf5`, `1336918` and `50cb8a7` (it reads merges since `4f14fd1`); the table it imports did not. Read: 943 commits,
merges included, 1,430,960 added lines and 12,822 message lines; 30 binary files skipped. 20 seconds, exit 1, with
the same two findings of class (ii) and no other.

## The forge's settings, read as the App

`python3 tools/scan/secret_scan.py forge` on 2026-12-05 at 21:00 UTC, under the App's installation token:

```
GAP security_and_analysis is not in the forge's answer: this token cannot see the setting; run it under the owner's login
```

Exit code 1, as plan rev 4, section 1 expects: the App's token does not see the setting. Nothing was switched.

## After the box

1. Done: the host's commit `f9ff6a9`, `git apply --index evidence/2026-12-05-secret-scan/ci-step.patch` and nothing
   else, with the subject `ci(guards): scan the added lines for secrets (#146)`, pushed by the owner. From it
   `tools/tests/test_workflows.py::test_guards_scans_the_added_lines_for_secrets` passes.
2. Done: the planted run. The owner's pull request #171 (`test/secret-scan-canary` into `feat/secret-scan`, opened
   2026-12-07, never merged, closed after this record) adds one commit, `4e12b54`, on `8cb4891`: the file
   `planted-canary.txt` with the kit's canary, written by `secret_scan.py plant`. `guards` failed at the scan, the
   steps before it passed: run https://github.com/kacper38/agent-change-control/actions/runs/47899526963 (job
   146911066153), exit 1:

   ```
   secret-scan: 1 finding(s) in 8cb48919d81423823b2b51ac855ad3bb3472404d..4e12b544c12b1f344be7e0047890deaa4fb886b0: 1 commit(s), 2 added line(s) and 9 message line(s) read, 0 binary file(s) skipped
   4e12b544c12b1f344be7e0047890deaa4fb886b0 planted-canary.txt:1: canary: aaa-aaaaaa-000a0000000a00a0a0a00000000a0000
   secret-scan: a value pushed to the forge is exposed: revoke it first, then remove it
   ```

   The log names the canary by its shape only. Its value stands in the planted commit `4e12b54`, on the branch
   `test/secret-scan-canary`, which the owner deletes, and in `refs/pull/171/head`, which stays on the forge after the
   pull request was closed (the read below, taken while the branch still stood) and, by GitHub's page below, after the
   branch is deleted; that last part is not observed here. Read after the close, on 2026-12-08 at 14:13 UTC, exit 0:

   ```
   $ git ls-remote origin refs/pull/171/head refs/heads/test/secret-scan-canary
   4e12b544c12b1f344be7e0047890deaa4fb886b0	refs/heads/test/secret-scan-canary
   4e12b544c12b1f344be7e0047890deaa4fb886b0	refs/pull/171/head
   ```

   GitHub's page on removing sensitive data,
   https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository,
   read on 2026-12-08, says that a push to refs starting with `refs/pull/` fails, "since GitHub marks those as
   read-only", and that commits may stay accessible "Through any pull requests that reference them". It is the kit's
   synthetic canary, no credential; a later scan that reads the forge's pull request refs finds it, and this record
   says what it is.
3. Done: secret scanning and push protection are on. The owner read them back with
   `python3 tools/scan/secret_scan.py forge` under the owner's login on 2026-12-08 at about 12:00 UTC, exit 0:

   ```
   OK secret_scanning: enabled
   OK secret_scanning_push_protection: enabled
   ```
4. The first run on `main` after the merge shows the pushed range read (the summary line of the step).
