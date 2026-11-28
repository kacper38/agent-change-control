# Round 4 for the conformance runner (tracker item #116)

Asked of the same worker after the first review (`bin/fresh-review --base e7d13e3 --pr 117` at `2aecb73`: COMMENT,
1 MAJOR and 5 MINOR; the receipt is a comment on the pull request). All findings hold; five are yours, the sixth
(a usage line in an evidence script) the session fixed. The brief and the files of rounds 2 and 3 stand; this file
changes only what it names. New commits go on top; no existing commit is rewritten.

## What changes

1. **`ts` is relaxed only in the form the guard writes** (MAJOR). Today any JSON value of `ts` is replaced, so a
   port that writes `null`, an epoch number or another format passes. Replace the value only when it is a string of
   the form `YYYY-MM-DDTHH:MM:SSZ`; any other value stays as it is and so differs. One more planted break proves
   it: a copy that writes the decision log's `ts` as an epoch number is caught. Every recorded value has that form
   already, so the golden file must not change by this.
2. **An empty selection is no pass.** `run` and `record` with a selection that holds no case exit 2 with a message
   that says so; a test row covers it.
3. **The table list is tied to its source.** `TABLES` and the row parsing copy what `test_never_weaker.py` reads,
   and nothing compares the two. A test (it may import `test_never_weaker`, pytest is there) compares
   `table_rows()` with `_table_inputs()` row by row: the same ids in the same order, and for each the same command
   or tool and path, branch and boundary. Any difference fails and names the row.
4. **A case can run without `KZ_HOST_INSTALL`.** Let a case take a variable out of the environment (a value of
   `None`), and add knob cases with the variable absent and `host_install` set in `guard.json` to `ask` and to
   `off`. Never absent with no `host_install` in the configuration: that is `auto`, which is left out by name.
5. **Files outside `telemetry/` are part of the answer.** After a case, every file under `repo/`, `home/` and
   `claude-config/` that `prepare` did not write, or whose content changed, goes into the answer by name and
   content, in a field that is left out when it is empty, so no recorded line changes unless the guard writes
   there. Set `PYTHONDONTWRITEBYTECODE=1` in the call environment, so that the interpreter itself writes nothing
   (the Mac's own 3.9 keeps its bytecode under `HOME`). One more planted break proves it: a copy that leaves a
   file in its working folder is caught.

## The golden file

Change 4 adds cases, so the file is recorded again, with the guard in place. That goes in a commit of its own that
holds only the golden file, and its diff must show added lines only. If any existing line changes (by change 1 or
5 in particular), stop and report which cases and why: that would be a finding about the guard, not something to
record over.

## Done evidence

The six lines of the brief, unchanged, with `result.json` written again for the new head. In the report: the new
commits; the new case counts; the planted-break rows added, with their counts; what the golden diff holds; every
departure.

## Size limit

At most 4 new commits and 160 changed lines of Python; stop and report if more is needed.
