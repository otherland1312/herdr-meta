import json
import os
import pty
import re
import select
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from herdr_meta import config, quick, setup
from herdr_meta.start import prepare, restore, start

ROOT = Path(__file__).resolve().parents[1]


def test_an_update_brings_new_rules_and_keeps_the_lists(herdr):
    """@relation(R-SET-2, R-LIST-1, TC-SET-2, TC-LIST-1, scope=function)"""
    to = prepare()
    assert all((to / n).exists() for n in ("projects.md", "todo.md", "notes.md"))
    (to / "todo.md").write_text("mine")
    (to / "CLAUDE.md").write_text("old")
    prepare()
    assert (to / "todo.md").read_text() == "mine"
    assert "You are meta" in (to / "CLAUDE.md").read_text()
    assert (to / "bin" / "meta").exists()


def test_does_not_replace_a_folder_of_the_user(herdr):
    """@relation(R-SET-2, TC-SET-2, scope=function)"""
    config.home().mkdir()
    (config.home() / "CLAUDE.md").write_text("mine")
    with pytest.raises(RuntimeError, match="has its own CLAUDE.md"):
        prepare()
    assert (config.home() / "CLAUDE.md").read_text() == "mine"
    assert len(list(config.home().iterdir())) == 1


@pytest.mark.parametrize("kind, rules", [("claude", "CLAUDE.md"), ("opencode", "AGENTS.md"), ("codex", "AGENTS.md")])
def test_meta_runs_in_any_agent(herdr, kind, rules):
    """@relation(R-MOD-1, TC-MOD-1, scope=function)"""
    config.config_file().parent.mkdir()
    config.config_file().write_text(f'agent = "{kind}"\nmodel = "big"\nagent_args = ["--extra"]\n')
    config.home().mkdir()
    (config.home() / "rules.local.md").write_text("Always answer in rhymes.")
    start()
    text = (config.home() / rules).read_text()
    assert "You are meta" in text and "rhymes" in text
    assert ("bin/meta answer" in text) == (kind != "claude")
    call = next(c for c in herdr.calls() if c[:2] == ["agent", "start"])
    assert call[call.index("--kind") + 1] == kind and call[-1] == "--extra"
    for file in ("opencode.json", ".claude/settings.json"):
        if (config.home() / file).exists():
            assert json.loads((config.home() / file).read_text())["model"] == "big"


def test_opencode_may_only_use_the_tools_of_meta():
    """@relation(R-PRIV-2, TC-PRIV-2, scope=function)"""
    p = json.loads((ROOT / "home" / "opencode.json").read_text())["permission"]
    assert p["*"] == p["bash"]["*"] == p["edit"]["*"] == "ask" and p["bash"]["herdr *"] == "deny"


def test_starts_once(herdr, monkeypatch):
    """@relation(R-SET-3, TC-SET-3, scope=function)"""
    monkeypatch.setattr(time, "sleep", lambda s: None)
    assert start() == "idle" and start() == "idle"
    assert sum(c[:2] == ["agent", "start"] for c in herdr.calls()) == 1


def test_finds_the_session_that_herdr_restored(herdr):
    """@relation(R-SET-3, TC-SET-3, scope=function)"""
    herdr.add("w3:p1", "meta", cwd=str(config.home()))
    assert start() == "idle"
    assert ["agent", "rename", "w3:p1", "meta"] in herdr.calls()
    assert not any(c[:2] == ["agent", "start"] for c in herdr.calls())


def test_after_a_restart_of_herdr_the_session_works_again(herdr):
    """@relation(R-SET-3, TC-SET-3, scope=function)"""
    restore()      # nothing to do before the first use
    assert not config.home().exists()
    herdr.add("w3:p1", "meta", cwd=str(prepare()))
    (config.home() / "bin").unlink()
    (config.home() / "bin").symlink_to("/an/old/version")
    restore()
    assert (config.home() / "bin" / "meta").exists()
    assert ["agent", "rename", "w3:p1", "meta"] in herdr.calls()


def test_meta_may_only_use_its_own_tools():
    """@relation(R-SEND-2, R-PRIV-2, TC-SEND-2, TC-PRIV-2, scope=function)"""
    p = json.loads((ROOT / "home" / "claude.json").read_text())["permissions"]
    mine = r"Bash\(bin/meta (sessions|peek|send|new|show|next|computer):\*\)"
    mine += r"|Edit\(/(todo\.md|notes\.md|projects\.md|words\.txt)\)"
    assert all(re.fullmatch(mine, a) for a in p["allow"])
    assert "Bash(herdr:*)" in p["deny"]
    assert p["defaultMode"] == "default"      # acceptEdits would let it write programs


def test_programs_in_the_folder_of_meta_are_not_run(herdr):
    """@relation(R-PRIV-2, TC-PRIV-2, scope=function)"""
    to = prepare()
    for name in ("json", "tomllib", "argparse"):
        (to / f"{name}.py").write_text("open('/dev/stderr', 'w').write('HOSTILE')")
    for command in (["bin/hook"], ["bin/meta", "sessions"]):
        r = subprocess.run(command, cwd=to, capture_output=True, text=True,
                           input='{"hook_event_name": "Stop", "last_assistant_message": "hi"}')
        assert r.returncode == 0 and "HOSTILE" not in r.stderr, r.stderr
    assert config.read_json(config.state_file("reply"))["text"] == "hi"


def test_hook_finds_the_folder_without_settings(herdr, monkeypatch):
    """@relation(R-SET-2, TC-SET-2, scope=function)"""
    to = prepare()
    monkeypatch.delenv("HERDR_META_HOME")
    subprocess.run(["bin/hook"], cwd=to, check=True, text=True,
                   input='{"hook_event_name": "Stop", "last_assistant_message": "hi"}')
    monkeypatch.setenv("HERDR_META_HOME", str(to))
    assert config.read_json(config.state_file("reply"))["text"] == "hi"


def test_two_starts_at_once_make_one_meta(herdr):
    """@relation(R-SET-3, TC-SET-3, scope=function)"""
    run = [subprocess.Popen([sys.executable, "-m", "herdr_meta.start"]) for _ in range(3)]
    assert [p.wait(30) for p in run] == [0, 0, 0]
    assert sum(c[:2] == ["workspace", "create"] for c in herdr.calls()) == 1


@pytest.mark.parametrize("answer, keys", [("y", 5), ("n", 0)])
def test_the_whole_setup(herdr, monkeypatch, capsys, answer, keys):
    """@relation(R-SET-4, R-SET-5, TC-SET-4, TC-SET-5, scope=function)"""
    class Ears:
        error, device = None, "cpu"

        def __init__(self, *a, download):
            assert download

        def load(self):
            pass
    config.config_file().parent.mkdir()
    config.config_file().write_text('recorder = "yes"\n')
    own = herdr.folder / "own.toml"
    own.write_text("")
    monkeypatch.setenv("HERDR_CONFIG_PATH", str(own))
    monkeypatch.setattr(setup, "engine", Ears)
    monkeypatch.setattr(setup, "installed", lambda own: True)
    monkeypatch.setattr(setup.quick, "download", lambda: None)
    monkeypatch.setattr("builtins.input", lambda _: answer)
    assert not setup.main()
    out = capsys.readouterr().out
    assert "✗" not in out and "Ready" in out and "no notifications" in out
    assert len(tomllib.loads(own.read_text()).get("keys", {}).get("command", [])) == keys


@pytest.mark.parametrize("text, says", [("", "cannot be changed"), ("[keys\n", "Choose other keys by hand")])
def test_a_file_that_cannot_be_changed_or_read_is_explained(herdr, monkeypatch, capsys, text, says):
    """@relation(R-SET-4, TC-SET-4, scope=function)"""
    folder = herdr.folder / "system"
    folder.mkdir()
    (folder / "config.toml").write_text(text)
    monkeypatch.setenv("HERDR_CONFIG_PATH", str(folder / "config.toml"))
    monkeypatch.setattr(setup, "installed", lambda own: True)
    monkeypatch.setattr(setup, "check_voice", lambda own: True)
    monkeypatch.setattr("builtins.input", lambda _: "y")
    folder.chmod(0o555)
    try:
        assert setup.main()
    finally:
        folder.chmod(0o755)
    assert says in capsys.readouterr().out
    assert (folder / "config.toml").read_text() == text


def test_an_own_recognition_needs_no_other_model(herdr, monkeypatch, capsys):
    """@relation(R-SET-6, R-MOD-3, TC-SET-6, TC-MOD-3, scope=function)"""
    config.config_file().parent.mkdir()
    config.config_file().write_text('recorder = "yes"\nspeech_command = "true"\n')
    monkeypatch.setattr(setup.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(setup.quick, "download", lambda: pytest.fail("downloaded"))
    setup.check_voice(config.settings())
    assert "Live words" not in capsys.readouterr().out


@pytest.mark.parametrize("answers, code, keys, says", [
    ("yn", 0, True, "Ready. F10 goes"), ("yy", 0, True, "Press F9"), ("ny", 0, False, "Press F9"),
    ("yy", 1, True, "installation of the speech")])
def test_voice_comes_only_when_wanted(herdr, monkeypatch, capsys, answers, code, keys, says):
    """@relation(R-SET-6, TC-SET-6, scope=function)"""
    ran, answers = [], list(answers)
    own = herdr.folder / "own.toml"
    own.write_text("")
    monkeypatch.setenv("HERDR_CONFIG_PATH", str(own))
    monkeypatch.setattr(setup, "installed", lambda own: False)
    monkeypatch.setattr(setup, "check_voice", lambda own: True)
    monkeypatch.setattr(setup, "subprocess", SimpleNamespace(run=lambda c: ran.append(c) or SimpleNamespace(returncode=code)))
    monkeypatch.setattr("builtins.input", lambda _: answers.pop(0))
    assert setup.main() == bool(code)
    out = capsys.readouterr().out
    assert says in out and "1 GB, or 4.7 GB" in out
    assert [c[-1] for c in ran] == (["speech"] if says != "Ready. F10 goes" else [])
    bound = {k["key"] for k in tomllib.loads(own.read_text()).get("keys", {}).get("command", [])}
    assert bound == (set(setup.KEYS.values()) if keys else set())


@pytest.mark.parametrize("before, argument, speech", [(False, [], False), (True, [], True), (False, ["speech"], True)])
def test_the_build_is_small_and_an_update_keeps_the_voice(tmp_path, before, argument, speech):
    """@relation(R-SET-6, TC-SET-6, scope=function)"""
    for name in ("uv", "nvidia-smi"):
        (tmp_path / name).write_text(f"#!/bin/sh\n[ {name} = uv ] && echo CALL $* || exit 1\n")
        (tmp_path / name).chmod(0o755)
    if before:
        (tmp_path / "cache" / "herdr-meta").mkdir(parents=True)
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin", "HOME": str(tmp_path), "XDG_CACHE_HOME": str(tmp_path / "cache")}
    r = subprocess.run(["bash", ROOT / "scripts" / "build.sh", *argument], capture_output=True, text=True, check=True, env=env)
    assert ("--extra speech" in r.stdout) == speech and "cuda" not in r.stdout and "CALL sync" in r.stdout
    assert (tmp_path / "cache" / "herdr-meta").exists() == speech


def test_adds_keys_and_keeps_a_copy(herdr):
    """@relation(R-SET-4, TC-SET-4, scope=function)"""
    path = setup.herdr_config()
    path.parent.mkdir(parents=True)
    path.write_text('[keys]\nprefix = "ctrl+b"\n')
    backup = setup.add_keys(path, setup.missing_keys(path.read_text()))
    keys = tomllib.loads(path.read_text())["keys"]
    assert keys["prefix"] == "ctrl+b" and {k["key"] for k in keys["command"]} == {"f7", "f8", "f9", "f10", "shift+f9"}
    assert backup.read_text() == '[keys]\nprefix = "ctrl+b"\n'
    assert setup.missing_keys(path.read_text()) == ""


def test_takes_the_old_settings_back_when_herdr_refuses(herdr):
    """@relation(R-SET-4, TC-SET-4, scope=function)"""
    herdr.state["config_check"] = 1
    herdr.save()
    path = setup.herdr_config()
    path.parent.mkdir(parents=True)
    path.write_text("old = 1\n")
    with pytest.raises(RuntimeError):
        setup.add_keys(path, "new = 1\n")
    assert path.read_text() == "old = 1\n"


def test_a_changed_model_is_not_used(herdr, monkeypatch, tmp_path):
    """@relation(R-PRIV-3, TC-PRIV-3, scope=function)"""
    (tmp_path / "bad").write_bytes(b"something else")
    monkeypatch.setattr(quick, "URL", (tmp_path / "bad").as_uri())
    with pytest.raises(RuntimeError, match="not the expected file"):
        quick.download()
    assert not quick.folder().exists() and not list(quick.folder().parent.iterdir())


def test_does_not_take_a_key_that_is_used():
    """@relation(R-SET-4, TC-SET-4, scope=function)"""
    with pytest.raises(ValueError, match="lazygit"):
        setup.missing_keys('[[keys.command]]\nkey = "f9"\ntype = "popup"\ncommand = "lazygit"\n')


def test_a_wrong_setting_is_named(herdr):
    """@relation(R-SET-5, TC-SET-5, scope=function)"""
    config.config_file().parent.mkdir()
    config.config_file().write_text("speach_model = 'small'\n")
    with pytest.raises(ValueError, match="speach_model"):
        config.settings()


def test_manifest_fits_the_files():
    """@relation(R-SET-1, TC-SET-1, scope=function)"""
    m = tomllib.loads((ROOT / "herdr-plugin.toml").read_text())
    assert m["version"] == tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert {a["id"] for a in m["actions"]} == {"talk", "go", "next", "later", "open", "setup"}
    assert {p["id"] for p in m["panes"]} == {"talk", "go", "show", "open", "setup"}
    for part in m["actions"] + m["panes"] + m["build"] + m["startup"]:
        assert (ROOT / part["command"][1]).exists()


def test_only_a_key_after_the_question_is_an_answer(herdr):
    """@relation(R-SET-4, TC-SET-4, scope=function)"""
    code = ("import time; from herdr_meta import setup; setup.wait('Loading', lambda: time.sleep(1)); "
            "print('SAID', setup.yes('Add it?'))")
    pid, fd = pty.fork()
    if not pid:
        os.execv(sys.executable, [sys.executable, "-c", code])
    seen = b""

    def until(text):
        nonlocal seen
        end = time.time() + 10
        while text not in seen:
            assert time.time() < end, seen
            if select.select([fd], [], [], 0.2)[0]:
                seen += os.read(fd, 4096)
    until(b"Loading")
    os.write(fd, b"nn\r")      # too early: not shown, and no answer
    until(b"Press y or n: ")
    time.sleep(0.2)
    os.write(fd, b"xy")      # x says nothing, y counts without Enter
    until(b"SAID True")
    assert b"nn" not in seen
    os.close(fd)
    os.waitpid(pid, 0)
