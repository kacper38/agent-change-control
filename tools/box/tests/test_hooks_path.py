"""Item #85: prepare sets core.hooksPath on the box's work clone, inside a container, when it has the hook."""
import subprocess

import pytest


class _Feed:
    """The token feed of step 2.1c, faked: no token is minted here."""

    def __init__(self, *args, **kwargs):
        self.path, self.log_path = "token", "token.log"

    def start(self):
        pass

    def stop(self):
        pass


def fake_prepare(box, monkeypatch, tmp_path, code=0):
    """Every step of prepare faked but the hooksPath step; returns the argv lists given to subprocess.run."""
    (tmp_path / "boxes" / "b1" / "clone" / ".git").mkdir(parents=True)
    judge = tmp_path / "judge"
    judge.mkdir()
    for name, value in (("read_pins", lambda: {}), ("probe_gate", lambda pins: None),
                        ("box_root", lambda: str(tmp_path)), ("git", lambda *a, **k: "https://github.com/o/r.git"),
                        ("token_env", lambda: {}), ("clean_image", lambda: "agent-box:abc"),
                        ("app_token", lambda: None), ("bot_identity", lambda mod: ("a[bot]", "1+a[bot]@x")),
                        ("app_minter", lambda mod: None), ("app_revoker", lambda mod: None),
                        ("TokenFeed", _Feed),
                        ("take_judge", lambda root: ("d" * 40, str(judge))),
                        ("judge_program", lambda image, root, sha, j: str(tmp_path / "judge-bin" / sha)),
                        ("managed_settings", lambda j: {}),
                        ("check_mounts", lambda m: None), ("clone_facts", lambda i, c: {"boundary": "own"})):
        monkeypatch.setattr(box, name, value)
    seen = []

    def fake_run(argv, **kw):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, code, "", "")

    monkeypatch.setattr(box.subprocess, "run", fake_run)
    return seen


def test_prepare_sets_hooks_path_inside_the_container(box, monkeypatch, tmp_path):
    seen = fake_prepare(box, monkeypatch, tmp_path)
    box.prepare("b1", "b1")
    (argv,) = seen
    assert argv[:2] == ["docker", "run"] and "agent-box:abc" in argv
    assert f"type=bind,src={tmp_path}/boxes/b1/clone,dst=/work" in argv
    assert argv[argv.index("--network") + 1] == "none" and argv[argv.index("--entrypoint") + 1] == "sh"
    assert argv[argv.index("--user") + 1] == "1000:1000"
    assert argv[argv.index("--security-opt") + 1] == "no-new-privileges"
    assert not any(token in a for a in argv for token in box.TOKEN_ENV.values())  # no token, no firewall fetch
    script = argv[-1]
    assert "[ -f /work/.githooks/commit-msg ]" in script and "git -C /work config core.hooksPath .githooks" in script


def test_prepare_names_the_box_when_the_step_fails(box, monkeypatch, tmp_path):
    fake_prepare(box, monkeypatch, tmp_path, code=3)
    with pytest.raises(box.BoxError, match="box b1.*exit 3"):
        box.prepare("b1", "b1")


@pytest.mark.parametrize("hook, expected", [(True, ".githooks\n"), (False, "")])
def test_the_step_sets_hooks_path_only_when_the_clone_has_the_hook(box, monkeypatch, tmp_path, hook, expected):
    seen = fake_prepare(box, monkeypatch, tmp_path / "root")
    box.prepare("b1", "b1")
    monkeypatch.undo()
    clone = tmp_path / "clone"
    subprocess.run(["git", "init", "-q", str(clone)], check=True)
    if hook:
        (clone / ".githooks").mkdir()
        (clone / ".githooks" / "commit-msg").write_text("#!/bin/sh\n", encoding="utf-8")
    subprocess.run(["sh", "-c", seen[0][-1].replace("/work", str(clone))], check=True)
    got = subprocess.run(["git", "-C", str(clone), "config", "--local", "--get", "core.hooksPath"], capture_output=True,
                         text=True)
    assert got.stdout == expected


def test_prepare_builds_the_judges_program_before_any_token_and_mounts_it(box, monkeypatch, tmp_path):
    """Item #139: after the image and the judge, before the feed mints a token; a failed build starts nothing."""
    fake_prepare(box, monkeypatch, tmp_path)
    judge = tmp_path / "judge" / ("d" * 40)  # where take_judge puts it: <root>/judge/<SHA>
    monkeypatch.setattr(box, "take_judge", lambda root: ("d" * 40, str(judge)))
    calls = []
    monkeypatch.setattr(box, "judge_program", lambda image, root, sha, judge: calls.append((image, root, sha, judge))
                        or str(tmp_path / "judge-bin" / sha))
    mounts = box.prepare("b1", "b1")[2]
    assert calls == [("agent-box:abc", str(tmp_path), "d" * 40, str(judge))]
    assert mounts[-1] == (str(tmp_path / "judge-bin" / ("d" * 40)), "/judge-bin", True)

    def fail(*args):
        raise box.BoxError("the judge's program")

    monkeypatch.setattr(box, "judge_program", fail)
    monkeypatch.setattr(box, "TokenFeed", lambda *a, **k: pytest.fail("a token was minted"))
    with pytest.raises(box.BoxError, match="the judge's program"):
        box.prepare("b1", "b1")


def test_prepare_mounts_the_folder_judge_program_returned(box, monkeypatch, tmp_path):
    """Review 1 of #152: the sixth mount is the folder judge_program returned and checked, not one worked out again."""
    fake_prepare(box, monkeypatch, tmp_path)
    elsewhere = str(tmp_path / "elsewhere" / "program")
    monkeypatch.setattr(box, "judge_program", lambda image, root, sha, judge: elsewhere)
    mounts = box.prepare("b1", "b1")[2]
    assert len(mounts) == 6 and mounts[-1] == (elsewhere, "/judge-bin", True)
    assert not [src for src, _, _ in mounts if "judge-bin" in src]
