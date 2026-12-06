# The words braces build, before and after run 3's rewrite (item #130)

What: `compare.py` loads `_brace_expand` from `tools/guard/guard.py` at `9e535aecf345eab37e852f4010aa2e2720bf39f8`
(run 2's head, the function before run 3's two-pass rewrite; read with `git show`) and from the working tree, each
in its own module object, and gives both the same 200,000 words from a seeded generator (seed `20261206`): text,
closed and open groups, integer and letter sequences (zero padding, steps, negative ends), nesting, braces that are
no group, `${…}`, quote and escape characters and the reader's stand-ins. It compares the two outputs word by word
(a word list, or the cap's `CommandNotRead`) and prints counts only; it exits 1 when any word differs.

Why: run 3 rewrote `_brace_expand` for cost (one scan per `{` was O(n²)); the review of run 4 (finding 3) asked that
the claim "the words built are 9e535ae's" can be run again from the repository. The rows H1 and H3 of
`tools/guard/tests/test_built_words.py` check cost and path, the table of group G a few words; this checks many.

Command, from the repository's root (standard library only, about 20 s on Python 3.13):

    python3 evidence/2026-12-06-brace-words/compare.py

Run on 2026-12-06 in the box, the working tree at `c98f421a5180533c12de8290d5b8f3d962e2fe26` (whose `guard.py` is
that of `6cc56334d957f803f9c84a2ac3ce8874073adea8`), on Python 3.13 and 3.9, both printing:

    seed 20261206; words 200000; equal 200000; different 0; built other words at 9e535ae 97745; raised at 9e535ae 26043; raised in the working tree 26043

So no word differs: 97,745 build other words than the one written, 26,043 pass the cap in both, the rest are text.
Not compared: words the generator does not make (longer or deeper ones, bash 3.2's and zsh's readings).
