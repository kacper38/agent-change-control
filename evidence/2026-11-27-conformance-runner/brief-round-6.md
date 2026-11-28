# Round 6 for the conformance runner (tracker item #116)

Asked of the same worker after the third review (`bin/fresh-review --base b5231ef --pr 117` at `b2287d5`: COMMENT,
1 MINOR; the receipt is a comment on the pull request). It was sent as a message and written down here afterwards,
when the fourth review asked where the request was; the text below is the message, less its first line and the
paths of the owner's machine.

## What changes

The third review found a single MINOR point: the new symbolic-link branch of `other_files` has no test in the
suite, only a scratch check.

Add one planted break to `test_conformance_breaks.py`: a copy of the guard that leaves a dangling link in its
working folder (for example `os.symlink("nowhere", "dangling")` at a place every call passes, as the row that
leaves a file does), run on a small subset such as `cli:version`, caught. The row must fail if the link branch were
to follow the link or drop it, so check in the same test, or in a small one beside it, that the answer's
`other_files` names the link with `{"link": "nowhere"}` (use `run_cases` directly for that, as the non-UTF-8 test
does). Nothing else changes: no runner change unless the row shows a fault in the link branch, in which case stop
and report it.

The branch tip is `b2287d5`. `evidence/` and `DECISIONS.md` stay forbidden. The golden file must not change.

## Done evidence

The six lines of the brief, `result.json` for the new head, and a report of at most 12 lines: the commit, the
count of the new break, the test counts.

## Size limit

One commit, at most 25 changed lines of Python; nothing rewritten, nothing pushed.
