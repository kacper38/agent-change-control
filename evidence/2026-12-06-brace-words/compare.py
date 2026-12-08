"""Item #130, run 5: the words _brace_expand builds, at 9e535ae (run 2's head) and in the working tree, compared.
Seed 20261206, 200,000 words from the generator below. Run from the repository's root: python3 <this file>.
Standard library only; prints counts only (no word), and exits 1 when any word differs.
Run 6: a raise is compared by its reason; it counts as the cap's only when its reason is that version's _TOO_MANY_BUILT.
"""
import random
import subprocess
import sys
import time
import types

SEED = 20261206
COUNT = 200_000
OLD = "9e535aecf345eab37e852f4010aa2e2720bf39f8"  # run 2's head: _brace_expand before run 3's rewrite
PATH = "tools/guard/guard.py"


def _module(name: str, source: str):
    mod = types.ModuleType(name)
    mod.__file__ = PATH
    sys.modules[name] = mod
    exec(compile(source, f"{name}:{PATH}", "exec"), mod.__dict__)
    return mod


def _text(rng: random.Random) -> str:
    return "".join(rng.choice("ab-x./=") for _ in range(rng.randint(0, 3)))


def _seq(rng: random.Random) -> str:
    if rng.random() < 0.5:
        ends = [str(rng.randint(-4, 4)) for _ in range(2)]
        if rng.random() < 0.3:
            ends[0] = "0" + ends[0].lstrip("-")
    else:
        ends = [rng.choice("aAcxZ") for _ in range(2)]
    step = f"..{rng.randint(-3, 4)}" if rng.random() < 0.3 else ""
    return "{" + "..".join(ends) + step + "}"


def _word(rng: random.Random, depth: int) -> str:
    """One word: text, closed and open groups, sequences, braces that are no group, `${…}`, nesting, quote and
    escape characters and the reader's stand-ins for a quoted `{`, `}` and `,`."""
    out = []
    for _ in range(rng.randint(1, 3)):
        k = rng.random()
        inner = depth < 2
        if k < 0.25:
            out.append(_text(rng))
        elif k < 0.45 and inner:  # a closed group, its alternatives nested
            out.append("{" + ",".join(_word(rng, depth + 1) for _ in range(rng.randint(1, 3))) + "}")
        elif k < 0.55 and inner:  # an open group: commas and no `}`
            out.append("{" + ",".join(_word(rng, depth + 1) for _ in range(rng.randint(1, 3))))
        elif k < 0.68:
            out.append(_seq(rng))
        elif k < 0.76:  # braces that are no group
            out.append(rng.choice(["{}", "{a}", "{a..}", "{..b}", "}", ",", "{", "{1..2..}"]))
        elif k < 0.82 and inner:
            out.append("${" + _word(rng, depth + 1) + "}")
        elif k < 0.92:  # quote and escape characters, and the stand-ins
            out.append(rng.choice(["'", '"', "\\{", "\\,", "\\}", "\x02", "\x03", "\x04", "'{a,b}'"]))
        else:
            out.append(_text(rng))
    return "".join(out)


def _run(mod, word: str):
    try:
        return ("words", mod._brace_expand(word))
    except mod.CommandNotRead as exc:  # kept with its reason: two raises are equal only when their reasons are
        return ("raised", str(exc))


def main() -> int:
    t0 = time.monotonic()
    old_src = subprocess.run(["git", "show", f"{OLD}:{PATH}"], capture_output=True, text=True, check=True).stdout
    with open(PATH, encoding="utf-8") as f:
        new_src = f.read()
    old, new = _module("_brace_old", old_src), _module("_brace_new", new_src)
    rng = random.Random(SEED)
    equal = different = built = 0
    cap = {old: 0, new: 0}  # raised with that version's _TOO_MANY_BUILT
    other = {old: 0, new: 0}  # raised with any other reason
    for _ in range(COUNT):
        word = _word(rng, 0)
        a, b = _run(old, word), _run(new, word)
        for mod, got in ((old, a), (new, b)):
            if got[0] == "raised":
                if got[1] == mod._TOO_MANY_BUILT:
                    cap[mod] += 1
                else:
                    other[mod] += 1
        built += a[0] == "words" and a[1] != [word]
        if a == b:
            equal += 1
        else:
            different += 1
    print(f"seed {SEED}; words {COUNT}; equal {equal}; different {different}; built other words at {OLD[:7]} "
          f"{built}; raised with the cap's reason at {OLD[:7]} {cap[old]}, in the working tree {cap[new]}; "
          f"raised with another reason at {OLD[:7]} {other[old]}, in the working tree {other[new]}; "
          f"{time.monotonic() - t0:.1f} s")
    return 1 if different else 0


if __name__ == "__main__":
    sys.exit(main())
