"""Makes docs/img/demo.gif and docs/img/go.gif. herdr, the window and the speech recognition are real. The sessions, their texts and the answers of
meta are invented. The voice comes from espeak-ng, or from a folder with 0.wav to 3.wav. While meta works, the recording runs faster:
the real times are printed, and the text below the picture says that they are shortened.
Usage: .venv/bin/python demo/record.py talk|go OUT.cast [FOLDER], then: agg OUT.cast demo.gif"""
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
COLS, ROWS, SESSION = 116, 32, f"meta-demo-{os.getpid()}"
PY = f"{ROOT}/.venv/bin/python"
PANES = {
    "shop": ("idle", "\x1b[1m> make the prices bigger on a phone\x1b[0m", "● Done. Prices are 20 % larger below 480 pixels, and the tests pass."),
    "garden": ("blocked", "● May I delete the old photos (2 GB)?"),
    "thesis": ("done", "● Chapter 3 is finished. Shall I start with chapter 4?"),
    "game": ("working", "✻ Building the second level…"),
    "meta": ("idle", "● Ready."),
}
SAY = ["The articles in the shop should have a dark mode.", "", "thesis", "go to garden"]      # "" is silence
BAR = "\x1b[48;2;24;24;37m"      # the colour of the bar with the tabs, where the pressed key is shown


def faster(events, waits, seconds=1.5):
    """Each wait lasts at most so many seconds."""
    def at(t):
        return t - sum(max(0, b - a - seconds) * min(1, max(0, t - a) / (b - a)) for a, b in waits)
    return [[round(at(t), 3), kind, data] for t, kind, data in events]


def main(scene, out, voice=None):
    with tempfile.TemporaryDirectory(prefix="hm-") as tmp:
        cache = os.environ.get("HF_HOME") or str(Path("~/.cache/huggingface").expanduser())
        env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "CLAUDE", "XDG_"))} | {
            "HOME": tmp, "TERM": "xterm-256color", "COLORTERM": "truecolor", "SHELL": "/bin/sh", "PS1": "$ ", "HF_HOME": cache,
            "XDG_CACHE_HOME": str(Path("~/.cache").expanduser()),
            "PYTHONPATH": str(ROOT), "HERDR_META_HOME": f"{tmp}/meta"}
        conf = Path(tmp, ".config/herdr")
        (conf / "plugins/config/herdr-meta").mkdir(parents=True)
        Path(tmp, "meta/state").mkdir(parents=True)
        Path(tmp, "claude").symlink_to(Path(PY).resolve())      # herdr gives a message only to a program with this name
        for i, text in enumerate(SAY):
            if not text:
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "1",
                                f"{tmp}/{i}.wav"], check=True)
            elif voice:
                Path(tmp, f"{i}.wav").write_bytes(Path(voice, f"{i}.wav").read_bytes())
            else:
                subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", f"{tmp}/{i}.wav", text], check=True)
        (conf / "plugins/config/herdr-meta/config.toml").write_text(
            f'recorder = "sleep 0.8; ffmpeg -v error -re -i $(cat {tmp}/now) -ar 16000 -ac 1 -f s16le -; while :; do head -c 3200 /dev/zero || exit; sleep 0.1; done"\nlanguage = "en"\n')
        (conf / "config.toml").write_text('onboarding = false\n[ui]\nagent_panel_sort = "priority"\n[[keys.command]]\nkey = "f9"\n'
                                          'type = "plugin_action"\ncommand = "herdr-meta.talk"\n[[keys.command]]\nkey = "f8"\n'
                                          'type = "plugin_action"\ncommand = "herdr-meta.go"\n[[keys.command]]\nkey = "f10"\n'
                                          'type = "plugin_action"\ncommand = "herdr-meta.next"\n[ui.toast]\ndelivery = "herdr"\n')

        def herdr(*a):
            r = subprocess.run(["herdr", "--session", SESSION, *a], env=env, capture_output=True, text=True, timeout=30)
            return json.loads(r.stdout)["result"] if r.stdout.startswith("{") else None

        pid, fd = pty.fork()
        if not pid:
            os.chdir(tmp)
            os.execvpe("herdr", ["herdr", "--session", SESSION], env)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        events, waits, t0, recording = [], [], [0.0], [False]

        def play(seconds):
            end = time.time() + seconds
            while time.time() < end:
                if select.select([fd], [], [], 0.02)[0]:
                    data = os.read(fd, 65536).decode("utf-8", "replace")
                    if recording[0]:
                        events.append([round(time.time() - t0[0], 3), "o", data])

        def wait():
            """Until the answer is there."""
            start = time.time()
            press(b"\r")
            while not any(f.stat().st_mtime > start for f in Path(tmp, "meta/state").glob("reply-*.json")):
                play(0.05)
                assert time.time() - start < 40, "no answer"
            play(0.3)
            waits.append((start - t0[0], time.time() - t0[0]))

        def label(text, style):
            t = round(time.time() - t0[0], 3)
            events.append([t, "o", f"\x1b7\x1b[1;{COLS - 27}H{BAR}{' ' * (26 - len(text))}{style}{text}\x1b[0m\x1b8"])

        def press(k, name="", why=""):
            """Shows the key too. A film shows no keyboard."""
            if name:
                label(f" {name}: {why} ", "\x1b[0;1;30;43m")
            os.write(fd, k)

        def say(number, key, name, why):
            Path(tmp, "now").write_text(f"{tmp}/{number}.wav")
            press(key, name, why)

        def talk():
            say(1, b"\x1b[20~", "F9", "who waits?")
            play(2.6)
            press(b"1", "1", "go to garden")
            play(1.8)
            press(b"\x1b[21~", "F10", "the next one")
            play(2.4)
            say(0, b"\x1b[20~", "F9", "speak")
            play(3.9)
            label(" Enter: send ", "\x1b[0;1;30;43m")
            wait()
            play(2.6)

        def go():      # nothing is shortened here
            for number, name in ((2, "thesis"), (3, "garden")):
                play(0.6)
                say(number, b"\x1b[19~", "F8", f"say “{SAY[number]}”")
                began = time.time()
                while not herdr("agent", "get", name)["agent"]["focused"]:
                    play(0.05)
                    assert time.time() - began < 15, f"did not go to {name}"
                play(1.6)
        try:
            play(2)
            herdr("plugin", "link", str(ROOT))
            first = None
            for name, (state, *lines) in PANES.items():
                w = herdr("workspace", "create", "--label", name, "--cwd", tmp, "--no-focus")
                pane = w["root_pane"]["pane_id"]
                first = first or pane
                args = " ".join("'" + x.replace("'", "") + "'" for x in (name, state, *lines))
                herdr("pane", "run", pane, f"clear; exec {tmp}/claude {ROOT}/demo/pane.py {args}")
                play(1.2)
                herdr("agent", "rename", pane, name)
            herdr("workspace", "close", "w1")
            herdr("agent", "focus", "shop")
            play(7)      # until the notifications about the start are gone
            recording[0], t0[0] = True, time.time()
            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS - 1, 0, 0))      # draws everything anew
            play(0.2)
            fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
            play(0.6)
            {"talk": talk, "go": go}[scene]()
        finally:
            herdr("session", "stop", SESSION)
            os.close(fd)
            os.waitpid(pid, 0)
            with open(out, "w") as f:      # also after an error, to see what happened
                print(json.dumps({"version": 2, "width": COLS, "height": ROWS}), file=f)
                for e in faster(events, waits):
                    print(json.dumps(e), file=f)
    print("real waits:", *(f"{b - a:.1f} s" for a, b in waits))


if __name__ == "__main__":
    main(*sys.argv[1:])
