# The words braces build, before and after run 3's rewrite (item #130)

What: `compare.py` loads `_brace_expand` from `tools/guard/guard.py` at `9e535aecf345eab37e852f4010aa2e2720bf39f8`
(run 2's head, the function before run 3's two-pass rewrite; read with `git show`) and from the working tree, each
in its own module object, and gives both the same 200,000 words from a seeded generator (seed `20261206`): text,
closed and open groups, integer and letter sequences (zero padding, steps, negative ends), nesting, braces that are
no group, `${…}`, quote and escape characters and the reader's stand-ins. It compares the two outputs word by word
(a word list, or a `CommandNotRead` with its reason) and prints counts only; it exits 1 when any word differs. Since
run 6 two raises are equal only when their reasons are, and the raises are counted by reason at each version: with
the cap's reason (that version's `_TOO_MANY_BUILT`) and with any other reason.

Why: run 3 rewrote `_brace_expand` for cost (one scan per `{` was O(n²)); the review of run 4 (finding 3) asked that
the claim "the words built are 9e535ae's" can be run again from the repository. The rows H1 and H3 of
`tools/guard/tests/test_built_words.py` check cost and path, the table of group G a few words; this checks many.

Command, from the repository's root (standard library only, about 20 s on Python 3.13):

    python3 evidence/2026-12-06-brace-words/compare.py

Run 6, on 2026-12-06 in the box, the working tree's `guard.py` that of `6cc56334d957f803f9c84a2ac3ce8874073adea8`
(this script at `5bcc0d30af5d29a822c62228e88e1e97ad23452b`, unchanged since), each line exactly as printed. Python 3.13:

    seed 20261206; words 200000; equal 200000; different 0; built other words at 9e535ae 97745; raised with the cap's reason at 9e535ae 26043, in the working tree 26043; raised with another reason at 9e535ae 0, in the working tree 0; 18.6 s

Python 3.9:

    seed 20261206; words 200000; equal 200000; different 0; built other words at 9e535ae 97745; raised with the cap's reason at 9e535ae 26043, in the working tree 26043; raised with another reason at 9e535ae 0, in the working tree 0; 23.3 s

The last field, the seconds, varies with the machine and its load; every other field must not.
So no word differs: 97,745 build other words than the one written, 26,043 raise `CommandNotRead` with the cap's
reason in both and none with another reason, the rest are text.
Not compared: words the generator does not make (longer or deeper ones, bash 3.2's and zsh's readings).
