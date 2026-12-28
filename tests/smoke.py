"""The plugin in a real herdr, in a session and a home folder of its own: link it, open the window with the action, see it listen.
The speech model and Claude are not needed. Usage: python tests/smoke.py"""
# Requirements: R-SET-1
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


def main():
    with tempfile.TemporaryDirectory(prefix="hm-", ignore_cleanup_errors=True) as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "CLAUDE", "XDG_"))} | {
            "HOME": tmp, "XDG_CONFIG_HOME": f"{tmp}/.config", "TERM": "xterm-256color", "SHELL": "/bin/sh"}
        conf = Path(tmp, ".config/herdr")
        plugin = conf / "plugins/config/herdr-meta"
        plugin.mkdir(parents=True)
        (conf / "config.toml").write_text('onboarding = false\n[[keys.command]]\nkey = "f9"\ntype = "plugin_action"\n'
                                          'command = "herdr-meta.talk"\n')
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
            until(b"Listening")
            print("ok    F9 opens the window and it listens")
        finally:
            herdr("session", "stop", SESSION, check=False)
            os.close(fd)
            os.waitpid(pid, 0)


if __name__ == "__main__":
    sys.exit(main())
