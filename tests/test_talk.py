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

from herdr_meta import config, dictate
from herdr_meta.config import state_file
from herdr_meta.talk import spoken

PROGRAM = """
import sys
from herdr_meta import dictate, talk
class Ears:
    error, again = None, True
    def __init__(self, *a):
        import threading; self.ready = threading.Event(); self.n = 0
    def load(self): self.ready.set()
    def read(self, pcm):
        self.n += 1
        return [("we have to put" if self.n == 1 else "we have to put this into the shop", 1.0)]
dictate.engine, dictate.installed = Ears, lambda own: True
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
    recorder = "while :; do head -c 3200 /dev/zero || exit; sleep 0.1; done"
    (herdr.folder / "config" / "config.toml").write_text(f'recorder = "{recorder}"\n')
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


def test_words_live_then_answer(herdr, window):
    """@relation(R-TALK-1, R-TALK-2, R-TALK-4, R-TALK-5, TC-TALK-1, TC-TALK-2, TC-TALK-4, TC-TALK-5, scope=function)"""
    w = window()
    w.until("Listening")
    w.until("we have to put")      # before the recording ends
    assert not said(herdr)
    w.press("\r")
    w.until("Sent to shop.")
    assert said(herdr) == ["we have to put this into the shop"]
    w.press("\x1b")
    assert w.closed()


def test_hotkey_again_starts_a_new_request(herdr, window):
    """@relation(R-TALK-1, TC-TALK-1, scope=function)"""
    w = window()
    w.until("we have to put")
    w.press("\x1b[20~")
    w.until("Sent to shop.")
    w.press("\x1b[20~")
    w.until("Listening")


def test_escape_sends_nothing(herdr, window):
    """@relation(R-TALK-6, TC-TALK-6, scope=function)"""
    w = window()
    w.until("Listening")
    w.press("\x1b")
    assert w.closed()
    assert not said(herdr)


def test_escape_while_meta_works_brings_a_notification(herdr, window):
    """@relation(R-TALK-6, TC-TALK-6, scope=function)"""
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


def test_only_enter_and_the_hotkey_send(herdr, window):
    """@relation(R-TALK-1, TC-TALK-1, scope=function)"""
    w = window()
    w.until("we have")
    w.press("\x1b[A")
    w.until("3s")
    assert not said(herdr)


def test_asks_when_the_recording_ends_by_itself(herdr, window):
    """@relation(R-TALK-1, TC-TALK-1, scope=function)"""
    (herdr.folder / "config" / "config.toml").write_text('recorder = "head -c 64000 /dev/zero"\n')
    w = window()
    w.until("Send this?")
    w.press("n")
    assert w.closed()
    assert not said(herdr)


def test_keeps_text_that_waits_in_meta(herdr, window):
    """@relation(R-SEND-3, TC-SEND-3, scope=function)"""
    herdr.state["agents"][0]["screen"] = "❯ half a thought\n────"
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("half a thought")
    assert not said(herdr)


def test_says_when_meta_gives_no_answer(herdr, window):
    """@relation(R-TALK-5, TC-TALK-5, scope=function)"""
    herdr.state["answer"] = None
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("stopped without an answer")


def test_says_when_meta_is_asking(herdr, window):
    """@relation(R-TALK-5, TC-TALK-5, scope=function)"""
    herdr.state["agents"][0]["agent_status"] = "blocked"
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("Tab: answer meta")


def test_starts_meta_when_it_is_not_there(herdr, window):
    """@relation(R-SET-3, TC-SET-3, scope=function)"""
    herdr.state["agents"] = []
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("Sent to shop.")


def test_own_words_come_before_the_titles(herdr):
    """@relation(R-TALK-9, TC-TALK-9, scope=function)"""
    herdr.add("w1:p1", "shop")
    config.home().mkdir(parents=True, exist_ok=True)
    (config.home() / "words.txt").write_text("# a remark\nLangfuse\n\n Kokoro \n")
    assert dictate.names() == "Langfuse, Kokoro, shop"


def test_only_unsettled_words_are_dim():
    """@relation(R-TALK-2, TC-TALK-2, scope=function)"""
    assert spoken("one two", "three", 40, 3) == ["one two \x1b[2mthree\x1b[0m"]
    assert spoken("one two three four", "five", 9, 2)[-1].endswith("\x1b[2mfive\x1b[0m")


def test_a_long_answer_keeps_the_line_with_the_keys(herdr, window):
    """@relation(R-TALK-5, TC-TALK-5, scope=function)"""
    herdr.state["answer"] = "\n".join(f"line {i}" for i in range(40))
    herdr.save()
    w = window()
    w.until("we have to put")
    w.press("\r")
    w.until("line 5")
    w.until("F9: speak")
    assert "…" in w.seen
    w.press("\x1b")
    assert w.closed()


def test_type_instead_of_speaking(herdr, window):
    """@relation(R-TALK-10, TC-TALK-10, scope=function)"""
    w = window()
    w.until("we have")
    w.press("dark modx\x7fe 1")      # a number inside a text goes nowhere
    w.until("dark mode 1")
    assert not any(c[1:2] == ["focus"] for c in herdr.calls())
    w.press("\r")
    w.until("Sent to shop.")
    assert said(herdr) == ["dark mode 1"]
    assert json.loads(state_file("request").read_text())["typed"]


@pytest.mark.parametrize("voice", [False, True])
def test_type_without_the_voice_or_with_a_dead_microphone(herdr, window, monkeypatch, voice):
    """@relation(R-TALK-10, R-SET-6, TC-TALK-10, TC-SET-6, scope=function)"""
    monkeypatch.setattr("test_talk.PROGRAM", PROGRAM.replace("lambda own: True", f"lambda own: {voice}"))
    (herdr.folder / "config" / "config.toml").write_text('recorder = "exit 1"\n')
    w = window()
    w.until("You can type." if voice else "Tab: add the voice")
    w.press("\r")      # nothing to send
    w.until("Type a message" if not voice else "You can type.")
    w.press("dark mode\r")
    w.until("Sent to shop.")
    assert said(herdr) == ["dark mode"]


def test_a_conversation_in_the_window(herdr, window):
    """The user story: a request, a question back, an answer typed in the same window, one more spoken, and out.

    @relation(R-TALK-11, TC-TALK-11, scope=function)
    """
    herdr.state["answer"] = "Two sessions fit. The shop or the blog?"
    herdr.save()
    w = window()
    w.until("we have")
    w.press("dark mode\r")
    w.until("Type an answer")
    herdr.state["answer"] = "Sent to shop."
    herdr.save()
    w.press("the shop, o and x")      # letters are text and no commands
    w.until("the shop, o and x")
    w.press("\r")
    w.until("Sent to shop.")
    assert said(herdr) == ["dark mode", "the shop, o and x"]
    w.press("\x1b[20~")
    w.until("meta: Sent to shop.")      # what is being answered stays visible
    w.until("we have to put")
    w.press("\r")
    w.until("Type an answer")
    assert len(said(herdr)) == 3
    w.press("\x1b")
    assert w.closed()


def test_an_open_question_is_there_again(herdr, window):
    """@relation(R-TALK-11, TC-TALK-11, scope=function)"""
    state_file("reply").write_text(json.dumps({"time": time.time() - 60, "text": "The shop or the blog?"}))
    w = window()
    w.until("meta: The shop or the blog?")


def test_the_view_of_meta_says_how_to_close_it(herdr, window):
    """@relation(R-TALK-7, R-TALK-11, TC-TALK-7, TC-TALK-11, scope=function)"""
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("Tab: look at meta")
    w.press("\t")
    w.until("Shift+F9: close this window")
    w.press("hello")
    w.until("hello")      # the keys go to meta
    w.press("\x1b[20;2~")
    assert w.closed()


def test_speak_into_the_field_of_meta(herdr, window):
    """In the view of meta: the words go into its field, nothing is sent, and at a question nothing is typed.

    @relation(R-TALK-12, TC-TALK-12, scope=function)
    """
    herdr.state["agents"][0]["screen"] = "❯ \n────"
    herdr.save()
    w = window()
    w.until("we have")
    w.press("\r")
    w.until("Tab: look at meta")
    w.press("\t")
    w.until("F9: speak")
    before = len(said(herdr))
    w.press("\x1b[20~")
    w.until("Listening")
    w.until("we have to put")
    w.press("x")      # goes nowhere while the user speaks
    w.until("put this into the shop")
    w.press("\x1b[20~")
    w.until("we have to put this into the shop ")
    w.until("Shift+F9: close")
    assert len(said(herdr)) == before
    w.press("\x1b[20~")
    w.until("Listening")
    w.press("\x1b")      # changed my mind
    w.until("Shift+F9: close")
    herdr.state = json.loads((herdr.folder / "herdr.json").read_text())
    herdr.state["agents"][0]["agent_status"] = "blocked"
    herdr.save()
    w.press("\x1b[20~")
    w.until("this into the shop")
    w.press("\r")
    w.until("meta shows a question")
    w.press("\x1b[20;2~")
    assert w.closed()


def test_meta_in_front_gets_the_words_in_its_field(herdr, window):
    """@relation(R-TALK-12, TC-TALK-12, scope=function)"""
    herdr.state["agents"][0] |= {"focused": True, "screen": "❯ half a thought\n────"}
    herdr.save()
    w = window()
    w.until("put it into the field")
    w.until("we have to put")
    w.press("\r")
    assert w.closed()
    assert ["pane", "send-text", "w9:p1", "we have to put this into the shop "] in herdr.calls()
    assert not said(herdr)
