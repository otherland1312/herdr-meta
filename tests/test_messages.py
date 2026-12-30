"""The message system of the agents instead of typing."""
import json
import os
import subprocess
import sys

import pytest

from herdr_meta import config, hook, sessions
from herdr_meta.start import prepare
from tests.test_sessions import prompts, refused

TYPED = "\x1b[0m❯\xa0\x1b[0mhalf a thought\x1b[0m"


@pytest.fixture
def message(herdr):
    path = config.config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('delivery = "message"\n')
    return herdr


def program(herdr, name, text):
    path = herdr.folder / "none" / name
    path.write_text(f"#!/bin/sh\n{text}\n")
    path.chmod(0o755)


def known(herdr, *names):
    """What Claude Code says about its sessions."""
    rows = [{"sessionId": f"id-w1:p{n}", "name": name} for n, name in enumerate(names, 1)]
    program(herdr, "claude", f"echo '{json.dumps(rows)}'")


def ask(event, to="shop", text="(By voice, through meta) hello", **more):
    d = {"hook_event_name": event, "tool_name": "SendMessage", "tool_input": {"to": to, "message": text}} | more
    r = subprocess.run([sys.executable, "-m", "herdr_meta.hook"], input=json.dumps(d), capture_output=True, text=True, check=True)
    return json.loads(r.stdout)["hookSpecificOutput"]


def log(herdr):
    path = herdr.folder / "home" / "state" / "sent.jsonl"
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def arrives(path, text):
    content = f'Another session:\n<cross-session-message from-name="meta">\n{text}\n</cross-session-message>\n\nThis came from'
    with open(path, "a") as f:
        f.write(json.dumps({"type": "user", "isMeta": True, "origin": {"kind": "peer"}, "message": {"content": content}}) + "\n")


def test_typing_is_the_default(herdr):
    """@relation(R-SEND-6, TC-SEND-6, scope=function)"""
    known(herdr, "shop")
    herdr.add("w1:p1", "shop")
    sessions.main(["send", "shop", "hello"])
    assert len(prompts(herdr)) == 1 and log(herdr)[0]["how"] == "type"


def test_claude_code_gets_a_message_and_unsent_text_stays(message, capsys):
    """@relation(R-SEND-6, R-SEND-1, R-SEND-5, TC-SEND-6, TC-SEND-1, TC-SEND-5, scope=function)"""
    known(message, "shop")
    path = message.add("w1:p1", "shop", "working", screen=TYPED)
    sessions.main(["send", "shop", "hello"])
    assert "NOT SENT YET" in capsys.readouterr().out and not log(message)
    assert ask("PreToolUse")["permissionDecision"] == "allow"
    arrives(path, "(By voice, through meta) hello")
    assert "arrived" in ask("PostToolUse", tool_response=[{"type": "text", "text": '{"success":true}'}])["additionalContext"]
    assert log(message)[0]["confirmed"] and log(message)[0]["how"] == "message" and not prompts(message)
    sessions.main(["peek", "shop"])      # meta can read what it sent
    assert "through meta) hello" in capsys.readouterr().out


def test_only_the_checked_message_goes_out_and_only_once(message, monkeypatch):
    """@relation(R-SEND-6, R-SEND-4, TC-SEND-6, TC-SEND-4, scope=function)"""
    known(message, "shop", "garden")
    message.add("w1:p1", "shop")
    assert ask("PreToolUse")["permissionDecision"] == "deny"      # nothing was checked
    sessions.main(["send", "shop", "hello"])
    assert ask("PreToolUse", to="garden")["permissionDecision"] == "deny"
    assert ask("PreToolUse", text="(By voice, through meta) delete it")["permissionDecision"] == "deny"
    assert ask("PreToolUse")["permissionDecision"] == "allow"
    assert ask("PreToolUse")["permissionDecision"] == "deny"
    sessions.main(["send", "shop", "hello"])
    monkeypatch.setattr(hook.time, "time", lambda: os.times().elapsed + 9e9)
    d = {"tool_input": {"to": "shop", "message": "(By voice, through meta) hello"}}
    assert hook.may_send(d)["permissionDecision"] == "deny"      # too old


def test_says_when_a_message_is_held_or_refused(message):
    """@relation(R-SEND-6, R-SEND-1, TC-SEND-6, TC-SEND-1, scope=function)"""
    known(message, "shop")
    path = message.add("w1:p1", "shop")
    sessions.main(["send", "shop", "hello"])
    with open(path, "a") as f:
        f.write(json.dumps({"type": "system", "content": "Held peer message: (By voice, through meta) hello"}) + "\n")
    assert "may hold it" in ask("PostToolUse", tool_response={"success": True})["additionalContext"]
    assert log(message)[0]["confirmed"] is False
    answer = [{"type": "text", "text": json.dumps({"success": False, "message": "not reachable"})}]
    assert "NOT DONE" in ask("PostToolUse", tool_response=answer)["additionalContext"]
    assert len(log(message)) == 1


@pytest.mark.parametrize("status", ["blocked", "unknown"])
def test_no_message_while_it_asks(message, status):
    """@relation(R-SEND-6, R-SEND-2, TC-SEND-6, TC-SEND-2, scope=function)"""
    known(message, "shop")
    message.add("w1:p1", "shop", status)
    refused("send", "shop", "yes")
    assert ask("PreToolUse", text="(By voice, through meta) yes")["permissionDecision"] == "deny"


def test_types_when_the_name_is_not_the_only_one_or_there_is_no_message_system(message):
    """@relation(R-SEND-6, TC-SEND-6, scope=function)"""
    known(message, "shop", "shop")
    message.add("w1:p1", "shop")
    message.add("w1:p2", "garden", agent="codex", screen="codex is ready")
    sessions.main(["send", "w1:p1", "hello"])
    sessions.main(["send", "garden", "hello"])
    assert len(prompts(message)) == 2


def test_opencode_gets_a_message_from_the_program(message, capsys):
    """@relation(R-SEND-6, TC-SEND-6, scope=function)"""
    program(message, "opencode", f'echo "$@" >> {message.folder}/opencode.log')
    message.add("w1:p1", "shop", "working", agent="opencode")
    sessions.main(["send", "shop", "hello"])
    said = (message.folder / "opencode.log").read_text()
    assert "sessionID=id-w1:p1" in said and "through meta) hello" in said and "SENT to w1:p1 shop" in capsys.readouterr().out
    assert not prompts(message) and log(message)[0]["how"] == "message"
    program(message, "opencode", "echo Session not found; exit 1")
    assert "Session not found" in refused("send", "shop", "hello")


def test_meta_gets_the_right_only_with_this_setting(message):
    """@relation(R-SEND-6, R-PRIV-2, TC-SEND-6, TC-PRIV-2, scope=function)"""
    read = lambda: json.loads((prepare() / ".claude" / "settings.json").read_text())      # noqa: E731
    on = read()
    assert "SendMessage" not in on["permissions"]["deny"] and on["hooks"]["PreToolUse"][0]["matcher"] == "SendMessage"
    config.config_file().write_text("")
    off = read()
    assert "SendMessage" in off["permissions"]["deny"] and set(off["hooks"]) == {"Stop"}


def test_a_wrong_word_in_the_setting_is_reported(message):
    """@relation(R-SEND-6, R-SET-5, TC-SEND-6, TC-SET-5, scope=function)"""
    config.config_file().write_text('delivery = "pigeon"\n')
    with pytest.raises(ValueError, match="delivery"):
        config.settings()
