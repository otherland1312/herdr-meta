"""The plugin in a real herdr, in a session and a home folder of its own: link it, open the window with the action, see it listen.
The speech model and Claude are not needed. Without the speech recognition F9 opens the setup. Usage: python tests/smoke.py"""
# Requirements: R-SET-1, R-SET-6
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
SESSION = "meta-smoke"


def through_the_open_ones(herdr, f10):
    """Test case TC-SES-4: five sessions ask something. F10 shows one after another. Two are answered, three are skipped."""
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
    """Test case TC-SES-6, typed: F8 and a name go to that session."""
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


def main():
    with tempfile.TemporaryDirectory(prefix="hm-", ignore_cleanup_errors=True) as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "CLAUDE", "XDG_"))} | {
            "HOME": tmp, "XDG_CONFIG_HOME": f"{tmp}/.config", "TERM": "xterm-256color", "SHELL": "/bin/sh"}
        conf = Path(tmp, ".config/herdr")
        plugin = conf / "plugins/config/herdr-meta"
        plugin.mkdir(parents=True)
        (conf / "config.toml").write_text('onboarding = false\n[[keys.command]]\nkey = "f9"\ntype = "plugin_action"\n'
                                          'command = "herdr-meta.talk"\n[[keys.command]]\nkey = "f10"\ntype = "plugin_action"\n'
                                          'command = "herdr-meta.next"\n[[keys.command]]\nkey = "f8"\ntype = "plugin_action"\n'
                                          'command = "herdr-meta.go"\n')
        (plugin / "config.toml").write_text('recorder = "while :; do head -c 3200 /dev/zero; sleep 0.1; done"\n'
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
        try:
            until(b"spaces")
            herdr("plugin", "link", str(ROOT))
            actions = json.dumps(json.loads(herdr("plugin", "action", "list", "--plugin", "herdr-meta")))
            assert all(f'"{a}"' in actions for a in ("talk", "open", "setup")), actions
            print("ok    herdr accepts the plugin and its actions")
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
            through_the_open_ones(herdr, lambda: os.write(fd, b"\x1b[21~"))
            by_name(herdr, lambda k: os.write(fd, k))
            seen = b""
            page = Path(tmp, "page.md")
            page.write_text("HelloFromTheFile")      # one word: herdr does not draw spaces
            socket = next(conf.rglob("herdr.sock"))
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
