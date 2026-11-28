# Round 5 for the conformance runner (tracker item #116)

Asked of the same worker after the delta review (`bin/fresh-review --base 2aecb73 --pr 117` at `b5231ef`: COMMENT,
1 MAJOR and 5 MINOR; the receipt is a comment on the pull request). The MAJOR finding and one MINOR are prose in
`DECISIONS.md` and the session's; four are yours. The brief and the files of rounds 2 to 4 stand; this file changes
only what it names. New commits go on top; no existing commit is rewritten.

## What changes

1. **Every `--only` prefix must match a case.** Today only a selection that is empty as a whole is refused, so
   `--only cli:version --only crash-typo` checks one case and exits 0. Refuse (exit 2) when any prefix matches no
   case, and name the prefix; a test row covers a good prefix beside a misspelled one.
2. **A file that is gone is seen, and a link that is left.** `other_files` holds only files present after the
   calls. A name `prepare` wrote that is gone afterwards enters it too (with `null` in place of content), and a
   symbolic link the calls leave enters it by its target, dangling or not. `describe` prints both. One more planted
   break proves the first: a copy that deletes `repo/.claude/guard.json` is caught.
3. **The row's verdict word is checked where it can be.** `test_never_weaker.py` throws the word away, so there is
   no second reader to compare with. Instead: a test fails when a row's word is not one of the words the table
   modules use (name the set per module, from the modules' own text), and the counts of rows that expect `ask` and
   that expect `deny` are floors of 0.12.2, so a parse that slid toward the weakest word would show. The rule
   column is not compared: a table case runs `hook pre` and does not use it. Say both in the test's docstring.
4. **A note on one case.** `knob:host-install-config-ask:pip` cannot tell a program that reads `host_install: ask`
   from one that ignores the key on a host, where `auto` asks too; it can in a container, where `auto` is silent,
   and `host-install-config-off` tells them apart everywhere. Say so in a comment at the case.

## The golden file

None of the four changes an answer, so the file must stay as it is. If it would change, stop and report.

## Done evidence

The six lines of the brief, unchanged, with `result.json` written again for the new head. In the report: the new
commits; the count of the new planted break; the two floors and the sets of words; every departure.

## Size limit

At most 3 new commits and 90 changed lines of Python; stop and report if more is needed.
