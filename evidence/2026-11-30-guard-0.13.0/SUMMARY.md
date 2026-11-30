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
