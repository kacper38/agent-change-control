# Round 2 for the conformance runner (tracker item #116)

Asked of the same worker after its first result (head `06fdd01`), which passed `assert_run.py worker`. The brief
beside this file stands in every field; this file changes only what it names. New commits go on top: the four
existing commits are not rewritten, and `e7d13e3` stays the first one.

## What changes

1. **`build` is dropped, `ts` is relaxed.** As built, the value of both is replaced and the key must stand. The
   Rust program will write `build` in every log line and the Python guard writes none, so no log line of the Rust
   program could equal a recorded one. Take the member `build` out of a JSON log line whole (key, value and its
   separator, wherever it stands in the line); `ts` keeps its place and only its value is relaxed. Two rows prove
   it: a copy of the guard whose `log_decision` entry also holds `"build": "abc123"` gives no difference on the
   cases that write a log line, and a copy that leaves `ts` out is caught.
2. **The port check runs for the tests too.** `check_port()` is called only by `main`, so under pytest a listener
   on 127.0.0.1:8012 shows as three unexplained differences. Call it in `run_cases`, beside `check_root`.
3. **One full run per test session, not two.** The golden file is recorded with the guard in place, from one root.
   So compare the golden file with the run of the unpatched copy from the other root (`control`) and drop the
   fixture `live`: equality then shows at once that the file is what the guard answers now and that neither the
   case root nor the guard's place changes an answer. Say so in the docstrings. `record` must therefore never be
   run through a copy; say that where `record` is described.
4. **No number in a test that a new fixture or table row moves.** The golden file is re-recorded whenever the
   guard or its corpus changes, and that must be the only act needed:
   - the counts per kind are floors (at least the numbers of 0.12.2), and the case ids still equal the golden ids;
   - the always-denying program fails every case; the always-silent program fails every case whose recorded answer
     has output, an exit code other than 0 or a telemetry file, and no other;
   - a planted break is caught when the run exits 1 and names at least one case, each inside its subset; the
     counts stay out of the assertions and in your report;
   - when the golden file is not what the guard answers, the failure names the command that records it again;
   - a test fails when the version in the golden file's name is not the version the file's `cli:version` answer holds.

## Done evidence

The six lines of the brief, unchanged, with `result.json` written again for the new head. In the report: the new
commits, the seconds of the two test files under Python 3.13 and 3.9 after the change, the planted-break counts
of the new head, and every departure.

## Size limit

At most 3 new commits and 150 changed lines of Python; stop and report if more is needed.
