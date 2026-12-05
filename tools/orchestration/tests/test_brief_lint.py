"""brief_lint.py (plan step 1.3): a brief names every field once, none empty, the done evidence as a command."""
from __future__ import annotations

import importlib.util
import pathlib

import pytest

HERE = pathlib.Path(__file__).resolve().parent
FIELDS = ["Goal", "Decisions not to reopen", "Scope", "Writable paths", "Decision block", "Forbidden paths",
          "Forbidden actions", "What to ignore", "Done evidence", "Output format", "Report fields", "Size limit"]
DEFAULTS = {"Done evidence": "`pytest -q` exits 0", "Size limit": "At most 3 files.",
            "Decision block": "Heading: `## item #12 — the report command prints JSON`"}
NO_HEADING = ('field "Decision block" names no heading (a line "Heading: `## ...`" or "Batch heading: `## ...`", '
              'no single quote) and does not say "No block: <why>"')
TWO_LINES = 'field "Decision block" holds more than one "Heading:", "Batch heading:" or "No block:" line'


@pytest.fixture(scope="module")
def bl():
    spec = importlib.util.spec_from_file_location("brief_lint", HERE.parent / "brief_lint.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def brief(**bodies):
    parts = ["# Brief: example packet\n"]
    for f in FIELDS:
        body = bodies.get(f, DEFAULTS.get(f, f"Text for {f}."))
        if body is not None:
            parts.append(f"## {f}\n\n{body}\n")
    return "\n".join(parts)


def lint(bl, tmp_path, text):
    p = tmp_path / "brief.md"
    p.write_text(text)
    return bl.lint(text), p


def test_a_full_brief_passes(bl, tmp_path, capsys):
    problems, p = lint(bl, tmp_path, brief() + "\n### a sub-heading\n\n## Notes\n\nfree text\n")
    assert problems == []
    assert bl.main([str(p)]) == 0
    assert capsys.readouterr().out == f"brief_lint: {p}: ok\n"


@pytest.mark.parametrize("body", ["", "   \n\n", "<!-- what goes here -->", "<!-- a\nmulti-line comment -->\n"])
def test_an_empty_field_fails(bl, tmp_path, body, capsys):
    problems, p = lint(bl, tmp_path, brief(Scope=body))
    assert problems == ['field "Scope" is empty']
    assert bl.main([str(p)]) == 1
    assert capsys.readouterr().out == f'brief_lint: {p}: field "Scope" is empty\n'


def test_missing_and_doubled_fields_fail(bl, tmp_path):
    problems, _ = lint(bl, tmp_path, brief(Goal=None) + "\n## Scope\n\nagain\n")
    assert len(problems) == 2 and any("Goal" in p for p in problems) and any("Scope" in p for p in problems)


def test_done_evidence_needs_a_command(bl, tmp_path):
    problems, _ = lint(bl, tmp_path, brief(**{"Done evidence": "the tests pass"}))
    assert len(problems) == 1 and "Done evidence" in problems[0]
    assert lint(bl, tmp_path, brief(**{"Done evidence": "```\npytest -q\n```\nexits 0"}))[0] == []
    assert len(lint(bl, tmp_path, brief(**{"Done evidence": "<!-- `pytest` -->the tests pass"}))[0]) == 1


def test_size_limit_needs_a_number(bl, tmp_path):
    problems, _ = lint(bl, tmp_path, brief(**{"Size limit": "small"}))
    assert len(problems) == 1 and "Size limit" in problems[0]


@pytest.mark.parametrize("body", [
    "Heading: `## item #12 — the report command prints JSON`",
    "Heading: `## plan rev 4, row 4.2 — the host profile`\n\nIts heading comes with this packet's batch.",
    "No block: the packet is read-only.",
    "<!-- the heading -->\nNo block: the host writes the block.",
    "Batch heading: `## item #142 — two open pull requests no longer collide`",
])
def test_the_decision_block_passes_in_either_form(bl, tmp_path, body):
    assert lint(bl, tmp_path, brief(**{"Decision block": body}))[0] == []


@pytest.mark.parametrize("body", [
    "We write one block in DECISIONS.md.",
    "Heading: ## item #12 — the report command prints JSON",
    "Heading: `item #12 — the report command prints JSON`",
    "Heading: `## item #12 — the report's JSON`",
    "Batch heading: `## item #142 — the batch's heading`",
    "Batch heading: `## item #142 `x` heading`",
    "Heading: `## item #12` and its block",
    "The heading: `## item #12 — the report command prints JSON`",
    "No block:",
    "No block:   ",
    "<!-- Heading: `## item #12 — the report command prints JSON` -->\nThe block goes under it.",
    "<!--\nNo block: read-only.\n-->\nThe block goes under it.",
])
def test_a_decision_block_without_a_heading_fails(bl, tmp_path, body):
    assert lint(bl, tmp_path, brief(**{"Decision block": body}))[0] == [NO_HEADING]


@pytest.mark.parametrize("body", [
    "Heading: `## item #12 — the report command prints JSON`\nNo block: the host writes it.",
    "Heading: `## item #12 — the report command prints JSON`\n\nHeading: `## item #13 — a second heading`",
    "Heading: `## item #12 — the report command prints JSON`\nBatch heading: `## item #142 — the batch`",
])
def test_a_decision_block_with_two_lines_fails(bl, tmp_path, body):
    assert lint(bl, tmp_path, brief(**{"Decision block": body}))[0] == [TWO_LINES]


def test_main_prints_the_decision_block_message(bl, tmp_path, capsys):
    _, p = lint(bl, tmp_path, brief(**{"Decision block": "a block in DECISIONS.md"}))
    assert bl.main([str(p)]) == 1
    assert capsys.readouterr().out == f"brief_lint: {p}: {NO_HEADING}\n"


def test_an_empty_decision_block_keeps_the_empty_message(bl, tmp_path):
    assert lint(bl, tmp_path, brief(**{"Decision block": "<!-- Heading: `## x` -->"}))[0] == [
        'field "Decision block" is empty']


def test_unreadable_file_and_usage(bl, tmp_path, capsys):
    assert bl.main([str(tmp_path / "none.md")]) == 1
    assert "none.md" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        bl.main([])
    assert exc.value.code == 2
