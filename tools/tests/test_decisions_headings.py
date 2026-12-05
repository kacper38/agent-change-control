"""`DECISIONS.md` headings (tracker item #142, plan rev 4, row P1): two pull requests that each write a block under
their own heading merge in either order; two that each append at the end conflict. A rewritten heading conflicts
with the block above it, and a second batch conflicts with the block of an open last heading. Each test runs git in
a repository of its own; the last one reads the real file."""
from __future__ import annotations

import collections
import os
import pathlib
import re
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
INTRO = "# Decision log\n\nOne line per decision: what, why, what would change it.\n\n"
CLOSED = "## 2026-12-01 — a closed block\n\n- 2026-12-01: a decision, its why, what would change it.\n\n"
H1, H2, H3 = "## item #1 — the first packet", "## item #2 — the second packet", "## item #3 — the third packet"
OWN = "## item #4 — the batch\n\n- 2026-12-04: the batch's own block.\n"
BASE = INTRO + CLOSED + f"{H1}\n\n{H2}\n\n{H3}\n\n" + OWN
BASE_OPEN = INTRO + CLOSED + f"{H1}\n\n{H2}\n\n{H3}\n\n"  # a batch that ends with an open heading
BLOCK_A = "- 2026-12-05: block a, a decision, its why, what would change it."
BLOCK_B = "- 2026-12-06: block b, a decision, its why, what would change it."
BLOCK_C = "- 2026-12-07: block c, a decision, its why, what would change it."
BOTH = INTRO + CLOSED + f"{H1}\n\n{BLOCK_A}\n\n{H2}\n\n{BLOCK_B}\n\n{H3}\n\n" + OWN
BATCH = "## item #5 — the next packet\n\n## item #6 — the next batch\n\n- 2026-12-08: the next batch's own block.\n"
# git runs without the caller's `GIT_` variables, without global or system configuration and without the global or
# the system-wide attributes file (review 1); the system-wide file has no test, since planting one would write
# outside the test's folder
# and the fixture `no_home` gives it an empty home, for a git older than 2.32 that ignores GIT_CONFIG_GLOBAL (review 2)
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1")
GIT = ["git", "-c", f"core.attributesFile={os.devnull}"]  # `-c` works on every git version


@pytest.fixture(scope="module", autouse=True)
def no_home(tmp_path_factory):
    home = str(tmp_path_factory.mktemp("home"))
    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(ENV, "HOME", home)
        mp.setitem(ENV, "XDG_CONFIG_HOME", home)
        yield pathlib.Path(home)


def git(repo: pathlib.Path, *args: str) -> str:
    r = subprocess.run([*GIT, *args], cwd=repo, capture_output=True, text=True, env=ENV)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def merge(repo: pathlib.Path, branch: str) -> int:
    """`git merge` of a branch into `main`, as a pull request's merge commit; its exit code."""
    return subprocess.run([*GIT, "merge", "-q", "--no-ff", "--no-edit", branch], cwd=repo, capture_output=True,
                          text=True, env=ENV).returncode


def commit(repo: pathlib.Path, text: str, message: str) -> None:
    (repo / "DECISIONS.md").write_text(text, encoding="utf-8")
    git(repo, "add", "DECISIONS.md")
    git(repo, "commit", "-q", "-m", message)


def repository(tmp_path: pathlib.Path, base: str, branches: dict) -> pathlib.Path:
    """`main` holds `base` as DECISIONS.md; each branch, made from `main`, is one commit of its text."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    git(repo, "config", "commit.gpgsign", "false")
    commit(repo, base, "base")
    for name, text in branches.items():
        git(repo, "switch", "-q", "-c", name, "main")
        commit(repo, text, name)
    git(repo, "switch", "-q", "main")
    return repo


def fill(text: str, heading: str, block: str) -> str:
    """The block written under its heading, as a pull request does."""
    assert text.count(f"{heading}\n\n") == 1, heading
    return text.replace(f"{heading}\n\n", f"{heading}\n\n{block}\n\n", 1)


def append(text: str, block: str) -> str:
    """A heading and its block appended at the end, as pull requests did up to 2026-12-04."""
    return text.rstrip("\n") + "\n\n" + block


def conflicted(repo: pathlib.Path) -> bool:
    unmerged = git(repo, "diff", "--name-only", "--diff-filter=U")
    return unmerged == "DECISIONS.md" and "<<<<<<<" in (repo / "DECISIONS.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("order", [("a", "b"), ("b", "a")])
def test_two_blocks_under_their_own_headings_merge_in_either_order(tmp_path, order):
    repo = repository(tmp_path, BASE, {"a": fill(BASE, H1, BLOCK_A), "b": fill(BASE, H2, BLOCK_B)})
    for branch in order:
        assert merge(repo, branch) == 0, branch
    assert git(repo, "status", "--porcelain") == ""
    assert (repo / "DECISIONS.md").read_text(encoding="utf-8") == BOTH


def test_two_blocks_appended_at_the_end_conflict(tmp_path):
    x = append(BASE, "## 2026-12-05 — item x\n\n- 2026-12-05: block x.\n")
    y = append(BASE, "## 2026-12-05 — item y\n\n- 2026-12-05: block y.\n")
    repo = repository(tmp_path, BASE, {"x": x, "y": y})
    assert merge(repo, "x") == 0
    assert merge(repo, "y") != 0
    assert conflicted(repo)


def test_a_global_attributes_file_with_merge_union_changes_nothing(tmp_path, monkeypatch):
    planted = tmp_path / "xdg"
    (planted / "git").mkdir(parents=True)
    (planted / "git" / "attributes").write_text("DECISIONS.md merge=union\n", encoding="utf-8")
    monkeypatch.setitem(ENV, "XDG_CONFIG_HOME", str(planted))
    test_two_blocks_appended_at_the_end_conflict(tmp_path)


def global_listing(cwd: pathlib.Path) -> tuple:
    """git's exit code, its line count, and whether it exited 0 listing only the marker; never the lines themselves."""
    r = subprocess.run([*GIT, "config", "--global", "--list"], cwd=cwd, capture_output=True, text=True, env=ENV)
    lines = r.stdout.splitlines()
    return r.returncode, len(lines), r.returncode == 0 and lines == ["kitprobe.marker=1"]


def test_the_helpers_git_has_no_home_even_without_git_config_global(tmp_path, monkeypatch, no_home):
    own = ENV["HOME"] == str(no_home) and ENV["HOME"] != os.environ.get("HOME")
    assert own, "the helpers' HOME is not the fixture's folder; nothing was written"
    planted = no_home / ".gitconfig"
    with open(planted, "x", encoding="utf-8") as fh:  # exclusive creation, in the fixture's folder only
        fh.write("[kitprobe]\n\tmarker = 1\n")
    try:
        monkeypatch.delitem(ENV, "GIT_CONFIG_GLOBAL")  # as a git older than 2.32 ignores it
        code, count, exact = global_listing(tmp_path)
    finally:
        planted.unlink()  # the folder is shared by the module
    assert exact, f"git exit {code}, {count} lines"


def test_a_rewritten_heading_conflicts_with_the_block_above_it(tmp_path):
    rewritten = BASE.replace(f"{H2}\n", f"## 2026-12-06 — {H2[3:]}\n", 1)
    repo = repository(tmp_path, BASE, {"a": fill(BASE, H1, BLOCK_A), "r": rewritten})
    assert merge(repo, "a") == 0
    assert merge(repo, "r") != 0
    assert conflicted(repo)


@pytest.mark.parametrize("base, merges", [(BASE, True), (BASE_OPEN, False)], ids=["closed-end", "open-end"])
def test_a_second_batch_merges_only_behind_a_closed_end(tmp_path, base, merges):
    repo = repository(tmp_path, base, {"fill": fill(base, H3, BLOCK_C), "batch": append(base, BATCH)})
    assert merge(repo, "fill") == 0
    assert (merge(repo, "batch") == 0) is merges
    if merges:
        assert git(repo, "status", "--porcelain") == ""
        text = (repo / "DECISIONS.md").read_text(encoding="utf-8")
        assert f"{H3}\n\n{BLOCK_C}\n\n" in text and text.endswith(BATCH)
    else:
        assert conflicted(repo)


def heading_problems(text: str) -> list:
    """Headings that stand twice, then undated headings that hold a backtick or a single quote."""
    headings = [line for line in text.splitlines() if line.startswith("## ")]
    doubled = [h for h, n in collections.Counter(headings).items() if n > 1]
    return doubled + [h for h in headings if not re.match(r"## \d{4}-\d{2}-\d{2}", h) and ("`" in h or "'" in h)]


@pytest.mark.parametrize("planted", [f"{H1} `x`", f"{H1} 'x'"])
def test_a_backtick_or_a_quote_in_an_undated_heading_is_refused(planted):
    assert heading_problems(BASE.replace(H1, planted, 1)) == [planted]
    assert heading_problems(BASE + f"\n{H2}\n") == [H2]


def test_the_real_file_has_unique_headings_and_no_backtick_or_quote_in_an_undated_one():
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    assert "\n## " in text and heading_problems(text) == []
