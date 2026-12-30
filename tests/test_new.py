"""New sessions, with a fake herdr."""
import json

import pytest

from herdr_meta import new, sessions
from herdr_meta.config import state_file


@pytest.fixture
def ready(herdr, monkeypatch):
    monkeypatch.setattr(new.time, "sleep", lambda s: None)
    monkeypatch.setattr(new.of("claude").__class__, "installed", lambda self: True)
    monkeypatch.setattr(new.of("codex").__class__, "installed", lambda self: True)
    herdr.state["workspaces"] = [{"workspace_id": "w1", "label": "Ways", "focused": True},
                                 {"workspace_id": "w9", "label": "meta"}]
    herdr.state["tabs"] = [{"tab_id": "w1:t1", "workspace_id": "w1", "label": "shop"}]
    herdr.save()
    (herdr.folder / "chopper").mkdir()
    return herdr


def made(herdr):
    return [c for c in herdr.calls() if c[1:2] in (["create"], ["start"], ["rename"], ["prompt"], ["close"])]


def test_a_tab_in_a_named_space_with_a_first_message(ready, capsys):
    """@relation(R-SES-8, TC-SES-8, scope=function)"""
    folder = ready.folder / "chopper"
    sessions.main(["new", str(folder), "--space", "ways", "--text", "Read BRIEF.md.\nIt's \"new\"; $(ls)"])
    tab, start = made(ready)
    assert tab == ["tab", "create", "--workspace", "w1", "--cwd", str(folder), "--label", "chopper", "--no-focus"]
    assert start[:5] == ["agent", "start", "chopper", "--kind", "claude"]
    assert start[-2:] == ["--", "(By voice, through meta) Read BRIEF.md. It's \"new\"; $(ls)"]
    assert "STARTED w1:p9: the tab chopper in the space Ways" in capsys.readouterr().out
    assert json.loads((state_file("x").parent / "sent.jsonl").read_text())["how"] == "new"


def test_a_new_space_a_new_folder_and_another_agent(ready, capsys):
    """@relation(R-SES-8, TC-SES-8, scope=function)"""
    folder = ready.folder / "a" / "b"
    sessions.main(["new", str(folder), "--space", "Garden", "--tab", "roses", "--agent", "codex", "--text", "Hello", "--make"])
    space, rename, start, prompt = made(ready)
    assert space[:4] == ["workspace", "create", "--label", "Garden"] and rename == ["tab", "rename", "w9:t1", "roses"]
    assert "--" not in start and prompt == ["agent", "prompt", "w9:p1", "(By voice, through meta) Hello"]
    assert folder.is_dir()


def test_without_a_space_it_is_the_one_in_front_and_without_a_text_nothing_is_said(ready):
    """@relation(R-SES-8, TC-SES-8, scope=function)"""
    sessions.main(["new", str(ready.folder / "chopper")])
    tab, start = made(ready)
    assert tab[3] == "w1" and "--" not in start


@pytest.mark.parametrize("args, why", [
    (["/not/there"], "does not exist"),
    (["chopper"], "whole path"),
    (["{}/chopper", "--space", "meta"], "only for meta"),
    (["{}/chopper", "--tab", "Shop"], "already has a tab"),
    (["{}/chopper", "--text", "/clear"], "must not start with"),
    (["{}/chopper", "--agent", "grok"], "not installed"),
])
def test_what_is_not_clear_starts_nothing(ready, args, why, monkeypatch):
    """@relation(R-SES-8, TC-SES-8, scope=function)"""
    if "grok" in args:
        monkeypatch.setattr(new.of("codex").__class__, "installed", lambda self: False)
    with pytest.raises(SystemExit, match=f"NOT DONE.*{why}"):
        sessions.main(["new", *(a.replace("{}", str(ready.folder)) for a in args)])
    assert not made(ready)


def test_a_question_at_the_start_is_for_the_user(ready, capsys):
    """@relation(R-SES-8, R-SEND-2, TC-SES-8, TC-SEND-2, scope=function)"""
    ready.state["start"] = "blocked"
    ready.save()
    sessions.main(["new", str(ready.folder / "chopper"), "--text", "Hello"])
    assert "The user must answer there. The message comes after that by itself." in capsys.readouterr().out
    sessions.main(["new", str(ready.folder / "chopper"), "--tab", "two", "--agent", "codex", "--text", "Hello"])
    assert "NOT in yet" in capsys.readouterr().out
    assert not [c for c in ready.calls() if c[1] == "prompt"]


def test_a_start_that_fails_leaves_no_tab(ready):
    """@relation(R-SES-8, TC-SES-8, scope=function)"""
    ready.state["start"] = "fails"
    ready.save()
    with pytest.raises(SystemExit, match="did not start"):
        sessions.main(["new", str(ready.folder / "chopper")])
    assert made(ready)[-1] == ["pane", "close", "w1:p9"]


def test_two_agents_never_get_the_same_name(ready):
    """@relation(R-SES-8, TC-SES-8, scope=function)"""
    ready.add("w1:p1", "x", name="chopper")
    assert new.free_name("Chopper") == "chopper-2" and new.free_name("meta") == "meta-2" and new.free_name("日本") == "session"
