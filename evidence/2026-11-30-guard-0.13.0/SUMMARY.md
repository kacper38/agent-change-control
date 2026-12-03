# Evidence: guard 0.13.0 (item #109, Phase 2 step 2.1b)

Machine paths are cut to `<worktree>` (the item's worktree), `<scratch>` (the orchestrating session's scratch
folder), `<main checkout>` and `<home>`. Command text of real sessions stays out: the replay files hold numbers only.

## The packets and their briefs

`tools/orchestration/brief_lint.py` passes `brief-1-rows.md`, `brief-2-code.md` and `brief-2-round-3.md`.
`brief-1-round-2.md` is a delta of `brief-1-rows.md` ("holds in full except where this file changes it") and fails
the lint on its own: it has no "Output format" and no "Report fields", which it took from the brief it changes.

| Step | Brief | Commits | Done evidence, rerun by the orchestrator |
|---|---|---|---|
| Rows, part 1 | `brief-1-rows.md` | `7742ffe` | `done-evidence-1.sh`, `done-evidence-1-7742ffe.txt` (`new-rows-red.py`: every `new` row fails on 0.12.3) |
| Rows, round 2 | `brief-1-round-2.md` | `8a16d0a` | `done-evidence-1-round-2-8a16d0a.txt` |
| Code, part 2 | `brief-2-code.md` | `71df462` … `0f1eb21` (10) | `done-evidence-2.sh`, `done-evidence-2-0f1eb21.txt` |
| Code, round 3 | `brief-2-round-3.md` | `0ecefcd` (rows), `11a95ba`, `801e5c1`, `55d3375` | `done-evidence-2-round-3-55d3375.txt`, `worker-result-2-round-3-55d3375.json` |
| Docs | none (the orchestrator) | `cf134a7` | `done-evidence-final.sh`, `done-evidence-final-cf134a7.txt` |

J's merge (`8e52555`) came in by the merge commit `7a59fb0`, so every hash above stays valid.

## Probes (each command through `hook pre` of 0.12.3 and of the head named, never run)

- `guard-probe.py`: the gaps round 3 closed. `guard-probe-0f1eb21.txt` is the code's first head (the `/approve` spellings,
  the ssh and http credential sources and `git branch -c main backup` answered wrong), `guard-probe-55d3375.txt` the
  head after round 3.
- `guard-probe-neighbours.py` with `guard-probe-neighbours-55d3375.txt`: neighbours that stay as they were, and one
  stricter case named in `DECISIONS.md` (a backtick in a body that names `/approve`).
- `guard-probe-grep.py` with `guard-probe-grep-55d3375.txt`: the quote-blind first pass splits a quoted grep pattern
  at `;` and `|`, at 0.12.3 as at 0.13.0 (the cause of three cells of the replay).

## The 45-day replay

`replay-run.sh` runs `replay.py` (branch `docs/handover-2026-11-17`, `g070/`) on 0.12.3 against `55d3375` in both
boundaries: `replay-summary.txt`, `replay-own.txt`, `replay-client.txt`. Weaker: none. Stronger: 59 occurrences in
58 cells; `DECISIONS.md` (2026-11-30) says what they are.

## Rounds 4 and 5

| Step | Brief | Commits | Done evidence, rerun by the orchestrator |
|---|---|---|---|
| Code, round 4 | `brief-2-round-4.md` | `5eadc55` (rows), `79883c2`, `f6a4ae9`, `d46cdad`, `0b02285`, `afa71c5` (recorded answers), `86be162` (word floors) | `done-evidence-2-round-4-86be162.txt`, `worker-result-2-round-4-86be162.json`; `round-4-failed-on-b958193.txt` is the worker's run of the new rows on `b958193` (failed lines and the count only) |
| Round 5 | none (the orchestrator's own commits) | `32e6717` (rows), `ca1c45c`, `e3b628f` (rows), `7e6eadf` | `round-5-rows-red-86be162.txt` and `round-5-anchor-rows-red-ca1c45c.txt` (each round's rows on the code before its fix), `done-evidence-2-round-5-7e6eadf.txt` |
| Docs | none (the orchestrator) | `aa28bb5` | `done-evidence-final.sh`, `done-evidence-final-aa28bb5.txt` |
| Merge of main (K, #107) | none | `1a58430` | `done-evidence-final-1a58430.txt` |

The brief of round 4 names the scratch files of its time: `brief-m2-code.md` is `brief-2-code.md` here, and the
probes it names are `guard-probe-ref.py`, `guard-probe-review.py` and `guard-probe-review2.py`.

## Probes of rounds 4 and 5 (0.12.3 against the head named, each command through `hook pre`, never run)

- `guard-probe-ref.py`, `guard-probe-review.py`, `guard-probe-review2.py`: the reviews' findings, probed before round
  4's brief.
- `guard-probe-round-5.py` with `guard-probe-round-5-86be162.txt`: round 4's head; it found `ssh://git@host` denied
  and the stored `git config http.cookieFile` silent.
- `guard-probe-clone.py` with `guard-probe-clone-ca1c45c.txt`: `git clone` of a forged repository, and `git clone -c
  remote.origin.fetch=…`, silent; the cause of round 5's second fix (the probe shows the clone calls, which stay
  silent; the merge rows M7 show the fix).
- Every probe again at `7e6eadf`: `guard-probe-<name>-7e6eadf.txt`. No answer there is weaker than 0.12.3's.

## Planted breaks of round 4

`breaks-round-4/<name>.diff` is the change in the worker's copy of `guard.py` against `86be162`; `<name>.txt` holds
the failed tests and the count of this session's rerun of `test_guard_0130.py` in that copy. Six match the worker's
lists exactly. For `tie-strip` the worker ran the tie test alone; this rerun of the whole file fails the tie test and
19 more tests of the `/approve` rows of round 3.

## Reviews

`review-1-rows-8a16d0a.txt`, `review-2-code-44b51d4.txt`, `review-3-round-3-55d3375.txt` and
`review-4-docs-b958193.txt` are the outputs of `bin/fresh-review` on the four slices; `review-receipts/` holds the
receipt of each (only the last was the pull request's head, so only it was posted there). `DECISIONS.md` answers
every finding.

## The replay at the round 5 head

`replay.py` is the tool itself: branch `docs/handover-2026-11-17`, path `g070/replay.py`, commit
`f9e40af6dadf3fa32c8ebb651a70af7896f3f2c9`, sha256 `4cde71345d4d951c709f2a87f93ef686eca041002be2d76d3ce15f1c9a758488`
(it holds no machine path, so the cut left it unchanged). `replay-7e6eadf-own.txt` and `replay-7e6eadf-client.txt`:
0.12.3 against `7e6eadf`. Weaker: none. Stronger: 60 occurrences in 59 cells.

## Round 6

| Step | Commits | Evidence, run by the orchestrator |
|---|---|---|
| Rows: the review's findings | `2542bad` | `round-6-rows-red-cf0108a.txt` (the rows on the code of `cf0108a`) |
| Rows: the repository gh merges on | `342c9ec` | `round-6-remote-rows-red-2542bad.txt` (the merge rows on the code of `2542bad`) |
| Code | `d1901b7` | the guard suite in the round's checks |
| Rows: abbreviated switch options | `0841cb1` | `round-6-switch-rows-red-d1901b7.txt` (the shell rows on the code of `d1901b7`) |
| Code | `8b2ea6d` | `done-evidence-final-8b2ea6d.txt` (`done-evidence-final.sh` at the code head) |

- `round-4-rows-red-5eadc55.txt`: this session's rerun of round 4's rows on `5eadc55` (its `guard.py` is
  `b958193`'s): the same 208 failed tests as the worker's `round-4-failed-on-b958193.txt`.
- `tags-check.py` with `tags-0123-8b2ea6d.txt`: every row of `test_guard_0130.py` at `8b2ea6d` against 0.12.3's
  `guard.py` (the command is in the script's docstring); 604 `kept` tests pass, 960 `new` tests fail, none against
  its tag.
- Probes: `guard-probe-round-6.py` with `guard-probe-round-6-7e6eadf.txt` (the review's cases, silent at round 5's
  head) and `guard-probe-round-6-8b2ea6d.txt`; `guard-probe-round-6b.py` with `guard-probe-round-6b-8b2ea6d.txt`
  (`http.extraHeader`, `core.sshCommand`, `GIT_SSH_COMMAND`, `GIT_SSH`); every earlier probe again at `8b2ea6d`:
  `guard-probe-<name>-8b2ea6d.txt`. No answer there is weaker than 0.12.3's.
- The replay at `8b2ea6d`: `replay-8b2ea6d-own.txt` and `replay-8b2ea6d-client.txt`. Weaker: none. Stronger: 60
  occurrences in 59 cells, per rule as at `7e6eadf`.
- Reviews of round 5: `review-5-code-docs-aa28bb5.txt`, `review-6-evidence-a-e1d038e.txt`,
  `review-7-evidence-b-6a7f40a.txt` (A and B are scratch commits that split `47e8405`, whose diff passed the review's
  cap; B's tree is `47e8405`'s) and `review-8-head-cf0108a.txt`, each with its receipt in `review-receipts/` (only
  the last was the pull request's head). `DECISIONS.md` answers every finding.

## Round 7

| Step | Commits | Evidence, run by the orchestrator |
|---|---|---|
| Rows: the review of round 6 | `fb59b1b` | `round-7-rows-red-496474d.txt` (the rows on the code of `496474d`) |
| Code | `6f49366` | `done-evidence-final-6f49366.txt` (`done-evidence-final.sh` at the code head) |

- `guard-probe-round-7.py`: the review's cases, with `guard-probe-round-7-496474d.txt` (before the fix; the confirmed
  form `read X <<< …; --body="$X"; echo '$X'` is silent there) and `guard-probe-round-7-6f49366.txt`.
- `probes-6f49366-vs-8b2ea6d.txt`: every earlier probe again at `6f49366`, each with the same answers as at `8b2ea6d`.
- `tags-check.py` now counts a `new` row as red only when it FAILED; `tags-0123-6f49366.txt`: 614 `kept` tests pass
  on 0.12.3, 978 `new` tests fail, none against its tag, no ERROR.
- The replay at `6f49366`: `replay-6f49366-own.txt` and `replay-6f49366-client.txt`. Weaker: none. Stronger: 61
  occurrences in 60 cells, those of `8b2ea6d` plus this session's own debugging command of round 7.
- The review of round 6: `review-9-head-496474d.txt` with its receipt (the pull request's head then).

## Round 8

| Step | Commits | Evidence, run by the orchestrator |
|---|---|---|
| Rows: the review of round 7 | `9865c50` | `round-8-rows-red-caa2e6c.txt` (the rows on the code of `caa2e6c`) |
| Rows: bodies brace expansion builds | `4e6fd2b` | `round-8-brace-rows-red-9865c50.txt` (the shell rows on the code of `9865c50`) |
| Code: the line read by its quotes | `5969f2e` | `done-evidence-final-5969f2e.txt` (`done-evidence-final.sh` at the code head) |

- `guard-probe-round-8.py` with `guard-probe-round-8-caa2e6c.txt` (before the fix) and `guard-probe-round-8-5969f2e.txt`.
- `probes-5969f2e-vs-6f49366.txt`: every earlier probe again at `5969f2e`; the one change is `--body "cost \$5, owner
  to /approve later"`, silent again, as at 0.12.3.
- `tags-0123-5969f2e.txt` (run with `tags-check.py`): 626 `kept` tests pass on 0.12.3, 1,002 `new` tests fail, none
  against its tag, no ERROR. `tags-check-round-6.py` is the script of round 6, recovered from `496474d`, which made
  `tags-0123-8b2ea6d.txt`.
- The replay at `5969f2e`: `replay-5969f2e-own.txt` and `replay-5969f2e-client.txt`. Weaker: none. Stronger: the
  same 60 cells as at `6f49366`.
- The review of round 7: `review-10-head-caa2e6c.txt` with its receipt (the pull request's head then).

- `ab-time.py` with `ab-time-6f49366-5969f2e.txt`: `hook pre` timed interleaved on the guards of `6f49366` and
  `5969f2e` under the same load (a macOS maintenance `find`); a median of 51 ms for both. `conformance-alone-5969f2e.txt`:
  the conformance run alone at that load, 4,939 cases, 0 differ.

## Round 9

| Step | Commits | Evidence, run by the orchestrator |
|---|---|---|
| Rows: the review of round 8 and gh's flag spellings | `ec0b438` | `round-9-rows-red-1c3b6c5.txt` (the rows on the code of `1c3b6c5`) |
| Rows: gh api graphql's query field | `b99eb20` | `round-9-graphql-rows-red-ec0b438.txt` (the A2 to A4 rows on the code of `ec0b438`) |
| Row: a false `--approve` | `5d79aa7` | a kept row; `round-9-breaks.txt` shows the break it pins |
| Code: gh's options as pflag reads them, every word read | `1cd5d3b` | `done-evidence-final-1cd5d3b.txt` (`done-evidence-final.sh` at the code head) |

- `breaks-r9.py` with `round-9-breaks.txt`: 14 planted breaks, each one change to `guard.py` at `1cd5d3b`, run against
  the A rows of rounds 8 and 9; each turns at least one row red. Without the comment branch only 474 is red, without
  the here-document test only 475: rows 451 and 452 of round 8 stay green, as the review of round 8 said.
- `guard-probe-round-9.py` with `guard-probe-round-9-1c3b6c5.txt` (before the fix) and
  `guard-probe-round-9-1cd5d3b.txt`; it also holds the older forms left to backlog #130, silent in both.
- `probes-compare.sh` with `probes-1cd5d3b-vs-5969f2e.txt`: every earlier probe again at `1cd5d3b`; the verdicts are
  those of `5969f2e`, and the reason of an unread comment no longer says "whose body".
- `tags-0123-1cd5d3b.txt` (run with `tags-check.py`): 647 `kept` tests pass on 0.12.3, 1,092 `new` tests fail, none
  against its tag, no ERROR.
- The replay at `1cd5d3b`: `replay-1cd5d3b-own.txt` and `replay-1cd5d3b-client.txt` (0.12.3 against the head): weaker
  none, stronger 69 occurrences in 68 cells. `replay-1c3b6c5-1cd5d3b-own.txt` and `replay-1c3b6c5-1cd5d3b-client.txt`
  (round 8's guard against round 9's on the same window): weaker none, stronger 1 cell, this session's own check of
  gh's flag parser.
- The review of round 8: `review-11-head-1c3b6c5.txt` with its receipt (the pull request's head then).

## Round 10

| Step | Commits | Evidence, run by the orchestrator |
|---|---|---|
| Rows: the review of round 9 | `afa11f4` | `round-10-rows-red-d219934.txt` (the A2, A3 and A5 rows on the code of `d219934`) |
| Code: a plain body read first, gh's placeholders as text | `77b353b` | `done-evidence-final-77b353b.txt` (`done-evidence-final.sh` at the code head) |

- `breaks-r10.py` with `round-10-breaks.txt`: four planted breaks, one per change of round 10; each turns its rows red.
- `guard-probe-round-10.py` with `guard-probe-round-10-d219934.txt` (before the fix) and
  `guard-probe-round-10-77b353b.txt`.
- `probes-compare-round-10.sh` (`probes-compare.sh` with round 9's probe added) and `probes-77b353b-vs-1cd5d3b.txt`: every earlier probe answers at
  `77b353b` as at `1cd5d3b`.
- `tags-0123-77b353b.txt`: 659 `kept` tests pass on 0.12.3, 1,113 `new` tests fail, none against its tag, no ERROR.
- The replay at `77b353b`: `replay-77b353b-own.txt` and `replay-77b353b-client.txt` (0.12.3 against the head);
  `replay-1cd5d3b-77b353b-own.txt` and `replay-1cd5d3b-77b353b-client.txt` (round 9's guard against round 10's).
- The review of round 9: `review-12-head-d219934.txt` with its receipt (the pull request's head then).

## Round 11

| Step | Commits | Evidence, run by the orchestrator |
|---|---|---|
| Rows: the review of round 10 | `8be556e` | `round-11-rows-red-74ab4a0.txt` (the A1, A2, A3 and A5 rows on the code of `74ab4a0`) |
| Code: gh's placeholders in gh api's path word only | `33245a8` | `done-evidence-final-33245a8.txt` (`done-evidence-final.sh` at the code head) |

- `breaks-r11.py` with `round-11-breaks.txt`: four planted breaks of round 11's change; each turns a row red.
- `guard-probe-round-11.py` with `guard-probe-round-11-74ab4a0.txt` (before the fix) and
  `guard-probe-round-11-33245a8.txt`: the named file-descriptor forms, the plain redirections, and the older form in
  front of gh api's path (silent at 0.12.3 as at the head; backlog #130).
- `probes-compare-round-11.sh` (`probes-compare.sh` with round 10's probe added) and `probes-33245a8-vs-77b353b.txt`:
  every earlier probe answers at `33245a8` as at `77b353b`.
- `tags-0123-33245a8.txt`: 665 `kept` tests pass on 0.12.3, 1,131 `new` tests fail, none against its tag, no ERROR.
- The replay at `33245a8`: `replay-33245a8-own.txt` and `replay-33245a8-client.txt` (0.12.3 against the head);
  `replay-77b353b-33245a8-own.txt` and `replay-77b353b-33245a8-client.txt` (round 10's guard against round 11's).
- The review of round 10: `review-13-head-74ab4a0.txt` with its receipt (the pull request's head then).

## Round 11's review and main's merge (L, #108)

- The review of round 11: `review-14-head-b3f7ead.txt` with its receipt (COMMENT, 1 MINOR, the pull request's head
  then). `review14-probe.py` with `review14-probe-33245a8.txt`: its forms, a named file descriptor as the value of a
  gh api flag in front of the path, silent at 0.12.3 as at `33245a8` (the code at `b3f7ead`; backlog #130).
- Main's merge of L (`bbaa90c`) came in by the merge commit `718c6e2`, so every hash above stays valid.
  `done-evidence-final-718c6e2.txt`: the final checks at the merge commit.

## Round 12 (the owner's choice on L's probe (d))

- The review of main's merge, in two slices: `review-15-merge-718c6e2.txt` (the merge, `b3f7ead..718c6e2`, run in a
  scratch worktree at `718c6e2`; its receipt was not posted, as the pull request's head had moved on) and
  `review-16-record-dc5e2f7.txt` (the record, `718c6e2..dc5e2f7`), each with its receipt.
- `review14-probe-2.py` with `review14-probe-2-dc5e2f7.txt`: review 14's forms again, with exit codes, stderr, the
  guards' sha256 and two controls (the record slice's MAJOR on `review14-probe.py`).
- `round-12-rows-red-33245a8.txt`: the merge rows of round 12 on the code of `33245a8` (the code at `dc5e2f7`): the
  16 M8 rows fail, the pins pass.
- `breaks-r12.py` with `round-12-breaks.txt`: six planted breaks of round 12's change; each turns a row red.
- `guard-probe-round-12.py` with `guard-probe-round-12-f594b4d.txt`: the host's merge on real history, in a scratch
  local clone of this repository with `approval: required` committed on its origin/main, through 0.12.3, `33245a8`
  and `f594b4d`.
- `probes-compare-round-12.sh` (`probes-compare-round-11.sh` with round 11's probe added) and
  `probes-f594b4d-vs-33245a8.txt`: every earlier probe at `f594b4d` against its answers at `33245a8`.
- `tags-0123-f594b4d.txt`: the rows' tags against 0.12.3.
- The replay at `f594b4d`: `replay-f594b4d-own.txt` and `replay-f594b4d-client.txt` (0.12.3 against the head);
  `replay-33245a8-f594b4d-own.txt` and `replay-33245a8-f594b4d-client.txt` (round 11's guard against round 12's).
- `done-evidence-final-f594b4d.txt`: the final checks at the head of round 12's code and rows.

## The review of round 12

- `review-17-head-9190c47.txt` with its receipt: the review of `dc5e2f7..9190c47`.
- `replay-diff.py` with `replay-diff-33245a8-f594b4d.txt`: the replay cells of `33245a8` and `f594b4d` compared by
  cause, counts only (its MAJOR).
- `ab-time-merge.py` with `ab-time-merge-f594b4d.txt`: `hook pre` timed on the merge form under the key in the probe
  clone of round 12, for 0.12.3, `33245a8` and `f594b4d`. A first try looked the heads up with `git log --all`,
  which does not list the clone's detached commits; it timed a merge with an empty head and is not kept.
- `review14-probe-2.py` now makes its own `probe-repo`; `review14-probe-2-9190c47.txt` is its run in a fresh folder,
  with the same answers as `review14-probe-2-dc5e2f7.txt`. The copy that made that first file is in `9190c47`.
- `done-evidence-final-9190c47.txt`: the final checks over the record commit of round 12, which edits `README.md` and
  `docs/SYSTEM.md`.

## Names

Each file here was cut from a file of the orchestrating session (machine paths replaced). The scripts that cut them
are not kept; this table gives each file's source and the sha256 of the committed file.

| Evidence file | Cut from | sha256 of the committed file |
|---|---|---|
| `brief-1-rows.md` | `<scratch>/brief-m1-rows.md` | `037a98ed91b60f3a7ac175e2aab53f4a70cc53ff196204a2b7189f9c59016d52` |
| `brief-1-round-2.md` | `<scratch>/brief-m1-round-2.md` | `3f16ef1cc15fdbf5b445cf44641f0d6c52c89e99be1d03337443ee9c4dd12969` |
| `brief-2-code.md` | `<scratch>/brief-m2-code.md` | `b27d12dae407d13983f5f4680c49a172bc993809b80c77313498546af341a5e4` |
| `brief-2-round-3.md` | `<scratch>/brief-m2-round-3.md` | `d3730bced94637ed4bf326342708a35a9050638db0cd32f00dd3adfa0f7cc8f1` |
| `done-evidence-1.sh` | `<scratch>/m1-recheck.sh` | `a2fbbcdf84e7e34eff5259021c199731de38d259eb7a4e79a17bba08c5fe4dd3` |
| `done-evidence-1-7742ffe.txt` | `<scratch>/m1-recheck.txt` | `66d639d357d7178b94f619c1c809bab48667da296d58af169dabe7e52c91c47b` |
| `done-evidence-1-round-2-8a16d0a.txt` | `<scratch>/m1-recheck-r2.txt` | `ed3fba6e18ee67dcf5a6ebc9f1c706bcaee5fd2b9d78c6097661b89d02cf57f6` |
| `new-rows-red.py` | `<scratch>/m1/new-rows-red.py` | `e2bcbf34b2c384eb15e40142aafec06ff0dc866f9bc1d22dd4ad48c6c0bfafaf` |
| `done-evidence-2.sh` | `<scratch>/m2-recheck.sh` | `cdc7536e1a5ace7d3f4a50cd727017f145021010117d36881db25bcd16f65913` |
| `done-evidence-2-0f1eb21.txt` | `<scratch>/m2-recheck.txt` | `7dec82514e7271bbc1a2b924886bdb939f46cb6ec92f513bc77c343a7ef09633` |
| `done-evidence-2-round-3-55d3375.txt` | `<scratch>/m2-recheck-r3.txt` | `0df7b8ede902b806f692f208ed42237662b2a8af3d07d41a37198b8edab1d538` |
| `worker-result-2-round-3-55d3375.json` | `<worktree>/result.json` | `69d9ad28f82ec608f5dabd15d32040ef65ecc14d38c928aa382fdc275c309914` |
| `guard-probe.py` | `<scratch>/m2/probe-gaps.py` | `6322923ad1c9d6fa58ecbfeccd4e3a60526ef95592ef013647fe6fc2913d1bf4` |
| `guard-probe-0f1eb21.txt` | `<scratch>/ev/probe-0f1eb21.txt` | `a1c559fe0c50395fa20710435dd5c5bb1b60ad7ad4b2ca453b8ff57d6a29a3b3` |
| `guard-probe-55d3375.txt` | `<scratch>/ev/probe-55d3375.txt` | `f1172d42f4226b3092c73f8643004a2d999f7f298d1b6c6f9bbeecd340fe0bb7` |
| `guard-probe-neighbours.py` | `<scratch>/m2/probe-extra.py` | `aa5843399acda8279427483ccc6eb73b160f06b5a1fa2d70b43a2b2d625f35e6` |
| `guard-probe-neighbours-55d3375.txt` | `<scratch>/ev/probe-extra-55d3375.txt` | `7d123def6055c7c380a2b5afa7ff693a8cf325feffeb2015f5915f4e482997f7` |
| `guard-probe-grep.py` | `<scratch>/m2/probe-grep.py` | `fa75540eb720688648d3b4a2c93611258bdeb3b3b579c48f119cc495fee8fb64` |
| `guard-probe-grep-55d3375.txt` | `<scratch>/ev/probe-grep-55d3375.txt` | `7159bbe2577257e4cf880d6f29bda15ceb1dbbe687e5cd06a2cc492d89c7108d` |
| `replay-run.sh` | `<scratch>/replay/run.sh` | `fcdb4bb633a348186b11dd397b25d3b2c0892eb125dedbe6110bb31b4f3fdd06` |
| `replay-summary.txt` | `<scratch>/replay/summary.txt` | `9be34a8de4c70e05fb4383f597c47a4530e2c2bc30d46bf4ea993862796cb847` |
| `replay-own.txt` | `<scratch>/replay/out/own.log` | `fbefdcd24094b70e72568a4c729106e740f598603bede244ce2b671e4eee09ee` |
| `replay-client.txt` | `<scratch>/replay/out/client.log` | `ab31d15bb8d45fa0ad2f891c285037beb9abab9c9a7f66c7380f793a0d53d612` |
| `done-evidence-final.sh` | `<scratch>/done-evidence-final.sh` | `0eac328d457b9db66f8ecfc09dcd7a5b7744486536ffc5bfa7443fbc50c70c00` |
| `brief-2-round-4.md` | `<scratch>/brief-m2-round-4.md` | `52573d76c0bc88ce950849b78c0bacc630feb0b868d49d65e6fd40d29532568a` |
| `done-evidence-2-round-4-86be162.txt` | `<scratch>/m2-recheck-r4.txt` | `7e1184f5cb983414b34c3adcca0b6a387364e60932d6fa1a302a9ce674eba2d8` |
| `worker-result-2-round-4-86be162.json` | `<scratch>/ev-r4/worker-result-r4.json` | `9acb35bb4e73ff24c62797d2d788c174ee5ae821a6191632e586351a4fd36e7f` |
| `round-4-failed-on-b958193.txt` | `<scratch>/ev-r4/r4-failed.txt` | `e0ccb80f0ab48df47eb9410bf36b7dedf4b236615bc462ef8a23360c549e7a61` |
| `guard-probe-ref.py` | `<scratch>/m2/probe-ref.py` | `8503165f8b4e4d465dedeaeac1cee515bf7afee9eb02a28c060d5531585c509e` |
| `guard-probe-review.py` | `<scratch>/m2/probe-review.py` | `f904c4b66bac1764c533dc9b0b60d17120b613d6b4c3aef581a77edd059ab980` |
| `guard-probe-review2.py` | `<scratch>/m2/probe-review2.py` | `6bf7d756aa05d10ccb61a0826d32f4e536110e26624e258c422dac2556dd1283` |
| `guard-probe-round-5.py` | `<scratch>/m2/probe-r4-own.py` | `476685c669a3fa039e4f49ffdb4b913b9faf06e4ff53dd6e0356af1fd8eedb45` |
| `guard-probe-clone.py` | `<scratch>/m2/probe-r5.py` | `9a4ae6474aa578d4b8b58797eb11397f5917383511ebb21bcd7bf92c5066a86a` |
| `guard-probe-round-5-86be162.txt` | `<scratch>/m2/probe-r4-own-vs0123.txt` | `d57b103d041d2358dc10081d0bf4a57e5228c062e645643a6394a2d1c361b4bb` |
| `guard-probe-clone-ca1c45c.txt` | `<scratch>/m2/probe-r5-ca1c45c.txt` | `0b5165a8ae591608de00d9d66001b59f0600a261f03b591fc147f1b12ddeef30` |
| `round-5-rows-red-86be162.txt` | `<scratch>/m2/r5-rows-red-86be162.txt` | `eec9a09e77339fac8092cb20b3093b5eb8ac4680c0e3053b0b4bca19d92b4278` |
| `round-5-anchor-rows-red-ca1c45c.txt` | `<scratch>/m2/r5b-rows-red-ca1c45c.txt` | `b827365b569af7ae8db3be61251ec08c6e306b7bc434e05868b44b6b195d486b` |
| `done-evidence-2-round-5-7e6eadf.txt` | `<scratch>/m2-recheck-r5.txt` | `3614037476d611a6905972feb7bb7daee930704b59a79ea8aa3272616896659a` |
| `replay.py` | `<scratch>/replay/replay.py` | `4cde71345d4d951c709f2a87f93ef686eca041002be2d76d3ce15f1c9a758488` |
| `replay-7e6eadf-own.txt` | `<scratch>/replay/out-7e6eadf/own.log` | `5134923b0b8f319a37dce76b8c37c87fb0119d700979f213fd11bb0b46dd55a9` |
| `replay-7e6eadf-client.txt` | `<scratch>/replay/out-7e6eadf/client.log` | `e18675c6511c0ca8ef49c5dbe4e25309f3f14f1e4966976941bdd3e2e2975fb0` |
| `review-1-rows-8a16d0a.txt` | `<scratch>/fr/review-rows.txt` | `f08e5c63678aa330462d40254c3bd80edafe81408d59e80bc739ca381450f3c8` |
| `review-2-code-44b51d4.txt` | `<scratch>/fr/review-code.txt` | `8d3be77b99bb818e703726bf255b2666c802d849483760fb492d04479af924ef` |
| `review-3-round-3-55d3375.txt` | `<scratch>/fr/review-r3.txt` | `c2fac9c06ee3e725e6458d165f4dd0e743c3017de801c6df73b253e2225739ed` |
| `review-4-docs-b958193.txt` | `<scratch>/fr/review-docs.txt` | `de95aaf5becdfba51825d3584c62430e55357afce4fdb1e5c67812fe67a71a52` |
| `guard-probe-ref-7e6eadf.txt` | `<scratch>/ev-r4/probe-ref-7e6eadf.txt` | `d4c7f7deb832a77bb9e9b7af3f90afb6bae33a30323f2a652bb0ce83ef1082a7` |
| `guard-probe-review-7e6eadf.txt` | `<scratch>/ev-r4/probe-review-7e6eadf.txt` | `2403fb88ca481b76b4e4c5cd0a2f29e8c0bd41b28303941e1c2509401b196985` |
| `guard-probe-review2-7e6eadf.txt` | `<scratch>/ev-r4/probe-review2-7e6eadf.txt` | `2f317df3514e3e4823e7ba0ad52c2911cfbcfc9fe2a3ae647ef6084e2bf7b1bd` |
| `guard-probe-round-5-7e6eadf.txt` | `<scratch>/ev-r4/probe-round-5-7e6eadf.txt` | `35514bd999941d4a053a6ba9aee77d316e6e731969d9588ec43cb7c41d7200cf` |
| `guard-probe-clone-7e6eadf.txt` | `<scratch>/ev-r4/probe-clone-7e6eadf.txt` | `0b5165a8ae591608de00d9d66001b59f0600a261f03b591fc147f1b12ddeef30` |
| `breaks-round-4/ansi-c.diff` | `<scratch>/ev-r4/breaks/ansi-c.diff` | `2e5cc3198a6264be44ce22cacca57ba4d7043540981d66ab3f7582228eac6996` |
| `breaks-round-4/ansi-c.txt` | `<scratch>/ev-r4/breaks/ansi-c-rerun.txt` | `d9682de9bbad111e6d8e8f62ba26b70836b4a13c8c0d2923813b8f8f9be66b27` |
| `breaks-round-4/checkout-b-main.diff` | `<scratch>/ev-r4/breaks/checkout-b-main.diff` | `666639f85b61df87d9d32d9b36b763fb95e5ade8b563990aeb554e95d44b33fa` |
| `breaks-round-4/checkout-b-main.txt` | `<scratch>/ev-r4/breaks/checkout-b-main-rerun.txt` | `f93ca3965f8a21b6021f1765d5e202ad12f744b902dd942545a727aa22f29829` |
| `breaks-round-4/include-path.diff` | `<scratch>/ev-r4/breaks/include-path.diff` | `226e00c7651c28ec175e49a7ab335d7a3f0e142aa47bd0ddbc5bcd862cffbf37` |
| `breaks-round-4/include-path.txt` | `<scratch>/ev-r4/breaks/include-path-rerun.txt` | `76668ff568554057bc9a381f3989dcd9562c5a48e6a8d361ce9dbeff42cb918e` |
| `breaks-round-4/packed-refs.diff` | `<scratch>/ev-r4/breaks/packed-refs.diff` | `dd96596469d8637499702a873eef7c48f9c38d7e01491293e828636395b34910` |
| `breaks-round-4/packed-refs.txt` | `<scratch>/ev-r4/breaks/packed-refs-rerun.txt` | `7f74b00bc528abf43f4d115e6c329cbffbf42d502f544f085d593ff881162a62` |
| `breaks-round-4/remote-fetch-ask.diff` | `<scratch>/ev-r4/breaks/remote-fetch-ask.diff` | `62c0d4ec27d01175f1b6e42108890ecd3eedbf1bfa773f10483ce0ce4e11fa65` |
| `breaks-round-4/remote-fetch-ask.txt` | `<scratch>/ev-r4/breaks/remote-fetch-ask-rerun.txt` | `bd352a6b83de6bf1912061fea3bd7b18996e71ff4298c3569b493d201e380fff` |
| `breaks-round-4/stdin-body.diff` | `<scratch>/ev-r4/breaks/stdin-body.diff` | `f6c280bec8eb0aed58745c6b162764e1abbe7cf3b72c74eeaf201f6a07682e73` |
| `breaks-round-4/stdin-body.txt` | `<scratch>/ev-r4/breaks/stdin-body-rerun.txt` | `847de858fe0ed48c7739f29d2db58d1e6cf71d8efe2a26aa0cd7353ec6a25079` |
| `breaks-round-4/tie-strip.diff` | `<scratch>/ev-r4/breaks/tie-strip.diff` | `6ce2dfdc4f83b75315640362b3866f9d77c2255b48f965e827ddf532d07b09da` |
| `breaks-round-4/tie-strip.txt` | `<scratch>/ev-r4/breaks/tie-strip-rerun.txt` | `f0858b9e0b08806dfe314e69fecb53362dd1d81a0627ec15f5c80be2300866cf` |
| `review-receipts/8a16d0ae2d8cf3ecf58a0a4164c9767dcc7aa3de.json` | `<main checkout>/.git/worktrees/rows-8a16d0a/fresh-review/8a16d0ae2d8cf3ecf58a0a4164c9767dcc7aa3de.json` | `d45c30c8ed6161e7ae2878c47d16409a169640ea92556b09f491900fb9d3fc8e` |
| `review-receipts/44b51d4c2dfd568ad59b2e4550663c01d3604566.json` | `<main checkout>/.git/worktrees/code-44b51d4/fresh-review/44b51d4c2dfd568ad59b2e4550663c01d3604566.json` | `82eec5dcd6f3928349a096927f0561a129571da8910a2846ed0dd5bd100717f7` |
| `review-receipts/55d3375f538710090288a3740bccedbad0c50eb3.json` | `<main checkout>/.git/worktrees/r3-55d3375/fresh-review/55d3375f538710090288a3740bccedbad0c50eb3.json` | `acb76f29229b3b98b61fe5da90e3b98f96d5267c58b4e74caea07212c6afeed4` |
| `review-receipts/b9581934ebc4cf804fd693a2596a5bb3d9cd03d9.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/b9581934ebc4cf804fd693a2596a5bb3d9cd03d9.json` | `b8339ac40fbb94dd0b35145b85eef3c19749060f18d23c6395e00b7ea490b802` |
| `done-evidence-final-cf134a7.txt` | `<scratch>/done-evidence-final-cf134a7.txt` | `8defbad360593b0fb167cbf2183567f1bc62fdd5b93320fd1640a3c7f32c6ae9` |
| `done-evidence-final-aa28bb5.txt` | `<scratch>/done-evidence-final-aa28bb5.txt` | `855ecabd493050baf0797ca7950d96d57552652fbdf489a882a45f88c0858aa9` |
| `done-evidence-final-1a58430.txt` | `<scratch>/done-evidence-final-1a58430.txt` | `ee60f05f861fc2f45efd51c845f596f79e0dd6f4ed803ac43108f707e565dc1b` |
| `round-6-rows-red-cf0108a.txt` | `<scratch>/m2/r6-rows-red-cf0108a.txt` | `5c4dfbd6d69b3728c849b182fd4090408befcbe34c7a267377ccca1ff94ae6f9` |
| `round-6-remote-rows-red-2542bad.txt` | `<scratch>/m2/r6-rows2-red.txt` | `f53a1c73809e4b18218af6b2a2ea7c5b6f3376b4cc8779b61ee1b7103295c493` |
| `round-6-switch-rows-red-d1901b7.txt` | `<scratch>/m2/r6-switch-rows-red-d1901b7.txt` | `0488149cda3c3823629e6a8852a23c9b86c18c9995abe1ad3beb4b62d0396917` |
| `round-4-rows-red-5eadc55.txt` | `<scratch>/m2/round-4-rows-red-5eadc55.txt` | `42854c7ae458e5d14f7e5bf970b64e28d437040c97b6b1b2d4e2f67113b4796d` |
| `tags-check.py` | `<scratch>/ev-r7/tags-check.py` (round 7; round 6 cut it from `<scratch>/ev-r6/tags-check.py`) | `683f69e36b31cc6c4d5e75d992b501d3e10e92df845876e1fa39190b9b95f544` |
| `tags-0123-8b2ea6d.txt` | `<scratch>/ev-r6/tags-0123-8b2ea6d.txt` | `1e7311042a93bc09f6306689973dd4a04891ac565778aab1634866876757b163` |
| `guard-probe-round-6.py` | `<scratch>/m2/probe-r6.py` | `0d11a1f0abe4984209c95fec33076c7bdf62005c0512827cb30d0cc00e288a52` |
| `guard-probe-round-6-7e6eadf.txt` | `<scratch>/m2/probe-r6-7e6eadf.txt` | `a01e2a97c5b6a91d240e652a5950616720cd35930f6fbf3b08124c6ce3f6fb05` |
| `guard-probe-round-6b.py` | `<scratch>/m2/probe-r6b.py` | `5b6db59bca9d9c7eb2b7461d4d044f78b3da6517cb883727f01e49f4dc615002` |
| `guard-probe-round-6b-8b2ea6d.txt` | `<scratch>/ev-r6/probe-round-6b-8b2ea6d.txt` | `2f9eaed8d74287f6207c172fb8e97d5b9355e5399a3130691fd71a178cbc0c2e` |
| `replay-8b2ea6d-own.txt` | `<scratch>/replay/out-8b2ea6d/own.log` | `5af575d4287f8253fd5baaff63294b2c92995fa4599aee65093505336deba8a6` |
| `replay-8b2ea6d-client.txt` | `<scratch>/replay/out-8b2ea6d/client.log` | `92b040f917a1c9b85afb8431312f00cfeb2999dae32b4755d8f0701c6237af13` |
| `review-5-code-docs-aa28bb5.txt` | `<scratch>/fr/review-r5-code-docs.txt` | `8b9fdb3f24d6576fcc9459b5e258db9d9d7fffb049c1f9edcfe4963007c63f34` |
| `review-6-evidence-a-e1d038e.txt` | `<scratch>/fr/review-r5-evA.txt` | `d169de2ee0d96e1ee161d4ecba41bc57b566c42719ad86147c179021e19052c8` |
| `review-7-evidence-b-6a7f40a.txt` | `<scratch>/fr/review-r5-evB.txt` | `d73ddef68dbce2b9e92ef73173b4cd586ac8a895812c2359720907e697386d00` |
| `review-8-head-cf0108a.txt` | `<scratch>/fr/review-r5-head.txt` | `72506724dd6a9a68f107a49e9f160d16dd3a644e8a9f9d1e6a83d7c3dc5f8102` |
| `done-evidence-final-8b2ea6d.txt` | `<scratch>/ev-r6/done-evidence-final-8b2ea6d.txt` | `af5074d99c210eb8181181cdfd959dcaccd64c7d14cc39737e8c4af0936ac398` |
| `guard-probe-ref-8b2ea6d.txt` | `<scratch>/ev-r6/probe-ref-8b2ea6d.txt` | `d4c7f7deb832a77bb9e9b7af3f90afb6bae33a30323f2a652bb0ce83ef1082a7` |
| `guard-probe-review-8b2ea6d.txt` | `<scratch>/ev-r6/probe-review-8b2ea6d.txt` | `5be35febbd1220f927128eabbd31064b01ae64660c043579320b49ab699295c0` |
| `guard-probe-review2-8b2ea6d.txt` | `<scratch>/ev-r6/probe-review2-8b2ea6d.txt` | `2f317df3514e3e4823e7ba0ad52c2911cfbcfc9fe2a3ae647ef6084e2bf7b1bd` |
| `guard-probe-round-5-8b2ea6d.txt` | `<scratch>/ev-r6/probe-round-5-8b2ea6d.txt` | `475bd1e9d5cca94a220fb7d70bbbaef763adc562b58b8162c07926c1bfee33d4` |
| `guard-probe-clone-8b2ea6d.txt` | `<scratch>/ev-r6/probe-clone-8b2ea6d.txt` | `0b5165a8ae591608de00d9d66001b59f0600a261f03b591fc147f1b12ddeef30` |
| `guard-probe-round-6-8b2ea6d.txt` | `<scratch>/ev-r6/probe-round-6-8b2ea6d.txt` | `94aa9c4f9bee83df4c6ff2955a86910c158e2b454283e884c4fcbc009b66d8c1` |
| `review-receipts/aa28bb5bfdec36e84fb9a6835030287f400f8c21.json` | `<main checkout>/.git/worktrees/docs5/fresh-review/aa28bb5bfdec36e84fb9a6835030287f400f8c21.json` | `ed8cfdec65b809d7226671a0be20fddc192a55f08037f77ebe39d630fa03e45d` |
| `review-receipts/e1d038efcb8dd206d7c32215f33c7671c7fae57f.json` | `<main checkout>/.git/worktrees/evA/fresh-review/e1d038efcb8dd206d7c32215f33c7671c7fae57f.json` | `599038415add021e8be6ca5efc72e217153780917cb7f15d5b24347f29bcfeb9` |
| `review-receipts/6a7f40ae885a12a936581fe8f4805edec87adf8b.json` | `<main checkout>/.git/worktrees/evsplit/fresh-review/6a7f40ae885a12a936581fe8f4805edec87adf8b.json` | `7997bf0d60fbf9ec1157ac27ca5f6994c781674f2fc365c7f2668756d0ea2eda` |
| `review-receipts/cf0108a47a11395e96a476e99d6fdb2a96628b2b.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/cf0108a47a11395e96a476e99d6fdb2a96628b2b.json` | `46eb106ff11961d6484f43c3e9e729a5ee5f4a398426d74bbc3f03df4282c86f` |
| `round-7-rows-red-496474d.txt` | `<scratch>/m2/r7-rows-red-496474d.txt` | `2ca278e7a5918fb5a619068040e2d3735b0a0f4f5e98523b973488f72316282c` |
| `guard-probe-round-7.py` | `<scratch>/m2/probe-r7.py` | `af32d827e8099e440e9087a12c1ddb6d28a5f7c2e39074a855b1c2106c575272` |
| `guard-probe-round-7-496474d.txt` | `<scratch>/ev-r7/probe-round-7-496474d.txt` | `359b590a9218601580f14eef636bd8c0532ec2d2410207e5f54be00d05fd56f4` |
| `guard-probe-round-7-6f49366.txt` | `<scratch>/ev-r7/probe-round-7-6f49366.txt` | `5f6d56f5e89d70339eff30704c17d2009b6a6ff13370e30d40cb0d519974a2f7` |
| `probes-6f49366-vs-8b2ea6d.txt` | `<scratch>/ev-r7/probes-6f49366-vs-8b2ea6d.txt` | `f8b077bbcb9e789b1c0b6db0028da33e605b540c58630a545947c78cfdb21d54` |
| `tags-0123-6f49366.txt` | `<scratch>/ev-r7/tags-0123-6f49366.txt` | `fcd2b1a53f53bb38479f834e7e2a238bb88df673ead15dd8531812d688d3564e` |
| `replay-6f49366-own.txt` | `<scratch>/replay/out-6f49366/own.log` | `8d5be3b56f6e43d850c90a36af6aa91d55b283f37f24ca13199f3ff5f260dda1` |
| `replay-6f49366-client.txt` | `<scratch>/replay/out-6f49366/client.log` | `c5768ddcb057113aeab28da393e035514059d3a1cffce2de7018cec493d53d37` |
| `review-9-head-496474d.txt` | `<scratch>/fr/review-r6-head.txt` | `007d6bd6882d0ab1e3619bf5fe6709ff44db2c46821a9ab0a918ba014a281642` |
| `review-receipts/496474d05778d6033c633e66a3d6f5246bf7de38.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/496474d05778d6033c633e66a3d6f5246bf7de38.json` | `a660b8132ad149a0995b01e7c80045797f50bbb6cd3b55b75ed7982e7c087d5b` |
| `done-evidence-final-6f49366.txt` | `<scratch>/ev-r7/done-evidence-final-6f49366.txt` | `37d259a52bec4170728af6f35c2c45f2cf762ec40d1de4c39d39e8398fc66601` |
| `round-8-rows-red-caa2e6c.txt` | `<scratch>/m2/r8-rows-red-caa2e6c.txt` | `92def8255c39554b975142dc5544ebbc54c46545f4573bc1daf5cfb9c0d8155c` |
| `round-8-brace-rows-red-9865c50.txt` | `<scratch>/m2/r8-brace-rows-red-9865c50.txt` | `0596361b4ba25ecf7e37585550bff8ca8b342bb9980c2a647b0ee9da27bc8621` |
| `guard-probe-round-8.py` | `<scratch>/m2/probe-r8.py` | `27961e9b702342ab700a0b9f4b57a504b79859112fabb43e3d8ee2aef9659f1d` |
| `guard-probe-round-8-caa2e6c.txt` | `<scratch>/ev-r8/probe-round-8-caa2e6c.txt` | `045f3c82eaaea4cb14a7f817bd3552611a14b1b13c1e2032c1fb510b17722eb1` |
| `guard-probe-round-8-5969f2e.txt` | `<scratch>/ev-r8/probe-round-8-5969f2e.txt` | `c6d95a4cfe3c93ab3a63fc1ab9738ba046e1a504e38df10ab496148e5560e14b` |
| `probes-5969f2e-vs-6f49366.txt` | `<scratch>/ev-r8/probes-5969f2e-vs-6f49366.txt` | `6aa18ddfcf3f8c6f5c33f308137269b1352abe3181dcaef8366dd3232e17270f` |
| `tags-check-round-6.py` | `<scratch>/ev-r8/tags-check-round-6.py` | `ad2ab455b5389fc55434686e1d81c8b3ac2e3cf94133a9957e31bc84ec4e528c` |
| `tags-0123-5969f2e.txt` | `<scratch>/ev-r8/tags-0123-5969f2e.txt` | `e1ff44170fdb7b795a84f09a6dee064f32b918b4129dec37a74a7d1dab9bda71` |
| `replay-5969f2e-own.txt` | `<scratch>/replay/out-5969f2e/own.log` | `faa884b02c2816135a784b7d8329a4c2e7274fcc0baefa3c02f095cd59674fc2` |
| `replay-5969f2e-client.txt` | `<scratch>/replay/out-5969f2e/client.log` | `94d787da764347fd65ebd14f0273abc43c169676e517d928c1c35dd8946d63a7` |
| `review-10-head-caa2e6c.txt` | `<scratch>/fr/review-r7-head.txt` | `eaea2748623cda6671b16e1f5b4332fbdc438518d3709326a14e81ddbcd45b79` |
| `review-receipts/caa2e6cf834e2b94ad7bb49179ced14dab8b27f9.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/caa2e6cf834e2b94ad7bb49179ced14dab8b27f9.json` | `7fb4a7dbccd2ab057bafe1225000cc0a48e2c889ab6fa7be56339c5592df89fb` |
| `done-evidence-final-5969f2e.txt` | `<scratch>/ev-r8/done-evidence-final-5969f2e.txt` | `725edd55ef1160adcaed646d3aeb2e869f8598e58487b43ee72993fb3696cf13` |
| `conformance-alone-5969f2e.txt` | `<scratch>/ev-r8/conformance-alone-5969f2e.txt` | `b7c182b36f8611ca9115af98c8a659b15d7748f625b6349a5fc36461c5f78a18` |
| `ab-time.py` | `<scratch>/m2/ab-time.py` | `bdb79eb7e91b23b9eeb5c4e03c9f8b1d37f0384818dd8c1ebe9405065fd76830` |
| `ab-time-6f49366-5969f2e.txt` | `<scratch>/ev-r8/ab-time-6f49366-5969f2e.txt` | `761b3558363a794a69b7bf808197d7221770ac6e2d93ccebcca9564312084c37` |
| `round-9-rows-red-1c3b6c5.txt` | `<scratch>/ev-r9/round-9-rows-red-1c3b6c5.txt` | `0c24439f3f4e8dfd11d6fefb5baa4b8b3e3e905ea2eb8b0a8d534e7b5bf514bf` |
| `round-9-graphql-rows-red-ec0b438.txt` | `<scratch>/ev-r9/round-9-graphql-rows-red-ec0b438.txt` | `ada6536130877c8916090c7dd09b27b3ea679439953311b12e3dc8d59bd5d551` |
| `breaks-r9.py` | `<scratch>/ev-r9/breaks-r9.py` | `435a64207e66be88be103328bf6e16cad15cc8c15bb190227e416d8fc616a11b` |
| `round-9-breaks.txt` | `<scratch>/ev-r9/round-9-breaks.txt` | `e0672c8527aa76abd10d826170102a731889bba643cb153cb080a60e557ab46c` |
| `guard-probe-round-9.py` | `<scratch>/m2/probe-round-9.py` | `073160c286a452a14a898a1ef26ffb0edd852b4fd9015fb8521cc216d7689b55` |
| `guard-probe-round-9-1c3b6c5.txt` | `<scratch>/ev-r9/probe-round-9-1c3b6c5.txt` | `24409c7e3f61c9df75dec2571aa2c93ebe0bf079a16892a0dffef35f0b856aa2` |
| `guard-probe-round-9-1cd5d3b.txt` | `<scratch>/ev-r9/probe-round-9-1cd5d3b.txt` | `13a947ac8612bbb94ce49ad502026a949d0cc044f1d48fa37b9140bdffe6f95f` |
| `probes-compare.sh` | `<scratch>/ev-r9/probes-compare.sh` | `9caac102901d079b86a9249fb8c5754b5c66af8ac6060918d9f1c87fd0395931` |
| `probes-1cd5d3b-vs-5969f2e.txt` | `<scratch>/ev-r9/probes-1cd5d3b-vs-5969f2e.txt` | `9f0931f4cd69ba660417da31bf8943d0d04e472df87d06496981b16be447df61` |
| `tags-0123-1cd5d3b.txt` | `<scratch>/ev-r9/tags-0123-1cd5d3b.txt` | `4d02fcd2de9693f4e2104340823f9bdd17b8b1c64db0e56dba1b3d8b2d41c808` |
| `replay-1cd5d3b-own.txt` | `<scratch>/replay/out-1cd5d3b/own.log` | `806da3e2d83524e2e4332506c0312eede522ad78b644f3c061f2e236ed2bc12a` |
| `replay-1cd5d3b-client.txt` | `<scratch>/replay/out-1cd5d3b/client.log` | `908e13e8bf00720717168123fbe88fb4910c9f2dfa816e9cc6bcc7ff75c61fcb` |
| `replay-1c3b6c5-1cd5d3b-own.txt` | `<scratch>/replay/out-1c3b6c5-1cd5d3b/own.log` | `3d4eafe2a209c3d9823d886225cc0a0997c3e51b8a938f13a7f7257991cba0cd` |
| `replay-1c3b6c5-1cd5d3b-client.txt` | `<scratch>/replay/out-1c3b6c5-1cd5d3b/client.log` | `1853309f8442014869aeae658838da9d00ae0cd160270b76966f27ca202a82df` |
| `review-11-head-1c3b6c5.txt` | `<scratch>/fr/review-r8-head.txt` | `58631ae9f44e5c9d4170f6901ee29b216d36ff9d711c8627331926f7997408e7` |
| `review-receipts/1c3b6c524e0e9495acf4dec2cd4108c62d8f37c8.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/1c3b6c524e0e9495acf4dec2cd4108c62d8f37c8.json` | `79708b6a08bd54820d25aa1166d3d9a8aa4575adac5c1cb30108b6ff30a4bc7d` |
| `done-evidence-final-1cd5d3b.txt` | `<scratch>/ev-r9/done-evidence-final-1cd5d3b.txt` | `bc8338be454a9aabb1d8322e89bf3a2c955b895269f221e1a83b737f815df59f` |
| `round-10-rows-red-d219934.txt` | `<scratch>/ev-r9/round-10-rows-red-d219934.txt` | `1f79d7b5dcee02d3a569257daa8e27c60b2a4087caa78bdd83c6760a38913079` |
| `breaks-r10.py` | `<scratch>/ev-r9/breaks-r10.py` | `5c58ddb7b46dca01e902b8fb6b7d9303c1b59573628bcba92c0fe1f0f729109e` |
| `round-10-breaks.txt` | `<scratch>/ev-r9/round-10-breaks.txt` | `5c4f626c84e3b6a084f7f5684b179b9d92c407898763624106dde3c7ae705884` |
| `guard-probe-round-10.py` | `<scratch>/m2/probe-round-10.py` | `0ad6d57c48cbe4171780fde02338f6133d3673240fd6211d434886ec5b1ba7ff` |
| `guard-probe-round-10-d219934.txt` | `<scratch>/ev-r10/probe-round-10-d219934.txt` | `b78568bc65458fb311651535a9db0d59ef08341b0235d5e669f03a573419b3ac` |
| `guard-probe-round-10-77b353b.txt` | `<scratch>/ev-r10/probe-round-10-77b353b.txt` | `32058428b1f7befa629f298cd91cd7415f650f5b97ad9005b387eea3938b0e00` |
| `probes-compare-round-10.sh` | `<scratch>/ev-r10/probes-compare.sh` | `c0d679621ec305eda316b1a4b7edf8bf5c9d4321a24e103d5840c50aab6b0bf9` |
| `probes-77b353b-vs-1cd5d3b.txt` | `<scratch>/ev-r10/probes-77b353b-vs-1cd5d3b.txt` | `98ce5d102e2811f0f38ec61278125cd72ddfd6cad955ea796b2b085dc18c3766` |
| `tags-0123-77b353b.txt` | `<scratch>/ev-r9/tags-0123-77b353b.txt` | `72ae70c16bd95f88bd00c357505fe053aafccf8557b837af2494fb9f18b0211f` |
| `replay-77b353b-own.txt` | `<scratch>/replay/out-77b353b/own.log` | `7e8efb2174db9a58734c1dfe0c85b0862e2bb3d53527c227aaa9c4124059f81c` |
| `replay-77b353b-client.txt` | `<scratch>/replay/out-77b353b/client.log` | `858f36c097dbabaf6cf0b6181618f280aa61fa23514bca7fec4e0289e75c3532` |
| `replay-1cd5d3b-77b353b-own.txt` | `<scratch>/replay/out-1cd5d3b-77b353b/own.log` | `398054b47142ebd3e7031f3d68003580207a1e99c2bcfef8f9c27fec31b713d8` |
| `replay-1cd5d3b-77b353b-client.txt` | `<scratch>/replay/out-1cd5d3b-77b353b/client.log` | `c2691e4c3a73db4a6513312c65d0f8d8ea437a907d0db0b5123bcf52125aa055` |
| `review-12-head-d219934.txt` | `<scratch>/fr/review-r9-head.txt` | `1328a7a5ca15299411fe49c8b549b18d11ae24d717d3e8b1ee95690b98e776b1` |
| `review-receipts/d21993439b2a89a4a84c8bef8df03e8424701599.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/d21993439b2a89a4a84c8bef8df03e8424701599.json` | `c97ecf53cdb104296d3ad2dbf862dcfb6e9f3f9d31cc0b7ece18f2c4a847d56f` |
| `done-evidence-final-77b353b.txt` | `<scratch>/ev-r9/done-evidence-final-77b353b.txt` | `9840a60e892cd23a7b86064db93a470ed717907049201c1f4a29d01d2be43135` |
| `round-11-rows-red-74ab4a0.txt` | `<scratch>/ev-r11/round-11-rows-red-74ab4a0.txt` | `ae068829bf0e51b3b850343f08a6b8a1f5c933d2313b0e7694ea6cbe5d03c5f4` |
| `breaks-r11.py` | `<scratch>/ev-r11/breaks-r11.py` | `f1bfc27542461f98119841b9a1b20e14e26371176167b25cbaa9c7dc7f08d70d` |
| `round-11-breaks.txt` | `<scratch>/ev-r11/round-11-breaks.txt` | `a101d3d95a11c9da088d2f8988f53f9c1cf89cf6f62930bb04af78a7294af101` |
| `guard-probe-round-11.py` | `<scratch>/ev-r11/guard-probe-round-11.py` | `9475467ad5e1fc44d541ca03949e12728923fa50baca5cb3ca05fb379e91bfc4` |
| `guard-probe-round-11-74ab4a0.txt` | `<scratch>/ev-r11/probe-round-11-74ab4a0.txt` | `0bbcb2de11fe4bce0f5e6011f0c11cd8947f435195f0c4900d4bbf45ad314125` |
| `guard-probe-round-11-33245a8.txt` | `<scratch>/ev-r11/probe-round-11-33245a8.txt` | `ee58cb87291eb96b6bd44a4c202db5b4f994bd5ccb3090c5987a650bab3d7182` |
| `probes-compare-round-11.sh` | `<scratch>/ev-r11/probes-compare-round-11.sh` | `9f69f9bfe469cbad5871d7fc61c4fcb9f5cc0ba24f997860df3580a091037d16` |
| `probes-33245a8-vs-77b353b.txt` | `<scratch>/ev-r11/probes-33245a8-vs-77b353b.txt` | `f46f758cb2c9a2a614e17131d6ee6c01dee2fbac61bc41889cbc73108cd171ca` |
| `tags-0123-33245a8.txt` | `<scratch>/ev-r11/tags-0123-33245a8.txt` | `80b0f1546b550a992e89d703e966de1633bbdb41cd096d491220088db712adbe` |
| `replay-33245a8-own.txt` | `<scratch>/replay/out-33245a8/own.log` | `1a220ba2dcce51c6b4a63b53269a84bc73d7939903eeb1b1f6b8cea91c13e07b` |
| `replay-33245a8-client.txt` | `<scratch>/replay/out-33245a8/client.log` | `8860545f18336c9a863f70efdb5444ea72995984b894528cd6466c8754c7b93d` |
| `replay-77b353b-33245a8-own.txt` | `<scratch>/replay/out-77b353b-33245a8/own.log` | `b8e4d9bd729a743c3a77ee689f1e95265c6fa769c4849a733efc9343d0e91835` |
| `replay-77b353b-33245a8-client.txt` | `<scratch>/replay/out-77b353b-33245a8/client.log` | `3f357165fc007e747fcbba653130d348150b12554c62edaf392259062c487c8b` |
| `review-13-head-74ab4a0.txt` | `<scratch>/fr/review-r10-head.txt` | `a75cd3dbbb26a2037f20484d410386884302f761a498a1a7a4e63d1e0de49141` |
| `review-receipts/74ab4a0a193b2385384e4926bd0055aa8a58d246.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/74ab4a0a193b2385384e4926bd0055aa8a58d246.json` | `3692fb6691ac5370d6eabb875f450672d14b976add92032f1c748bfa626c0603` |
| `done-evidence-final-33245a8.txt` | `<scratch>/ev-r11/done-evidence-final-33245a8.txt` | `08883c74347df12c611de3145d28c8c6c763c90ccfe83fade6b97df10f04cee8` |
| `review-14-head-b3f7ead.txt` | `<scratch>/fr/review-r11-head.txt` | `9e5497b3f4acb3593a630ae2a51d55c0ce081722893bcb7e5d24579a553cd7ef` |
| `review-receipts/b3f7ead0ca3b020283907a40574d336dee2f4015.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/b3f7ead0ca3b020283907a40574d336dee2f4015.json` | `0b61e9924c3fa3065491fea5368fa4cdd5ec77ce4c531cce7b959da4cad05d69` |
| `review14-probe.py` | `<scratch>/ev-r11/review14-probe.py` | `de549347323ed4a5ff76e27baa4dea2d09ae0b6771c34748efddc1e4bc6b4724` |
| `review14-probe-33245a8.txt` | `<scratch>/ev-r11/review14-probe-33245a8.txt` | `f6854390609521a400625c8a2958ee580bf6088dc99dc3ea593f54f9ba3b5475` |
| `done-evidence-final-718c6e2.txt` | `<scratch>/merge-l/done-evidence-final-718c6e2.txt` | `da6f4db61686b750189c2d93972bb058e7daade2c5d6d2f6e9734fdf3bb0a97d` |
| `review-15-merge-718c6e2.txt` | `<scratch>/fr/review-merge-718c6e2.txt` | `db114091cd85bf6b7d6701daeca5979d93ead58f51cd22b7b6102118faeb9e7b` |
| `review-receipts/718c6e2cc5805ff481e16538f9cfe12df3313bc2.json` | `<main checkout>/.git/worktrees/merge718/fresh-review/718c6e2cc5805ff481e16538f9cfe12df3313bc2.json` | `1dd83ef14fcea2550fd5e29b3b591e45292409a2e6cc3280e7dbf1c46fab44af` |
| `review-16-record-dc5e2f7.txt` | `<scratch>/fr/review-docs-dc5e2f7.txt` | `3554a661423814dcf080788d716d7460fb6e11b7ba4e60d520a97efeb6d045e3` |
| `review-receipts/dc5e2f71c3070a602d1bfd70fd17303e6f0d31be.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/dc5e2f71c3070a602d1bfd70fd17303e6f0d31be.json` | `977346c235f1de24e704ac47d44ada30e8fd9139281e32578be585f9b2cd482d` |
| `review14-probe-2.py` | `<scratch>/ev-r11/review14-probe-2.py` | `cbd58126fce4ddac21494834885e23fbb86edc40a42ea076633233541f9b6f61` |
| `review14-probe-2-dc5e2f7.txt` | `<scratch>/ev-r11/review14-probe-2-dc5e2f7.txt` | `51a67f89a255400893daf8dc1ef47bc4c82784272815157b8c0846c94c78f2a1` |
| `round-12-rows-red-33245a8.txt` | `<scratch>/r12/rows-red-33245a8.txt` | `3068872b77b888384f94e560eabbf4cc3ea50e1907bed252302cf8a0cd313b0b` |
| `breaks-r12.py` | `<scratch>/ev-r12/breaks-r12.py` | `81db17a28ba4da37d54ac7878c392881d2e7ddf6794bbf63116e61209d7f9a5e` |
| `round-12-breaks.txt` | `<scratch>/ev-r12/round-12-breaks.txt` | `96952a4d348c1829ecda8324c728090b384d2e64ecbfaed81a5989a57648d208` |
| `guard-probe-round-12.py` | `<scratch>/ev-r12/guard-probe-round-12.py` | `155ffca53f30cfa1427052dcbe13ad7a32fe17d385cdbf9e67b1a3e9c644731f` |
| `guard-probe-round-12-f594b4d.txt` | `<scratch>/ev-r12/guard-probe-round-12-f594b4d.txt` | `3efb673aad67c2e17a754785029bd7909c15dd0c18ef3bf6cad9e8991cfb4fe7` |
| `probes-compare-round-12.sh` | `<scratch>/ev-r12/probes-compare-round-12.sh` | `ed4be107c348d2715d0d02623d4280caf3fa31b930f1fc76e359dec0adfe4f8e` |
| `probes-f594b4d-vs-33245a8.txt` | `<scratch>/ev-r12/probes-f594b4d-vs-33245a8.txt` | `fd4938415d1509c1ad23186d2b070e107f9a516f94421ac5ec998be5256f4e11` |
| `tags-0123-f594b4d.txt` | `<scratch>/ev-r12/tags-0123-f594b4d.txt` | `8da915e464875da298be5a7450b2879715a550d6afff563b373c16673e0afe75` |
| `replay-f594b4d-own.txt` | `<scratch>/replay/out-f594b4d/own.log` | `dd3255ba2811c86adb0bd42d05a08fbf7f72a8d131b1a19a33aad0ec88b48ace` |
| `replay-f594b4d-client.txt` | `<scratch>/replay/out-f594b4d/client.log` | `e735613365d5988547f9ebd4bd07b89b527f5584023a6498d19390e771a21881` |
| `replay-33245a8-f594b4d-own.txt` | `<scratch>/replay/out-33245a8-f594b4d/own.log` | `99a285e58ad377d7c304bfa61e8bc677ccc313639a60a8226a739eebbffaaaf2` |
| `replay-33245a8-f594b4d-client.txt` | `<scratch>/replay/out-33245a8-f594b4d/client.log` | `38f54fdeb8a177bd39ca3876f443703c8f356576ddbb1da6ab4ca3eeaa5d9286` |
| `done-evidence-final-f594b4d.txt` | `<scratch>/ev-r12/done-evidence-final-f594b4d.txt` | `abe0ef4ff3dacc4f7965e0bf45748680dc27e1ff3f7f494243521fa61ac951a2` |
| `review-17-head-9190c47.txt` | `<scratch>/fr/review-r12-head.txt` | `f36f5041400df5533a3dfdca4c689b0701c7f4657c887f50badbe676fcf1292b` |
| `review-receipts/9190c47f082af165938e5c9b3a3002962bb25d14.json` | `<main checkout>/.git/worktrees/guard-0130/fresh-review/9190c47f082af165938e5c9b3a3002962bb25d14.json` | `35dd8ba4b8ad1589bf33b4cd2e2a2a5b92300e8b58d2f3d68acebd8101ac1e11` |
| `replay-diff.py` | `<scratch>/ev-r13/replay-diff.py` | `5daf2431b84bff5c33f29a8fe162dfe5862b3a06f80102aef2938dc8f79e499e` |
| `replay-diff-33245a8-f594b4d.txt` | `<scratch>/ev-r13/replay-diff-33245a8-f594b4d.txt` | `19ef517e295a349cda9e207f92e65aa72f8c5d2c5cdc4dc6e9c144d5883cad4d` |
| `ab-time-merge.py` | `<scratch>/ev-r13/ab-time-merge.py` | `247e73026a06e5fc501755e1335f6db70d193ebf7906fe7ca049f3100e45a6a6` |
| `ab-time-merge-f594b4d.txt` | `<scratch>/ev-r13/ab-time-merge-f594b4d.txt` | `b7e1944ddbc3b3bc06f9e1f2ed9a3ec2d6767b1cc878a36e61abef68aa72e3b8` |
| `review14-probe-2-9190c47.txt` | `<scratch>/ev-r13/review14-probe-2-9190c47.txt` | `cc7ebe1cf7fe3d28ef384ba9905e935983fca20fbc4ff8e651e2b5e33afa17b1` |
| `done-evidence-final-9190c47.txt` | `<scratch>/ev-r13/done-evidence-final-9190c47.txt` | `5ea0e51cd24158f63adc54ee45790b03f2e3565666991f751fad0490f5461cb5` |
