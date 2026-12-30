"""The plugin in a real herdr, in a session and a home folder of its own: link it, open the window with the action, see it listen.
The speech model and Claude are not needed. Without the speech recognition F9 opens the setup. Usage: python tests/smoke.py"""
import fcntl
import json
import os
import pty
import select
import struct
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SESSION = f"meta-smoke-{os.getpid()}"


def fake_meta(herdr, folder):
    """A small program in the place of Claude Code, before the first F9. Otherwise F9 starts the real one."""
    program = folder / "claude"      # herdr looks at the name of the process
    program.write_text('#!/bin/sh\necho "began:$1"; printf "❯ "\nwhile read -r line; do echo "got:$line"; printf "❯ "; done\n')
    program.chmod(0o755)
    pane = json.loads(herdr("workspace", "create", "--label", "meta", "--no-focus"))["result"]["root_pane"]["pane_id"]
    herdr("pane", "run", pane, str(program))
    time.sleep(1)
    herdr("pane", "report-agent", "--source", "smoke", "--agent", "claude", "--state", "idle", "--seq", "1", pane)
    herdr("agent", "rename", pane, "meta")
    return pane


def conversation(herdr, press, until, env, pane):
    """Test case TC-TALK-11: a request, a question back, the answer in the same window, a look at meta, and out again.

    @relation(R-TALK-7, R-TALK-11, R-TALK-12, TC-TALK-7, TC-TALK-11, TC-TALK-12, scope=function)
    """

    def state(name, seq):
        herdr("pane", "report-agent", "--source", "smoke", "--agent", "claude", "--state", name, "--seq", str(seq), pane)

    def reply(text):      # through the real hook
        subprocess.run([ROOT / "bin" / "hook"], text=True, check=True, env=env,
                       input=json.dumps({"hook_event_name": "Stop", "last_assistant_message": text}))
    press(b"\x1b[20~")
    until(b"Esc")      # with and without the voice
    press(b"FirstRequest\r")
    time.sleep(2)
    state("working", 2)
    reply("WhichOne?")
    until(b"WhichOne?")
    state("idle", 3)
    press(b"TheShop\r")
    time.sleep(2)
    reply("SentToShop")
    until(b"SentToShop")
    screen = herdr("pane", "read", pane)
    assert "FirstRequest" in screen and "TheShop" in screen, screen
    press(b"\t")
    until(b"window")      # F9: close this window
    press(b"HelloMeta\r")
    until(b"got:HelloMeta")
    press(b"\x1b[20;2~")      # Shift+F9
    time.sleep(1.5)
    assert "meta" in herdr("agent", "get", "meta"), "closing the view has ended the session"
    print("ok    F9 is a conversation: answer back in the window, look at meta, and close it")

    # test case TC-TALK-12: with meta itself in front the words go into its field and are not sent
    front = next(a["pane_id"] for a in json.loads(herdr("agent", "list"))["result"]["agents"] if a.get("name") == "meta")
    herdr("agent", "focus", front)
    time.sleep(1)      # the screen follows a moment later
    press(b"\x1b[20~")
    until(b"Esc")
    press(b"IntoTheField")
    until(b"field")
    press(b"\r")
    time.sleep(1.5)
    screen = herdr("pane", "read", pane, "--source", "visible")
    assert "❯ IntoTheField" in screen and "got:IntoTheField" not in screen, screen
    print("ok    with meta in front the words go into its field")
    herdr("workspace", "close", pane.split(":")[0])


def new_session(herdr, env, tmp):
    """Test case TC-SES-8: a tab in a new space, a program in a new folder, and its first message, once.

    @relation(R-SES-8, TC-SES-8, scope=function)
    """
    def new(*more):
        return subprocess.run([ROOT / "bin" / "meta", "new", tmp / "a garden", "--space", "Garden", "--tab", "roses", *more],
                              text=True, capture_output=True, env=env)
    r = new("--make", "--text", "It's \"new\": $(touch bad)")
    assert "STARTED" in r.stdout, r.stdout + r.stderr
    pane = r.stdout.split()[1].rstrip(":")
    screen = herdr("pane", "read", pane, "--source", "visible")
    assert "began:(Through meta) It's \"new\": $(touch bad)" in screen, screen
    assert [p.name for p in (tmp / "a garden").iterdir()] == [], "the shell has run a part of the message"
    assert "already has a tab" in new().stderr
    print("ok    a new session starts in a new space and folder, with its first message")
    herdr("workspace", "close", pane.split(":")[0])


def through_the_open_ones(herdr, f10):
    """Test case TC-SES-4: five sessions ask something. F10 shows one after another. Two are answered, three are skipped.

    @relation(R-SES-4, TC-SES-4, scope=function)
    """
    panes = {}
    for name in ("one", "two", "three", "four", "five"):
        pane = json.loads(herdr("workspace", "create", "--label", name, "--no-focus"))["result"]["root_pane"]["pane_id"]
        panes[pane] = name
        herdr("pane", "report-agent", "--source", "smoke", "--agent", "claude", "--state", "blocked", "--seq", "1", pane)

    def press(before):
        f10()
        for _ in range(50):
            time.sleep(0.1)
            now = [a["pane_id"] for a in json.loads(herdr("agent", "list"))["result"]["agents"] if a["focused"]]
            if now and now != before:
                return now
        log = herdr("plugin", "log", "list", "--plugin", "herdr-meta")[-1500:]
        raise AssertionError(f"F10 did not go on from {before}: {log}")
    shown, at = [], None
    for i in range(5):
        at = press(at)
        shown += at
        if i < 2:
            herdr("pane", "report-agent", "--source", "smoke", "--agent", "claude", "--state", "working", "--seq", "2", at[0])
    assert sorted(shown) == sorted(panes), shown
    f10()      # the end of the round: nothing moves
    time.sleep(1)
    assert press(at)[0] in shown[2:4], "the next round begins with a skipped one"
    print("ok    F10 goes through five open questions, and the skipped ones come again")


def by_name(herdr, press):
    """Test case TC-SES-6, typed: F8 and a name go to that session.

    @relation(R-SES-6, TC-SES-6, scope=function)
    """
    began = time.time()
    press(b"\x1b[19~")
    time.sleep(1.5)
    press(b"three")
    time.sleep(0.5)
    press(b"\r")
    for _ in range(50):
        time.sleep(0.1)
        front = [w["label"] for w in json.loads(herdr("workspace", "list"))["result"]["workspaces"] if w["focused"]]
        if front == ["three"]:
            print("ok    F8 and a name go to that session")
            return
    raise AssertionError(f"F8 went to {front} after {time.time() - began:.0f} s")


def come_back(herdr, press):
    """Test case TC-SES-7: F7 keeps a session that was seen already, and F10 comes back to it.

    @relation(R-SES-7, TC-SES-7, scope=function)
    """
    panes = {w["label"]: w["active_tab_id"] for w in json.loads(herdr("workspace", "list"))["result"]["workspaces"]}
    agents = json.loads(herdr("agent", "list"))["result"]["agents"]
    for a in agents:      # nobody asks any more
        herdr("pane", "report-agent", "--source", "smoke", "--agent", "claude", "--state", "working", "--seq", "8", a["pane_id"])
    mine, other = (next(a["pane_id"] for a in agents if a["tab_id"] == panes[n]) for n in ("one", "two"))
    herdr("agent", "focus", mine)
    herdr("pane", "report-agent", "--source", "smoke", "--agent", "claude", "--state", "idle", "--seq", "9", mine)
    time.sleep(0.5)
    press(b"\x1b[18~")      # F7
    time.sleep(1)
    herdr("agent", "focus", other)
    time.sleep(0.5)
    press(b"\x1b[21~")
    for _ in range(50):
        time.sleep(0.1)
        if json.loads(herdr("agent", "get", mine))["result"]["agent"]["focused"]:
            print("ok    F7 keeps a session, and F10 comes back to it")
            return
    raise AssertionError(herdr("plugin", "log", "list", "--plugin", "herdr-meta")[-1500:])


def main():
    """@relation(R-SET-1, R-SET-6, R-SHOW-1, TC-SET-1, TC-SET-6, TC-SHOW-1, scope=function)"""
    with tempfile.TemporaryDirectory(prefix="hm-", ignore_cleanup_errors=True) as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "CLAUDE", "XDG_"))} | {
            "HOME": tmp, "XDG_CONFIG_HOME": f"{tmp}/.config", "TERM": "xterm-256color", "SHELL": "/bin/sh",
            "HERDR_META_HOME": f"{tmp}/meta", "PATH": f"{tmp}:{os.environ['PATH']}"}
        conf = Path(tmp, ".config/herdr")
        plugin = conf / "plugins/config/herdr-meta"
        plugin.mkdir(parents=True)
        (conf / "config.toml").write_text('onboarding = false\n[[keys.command]]\nkey = "f9"\ntype = "plugin_action"\n'
                                          'command = "herdr-meta.talk"\n[[keys.command]]\nkey = "f10"\ntype = "plugin_action"\n'
                                          'command = "herdr-meta.next"\n[[keys.command]]\nkey = "f8"\ntype = "plugin_action"\n'
                                          'command = "herdr-meta.go"\n[[keys.command]]\nkey = "f7"\ntype = "plugin_action"\n'
                                          'command = "herdr-meta.later"\n')
        (plugin / "config.toml").write_text('recorder = "while :; do head -c 3200 /dev/zero || exit; sleep 0.1; done"\n'
                                            'speech_model = "/not/there"\n')

        def herdr(*args, check=True):
            r = subprocess.run(["herdr", "--session", SESSION, *args], env=env, capture_output=True, text=True, timeout=30)
            assert not check or r.returncode == 0, f"{args}: {r.stdout}{r.stderr}"
            return r.stdout

        pid, fd = pty.fork()
        if not pid:
            os.execvpe("herdr", ["herdr", "--session", SESSION], env)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 140, 0, 0))
        seen = b""

        def until(text, seconds=20):
            nonlocal seen
            end = time.time() + seconds
            while text not in seen:
                assert time.time() < end, f"{text} did not come:\n{seen[-3000:].decode('utf-8', 'replace')}"
                if select.select([fd], [], [], 0.2)[0]:
                    seen += os.read(fd, 65536)
        def type_(k):
            while select.select([fd], [], [], 0)[0]:      # herdr stops when nobody reads what it draws
                os.read(fd, 65536)
            os.write(fd, k)
        try:
            until(b"spaces")
            herdr("plugin", "link", str(ROOT))
            actions = json.dumps(json.loads(herdr("plugin", "action", "list", "--plugin", "herdr-meta")))
            assert all(f'"{a}"' in actions for a in ("talk", "open", "setup")), actions
            print("ok    herdr accepts the plugin and its actions")
            meta = fake_meta(herdr, Path(tmp))
            seen = b""
            os.write(fd, b"\x1b[20~")      # F9
            if subprocess.run([ROOT / ".venv/bin/python", "-c", "import faster_whisper"], capture_output=True).returncode:
                until(b"voice")      # herdr does not draw spaces
                print("ok    small installation: F9 offers the voice")
                os.write(fd, b"\x03")
            else:
                until(b"Listening")
                print("ok    F9 opens the window and it listens")
                os.write(fd, b"\x1b")
            time.sleep(2)      # until the window is closed, it gets the keys

            def fresh(text):
                nonlocal seen
                seen = b""
                until(text)
            socket = next(conf.rglob("herdr.sock"))
            conversation(herdr, type_, fresh, env | {"HERDR_SOCKET_PATH": str(socket)}, meta)
            new_session(herdr, env | {"HERDR_SOCKET_PATH": str(socket)}, Path(tmp))
            through_the_open_ones(herdr, lambda: os.write(fd, b"\x1b[21~"))
            by_name(herdr, lambda k: os.write(fd, k))
            come_back(herdr, type_)
            seen = b""
            page = Path(tmp, "page.md")
            page.write_text("HelloFromTheFile")      # one word: herdr does not draw spaces
            r = subprocess.run([ROOT / "bin" / "meta", "show", page], capture_output=True, text=True,
                               env=env | {"HERDR_SOCKET_PATH": str(socket)})
            assert "now showing" in r.stdout, r.stdout + r.stderr
            until(b"HelloFromTheFile")
            print("ok    a file is shown over the panes")
        finally:
            herdr("session", "stop", SESSION, check=False)
            os.close(fd)
            os.waitpid(pid, 0)


if __name__ == "__main__":
    sys.exit(main())
