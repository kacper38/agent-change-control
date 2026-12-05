---
name: orchestrate
description: Split a task into packets and run them with worker agents — a linted brief per packet, the first packet end to end, worker results and headless runs checked by assert_run.py, merge-ready before any merge. Use when a task is big enough for more than one agent, or when a headless Claude job or a fan-out has to be planned or checked.
user_invocable: true
---
# Orchestrate

## The levels (depth two)

- **Level 0, the orchestrator** (this session): plans, writes the briefs, splits the work, reads results. It decides no merge.
- **Level 1, workers**: one engineer agent per packet, each in its own worktree; it returns a structured result.
- **Level 2, sub-workers**: read-only helpers a worker may start (a search, one verifier). They never write.
  Nothing deeper: each layer multiplies tokens and nobody reads level-3 output.

## The shape follows the job

- Packets with a person present: `Agent` fan-out from this session, each with a written brief.
- Repeatable or headless: a saved workflow; it is flat, so its verify stage replaces level 2.
- A client or secret repository: never a cloud feature.

## Procedure

1. **Split** the task into packets: one packet = one tracker item = one branch = one pull request.
2. **Brief** each packet from [`brief-template.md`](brief-template.md) (a filled one: [`brief-example.md`](brief-example.md)).
   Every field is filled; the output format is the `worker-result/1` object. The field `Decision block` names
   the packet's heading in `DECISIONS.md`, or says `No block:` and why. Lint before you send it:
   `python3 tools/orchestration/brief_lint.py <brief>`. A brief that fails is not sent.
3. **First packet end to end** before the others start: worker, result check, review. Fix the brief
   template's gaps it shows, then fan out the rest.
4. **Fan-out limit**: at most five agents without asking the owner, and no two agents with the same job.
5. **Check each result** as data, never from prose:
   `python3 tools/orchestration/assert_run.py worker <result.json> --repo <worktree>`.
   It fails a head that is not the branch tip and a non-zero check; it prints what was not verified.
   The exit codes are the worker's own report: re-run the brief's done evidence before you rely on it.
6. **A missing result is a gap**, never a pass: read the branch state (`git log`, the worktree) and re-brief
   the packet. Never guess what the worker did.
7. **Headless jobs** follow the D4 contract (`--permission-mode dontAsk` with narrow allow rules,
   `--max-budget-usd`, `--max-turns`, background tasks off, `--json-schema`). Check the output file:
   `python3 tools/orchestration/assert_run.py run <output.json>`. The exit code of `claude -p` is no evidence.
8. **Before any merge**: `python3 tools/orchestration/assert_run.py merge-ready <N>`. It passes only when the
   head is the branch tip, the checks are green, the newest fresh-review receipt for that head says APPROVE
   or COMMENT and the pull request adds a `DECISIONS.md` line. A COMMENT can carry open findings: answer
   each (fix or rebut, on record) before the merge; the tool does not check that. The merge is the command
   it prints, run only where the repository's standing rules let an agent merge; otherwise hand the printed
   command to the owner.

## The decision log

- A pull request writes its `DECISIONS.md` block under its own heading only, and that heading is on `main` before the packet starts. The block starts with its date, and with its item when the heading names none. No heading line is changed, not even the packet's own: a changed heading conflicts with the block of the heading above it.
- Headings come in batches, with a plan's pull request or in one pull request for the items filed since. A batch goes at the end of the file and ends with the heading and block of the pull request that brings it, so the file never ends with an open heading. One such pull request is open at a time.
- A heading is one line, unique in the file, with no backtick and no single quote: `## item #N — title (plan, row)`, or `## plan, row — title` while the row has no item.
- The brief's field `Decision block` holds one line: `Heading:` and the heading, `Batch heading:` and the own heading of the pull request that brings a batch (not on `main` by design), or `No block:` and why. The worker's first command is `grep -c -x -F -- '<heading>' DECISIONS.md`: under `Heading:` it must print `1`, under `Batch heading:` it must print `0`, and anything else stops the packet. Under `Batch heading:` the worker adds the heading at the end of the file together with its block, behind the batch's other headings.
- A dropped packet leaves its heading; the next batch writes one dated line under it that says so.
- No tool checks that a block stands under the brief's heading: `merge-ready` wants an added line and no more, so the reviewer reads the heading in the diff.

## In Copilot

Only the flat fan-out applies: briefs, results and the `assert_run.py` checks as above, no level 2.

## What this does not do

- It does not prove a headless job ran with the flags; `run` checks the contract on the output only.
- `merge-ready` reads gh and git at one moment; a push after it is caught only by `--match-head-commit`.
- A review receipt is a file a session could write itself: it stops a forgotten review, not a hostile session.
- Receipts live in the git folder of the worktree where `bin/fresh-review` ran; run `merge-ready` there.
- "Green" means the checks GitHub lists at that moment; a required check that has not reported yet is not
  seen. Branch protection on the forge is the backstop.
- `worker` trusts the exit codes the worker reports; it re-runs nothing.
