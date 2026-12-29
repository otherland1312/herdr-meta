"""The window in a real terminal, with a fake herdr, a fake speech model and a recorder that plays silence."""
import json
import os
import pty
import select
import signal
import struct
import sys
import termios
import time
from fcntl import ioctl

import pytest

from herdr_meta import config, talk
from herdr_meta.config import state_file
from herdr_meta.talk import spoken

PROGRAM = """
import sys
from herdr_meta import talk
class Ears:
    error, again = None, True
    def __init__(self, *a):
        import threading; self.ready = threading.Event(); self.n = 0
    def load(self): self.ready.set()
    def read(self, pcm):
        self.n += 1
        return [("we have to put" if self.n == 1 else "we have to put this into the shop", 1.0)]
talk.engine, talk.installed = Ears, lambda own: True
talk.main()
"""


class Window:
    def __init__(self):
        self.pid, self.fd = pty.fork()
        if not self.pid:
            os.execv(sys.executable, [sys.executable, "-c", PROGRAM])
        ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 90, 0, 0))
        self.seen = ""

    def until(self, text, seconds=15):
        end = time.time() + seconds
        while text not in self.seen:
            assert time.time() < end, f"{text!r} did not come. Last: {self.seen[-600:]}"
            if select.select([self.fd], [], [], 0.2)[0]:
                try:
                    self.seen += os.read(self.fd, 65536).decode("utf-8", "replace")
                except OSError:
                    assert text in self.seen, f"closed before {text!r}: {self.seen[-600:]}"

    def press(self, k):
        self.seen = ""
        os.write(self.fd, k.encode())

    def closed(self, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if select.select([self.fd], [], [], 0.05)[0]:
                try:
                    os.read(self.fd, 65536)
                except OSError:
                    pass
            if os.waitpid(self.pid, os.WNOHANG)[0]:
                self.pid = 0
                return True
        return False


@pytest.fixture
def window(herdr):
    (herdr.folder / "config").mkdir()
    (herdr.folder / "config" / "config.toml").write_text('recorder = "while :; do head -c 3200 /dev/zero; sleep 0.1; done"\n')
    (herdr.folder / "home" / "state").mkdir(parents=True)
    herdr.add("w9:p1", "meta", name="meta")
    herdr.state["answer"] = "Sent to shop."
    herdr.save()
    made = []

    def make():
        made.append(Window())
        return made[-1]
    yield make
    for w in made:
        if w.pid:
            os.kill(w.pid, signal.SIGKILL)
            os.waitpid(w.pid, 0)


def said(herdr):
    return [c[3] for c in herdr.calls() if c[:3] == ["agent", "prompt", "meta"]]


def test_words_live_then_answer(herdr, window):  # R-TALK-1, R-TALK-2, R-TALK-4, R-TALK-5
    w = window()
    w.until("Listening")
    w.until("we have to put")      # before the recording ends
    assert not said(herdr)
    w.press("\r")
    w.until("Sent to shop.")
    assert said(herdr) == ["we have to put this into the shop"]
    w.press("x")
    assert w.closed()


def test_hotkey_again_starts_a_new_request(herdr, window):  # R-TALK-1
    w = window()
    w.until("we have to put")
    w.press("\x1b[20~")
    w.until("Sent to shop.")
    w.press("\x1b[20~")
    w.until("Listening")


def test_escape_sends_nothing(herdr, window):  # R-TALK-6
    w = window()
    w.until("Listening")
    w.press("\x1b")
    assert w.closed()
    assert not said(herdr)


def test_escape_while_meta_works_brings_a_notification(herdr, window):  # R-TALK-6
    herdr.state["answer"] = None
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("Working out where this goes")
    w.press("\x1b")
    assert w.closed()
    state_file("reply").write_text(json.dumps({"time": time.time(), "text": "It is done."}))
    for _ in range(50):
        if any(c[:2] == ["notification", "show"] and "It is done." in c for c in herdr.calls()):
            return
        time.sleep(0.1)
    raise AssertionError(herdr.calls())


def test_only_enter_and_the_hotkey_send(herdr, window):  # R-TALK-1
    w = window()
    w.until("we have")
    w.press("x")
    w.until("3s")
    assert not said(herdr)


def test_asks_when_the_recording_ends_by_itself(herdr, window):  # R-TALK-1
    (herdr.folder / "config" / "config.toml").write_text('recorder = "head -c 64000 /dev/zero"\n')
    w = window()
    w.until("Send this?")
    w.press("n")
    assert w.closed()
    assert not said(herdr)


def test_keeps_text_that_waits_in_meta(herdr, window):  # R-SEND-3
    herdr.state["agents"][0]["screen"] = "❯ half a thought\n────"
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("half a thought")
    assert not said(herdr)


def test_says_when_meta_gives_no_answer(herdr, window):  # R-TALK-5
    herdr.state["answer"] = None
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("stopped without an answer")


def test_says_when_meta_is_asking(herdr, window):  # R-TALK-5
    herdr.state["agents"][0]["agent_status"] = "blocked"
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("press o")


def test_starts_meta_when_it_is_not_there(herdr, window):  # R-SET-3
    herdr.state["agents"] = []
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("Sent to shop.")


def test_own_words_come_before_the_titles(herdr):  # R-TALK-9
    herdr.add("w1:p1", "shop")
    config.home().mkdir(parents=True, exist_ok=True)
    (config.home() / "words.txt").write_text("# a remark\nLangfuse\n\n Kokoro \n")
    assert talk.names() == "Langfuse, Kokoro, shop"


def test_only_unsettled_words_are_dim():  # R-TALK-2
    assert spoken("one two", "three", 40, 3) == ["one two \x1b[2mthree\x1b[0m"]
    assert spoken("one two three four", "five", 9, 2)[-1].endswith("\x1b[2mfive\x1b[0m")


def test_a_long_answer_keeps_the_line_with_the_keys(herdr, window):  # R-TALK-5
    herdr.state["answer"] = "\n".join(f"line {i}" for i in range(40))
    herdr.save()
    w = window()
    w.until("we have to put")
    w.press("\r")
    w.until("line 5")
    w.until("o: meta")
    assert "…" in w.seen
    w.press("x")
    assert w.closed()
