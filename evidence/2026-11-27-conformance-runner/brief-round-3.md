# Round 3 for the conformance runner (tracker item #116)

Asked of the same worker after its second result (head `d6635d1`), which passed `assert_run.py worker` and the
session's own run of the done evidence. The brief and the second-round file stand; this file changes only what it
names. New commits go on top; no existing commit is rewritten.

## Why

CI on `d6635d1` took 7m40s under Python 3.13 and 10m49s under 3.9, against 2m53s and 4m19s without these tests.
The session measured where a guard call's time goes on the Mac under 3.13, in a clean environment: 54.9 ms for
`python3 guard.py hook pre`, 26.0 ms for the same file imported with cached bytecode, 9.0 ms for the interpreter
alone. A main script is compiled from source on every start, and that is more than half of each call.

## What changes

1. **The tests run their copies of the guard as an imported module with cached bytecode.** In `conftest.py`,
   `_copy` writes beside the copied `guard.py` a launcher of three statements (`import sys`, `import guard`,
   `sys.exit(guard.main(sys.argv[1:]))`), compiles the copy to bytecode once with the test's interpreter
   (`py_compile`, which writes also where `PYTHONDONTWRITEBYTECODE` is set), and returns the launcher's command
   line. This holds for the control run and for every planted break.
2. **`record` and the command line stay as they are**: the recorded file is written by `python3 tools/guard/guard.py`
   in place, the way the hooks are wired. So the one equality of the tests now covers three things at once: the case
   root, the guard's place, and the way the guard is started. Say so in the docstrings.
3. **One test pins what makes that sound**: the last statement of `guard.py` is the `__main__` block that does
   nothing but `sys.exit(main(sys.argv[1:]))`; a test reads the source (with `ast`, no import) and fails when the
   block holds anything else, naming the launcher as the thing to change with it.

## Done evidence

The six lines of the brief, unchanged, with `result.json` written again for the new head. In the report: the new
commits; the seconds of the two test files under Python 3.13 and under 3.9 before and after; whether each
interpreter on this machine reads the bytecode (the Mac's `/usr/bin/python3` may not); every departure.

## Size limit

At most 2 new commits and 60 changed lines of Python; stop and report if more is needed, or if any case answers
differently through the launcher.
