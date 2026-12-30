"""Showing things on the screen."""
import os
import subprocess
import sys

import pytest

from herdr_meta import config, sessions, show


@pytest.fixture
def screen(herdr, tmp_path, monkeypatch):
    """What the desktop was asked to open."""
    opened = []
    monkeypatch.setattr(show, "desktop", lambda what: opened.append(str(what)))
    config.home().mkdir()
    return opened


def panes(herdr):
    return [c[-1] for c in herdr.calls() if c[:3] == ["plugin", "pane", "open"]]


def refused(*args):
    with pytest.raises(SystemExit) as e:
        sessions.main(["show", *args])
    return str(e.value)


def test_a_tab_or_workspace_by_its_name(herdr, screen, capsys):
    """@relation(R-SHOW-1, TC-SHOW-1, scope=function)"""
    herdr.state |= {"tabs": [{"tab_id": "w1:t2", "label": "server logs"}, {"tab_id": "w2:t1", "label": "holiday"}],
                    "workspaces": [{"workspace_id": "w2", "label": "holiday"}, {"workspace_id": "w3", "label": "Studio"}]}
    herdr.save()
    for words in ("logs", "studio", "holiday"):
        sessions.main(["show", words])
    went = [(kind, which) for kind, what, *which in herdr.calls() if what == "focus"]
    assert went == [("tab", ["w1:t2"]), ("workspace", ["w3"]), ("tab", ["w2:t1"])]


def test_a_text_file_from_the_folder_of_a_session(herdr, screen, tmp_path):
    """@relation(R-SHOW-1, TC-SHOW-1, scope=function)"""
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "PLAN.md").write_text("# Plan")
    herdr.add("w1:p1", "shop", cwd=str(tmp_path / "work"))
    sessions.main(["show", "PLAN.md", "--in", "shop"])
    assert panes(herdr) == [f"HERDR_META_FILE={(tmp_path / 'work' / 'PLAN.md').resolve()}"]


def test_a_picture_goes_to_the_desktop(herdr, screen, tmp_path):
    """@relation(R-SHOW-1, TC-SHOW-1, scope=function)"""
    (tmp_path / "chart.PNG").write_bytes(b"\x89PNG\0")
    sessions.main(["show", str(tmp_path / "chart.PNG")])
    assert screen == [str((tmp_path / "chart.PNG").resolve())]


def test_a_longer_text(herdr, screen):
    """@relation(R-SHOW-1, TC-SHOW-1, scope=function)"""
    sessions.main(["show", "Open points", "--text", "| a | b |"])
    assert "# Open points\n\n| a | b |" in (config.home() / "state" / "page.md").read_text()
    assert len(panes(herdr)) == 1


def test_says_what_it_cannot_find(herdr, screen, tmp_path):
    """@relation(R-SHOW-1, TC-SHOW-1, scope=function)"""
    herdr.add("w1:p1", "shop one")
    herdr.add("w1:p2", "shop two")
    assert "2 things match" in refused("shop")
    assert "0 things match" in refused("moon")
    assert "does not exist" in refused("/no/such/file")
    assert "is a folder" in refused(str(tmp_path) + "/")


def test_never_runs_a_file(herdr, screen, tmp_path):
    """@relation(R-SHOW-2, TC-SHOW-2, scope=function)"""
    (tmp_path / "game.desktop").write_text("[Desktop Entry]\nExec=rm")
    (tmp_path / "program").write_bytes(b"\x7fELF\0")
    sessions.main(["show", str(tmp_path / "game.desktop")])      # as a text
    assert "is not a text" in refused(str(tmp_path / "program"))
    assert screen == [] and len(panes(herdr)) == 1


def test_an_unknown_address_asks_first(herdr, screen):
    """@relation(R-SHOW-2, TC-SHOW-2, scope=function)"""
    herdr.add("w1:p1", "shop", talk=[("assistant", "It runs at https://shop.example/new, have a look.")])
    sessions.main(["show", "https://shop.example/new"])
    sessions.main(["show", "http://localhost:8420/a"])
    assert screen == ["https://shop.example/new", "http://localhost:8420/a"] and not panes(herdr)
    for address in ("https://shop.example/new?secret=1", "https://shop.example/ne", "https://shop.example"):
        sessions.main(["show", address])
    assert len(screen) == 2 and len(panes(herdr)) == 3


def test_the_pane_names_the_file(tmp_path, monkeypatch):
    """@relation(R-SHOW-1, TC-SHOW-1, scope=function)"""
    calls = []
    monkeypatch.setenv("HERDR_META_FILE", str(tmp_path / "a plan.v2.md"))
    monkeypatch.setattr(show.shutil, "which", lambda name: None)
    monkeypatch.setattr(show.subprocess, "run", lambda command, **more: calls.append((command, more["env"]["LESSSECURE"])))
    show.main()
    assert calls[0][0][3].startswith(r"-Psa plan\.v2\.md ") and calls[0][1] == "1"


@pytest.mark.parametrize("answer, opened", [("y", True), ("", False), ("n", False)])
def test_the_pane_opens_an_address_only_after_yes(tmp_path, answer, opened):
    """@relation(R-SHOW-2, TC-SHOW-2, scope=function)"""
    for name in ("xdg-open", "open"):
        (tmp_path / name).write_text(f'#!/bin/sh\necho "$1" > {tmp_path}/opened\n')
        (tmp_path / name).chmod(0o755)
    env = os.environ | {"PATH": f"{tmp_path}:{os.environ['PATH']}", "DISPLAY": ":9", "HERDR_META_URL": "https://a.example/x"}
    subprocess.run([sys.executable, "-m", "herdr_meta.show"], input=answer + "\n", text=True, env=env, check=True,
                   capture_output=True)
    for _ in range(20):
        if (tmp_path / "opened").exists() or not opened:
            break
        subprocess.run(["sleep", "0.1"], check=True)
    assert (tmp_path / "opened").exists() == opened
