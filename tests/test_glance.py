"""The list of those that wait, and the way to a session by its name."""
import os
import sys
import time

import pytest
from test_talk import Window, window  # noqa: F401  the window in a real terminal

from herdr_meta import glance, go, width

DIALOG = """● I need the packages first.
──────────────────────────────
 Bash command

   npm install
   Install the packages

 Do you want to proceed?
 ❯ 1. Yes
   2. No
"""
GO = """
import sys, threading
from herdr_meta import go
class Quick:
    def load(self): self.model = True
    def listen(self): return lambda pcm: {words!r}.split() if len(pcm) > 12000 else []
class Folder:
    exists = staticmethod(lambda: True)
go.Quick, go.folder, go.installed = Quick, Folder, lambda own: {voice}
go.main()
"""


@pytest.mark.parametrize("text, words", [
    ("All done.\n\n**Tests:** they pass. Shall I upload it now?", "Tests: they pass. Shall I upload it now?"),
    ("I found two ways. The first is faster. Should I do that?", "The first is faster. Should I do that?"),
    ("Shall I go on with the second part?\n\nThis takes about ten minutes.", "Shall I go on with the second part?"),
    ("## Result\n- It works in `shop.py` and nothing else has changed.", "It works in shop.py and nothing else has changed."),
    ("The page is ready, see [the start page](https://example.org).\n```\ncode?\n```", "The page is ready, see the start page."),
    ("", "")])
def test_the_last_question_or_sentence(text, words):
    """@relation(R-SES-5, TC-SES-5, scope=function)"""
    assert glance.gist(text) == words


def test_a_dialog_says_what_it_is_about():
    """@relation(R-SES-5, TC-SES-5, scope=function)"""
    assert glance.asked(DIALOG) == "Bash command: npm install"
    assert glance.asked("──────\n ☐ Colour\n Which colour do you want?\n ❯ 1. Red") == "Which colour do you want?"
    assert glance.asked("● May I delete the old photos?\n❯ ") == "May I delete the old photos?"
    assert glance.asked("❯ \n  ? for shortcuts") == ""


def waiting(herdr):
    herdr.add("w1:p1", "shop", "done", [("assistant", "The page is ready. Shall I put it online today?")], tab_id="w1:t1")
    herdr.add("w2:p1", "A long title that says little", "blocked", screen=DIALOG, tab_id="w2:t1")
    herdr.add("w3:p1", "thesis", "working", [("assistant", "Still writing?")], tab_id="w3:t1")
    herdr.state["tabs"] = [{"tab_id": "w1:t1", "label": "1"}, {"tab_id": "w2:t1", "label": "garden"},
                           {"tab_id": "w3:t1", "label": "thesis"}]
    herdr.save()


def test_the_window_shows_who_waits_and_a_number_goes_there(herdr, window):  # noqa: F811
    """@relation(R-SES-5, TC-SES-5, scope=function)"""
    waiting(herdr)
    w = window()
    w.until("Waiting for you")
    w.until("npm install")
    w.until("Shall I put it online today?")
    assert "Listening" in w.seen and w.seen.index("garden") < w.seen.index("shop") and "Still writing" not in w.seen
    w.press("1")
    assert w.closed()
    assert ["agent", "focus", "w2:p1"] in herdr.calls()
    assert not any(c[:2] == ["agent", "prompt"] for c in herdr.calls())


def test_a_narrow_list_shows_the_question(herdr):
    """@relation(R-SES-5, TC-SES-5, scope=function)"""
    herdr.add("w1:p1", "thesis", "done", [("assistant", "Chapter 3 is finished. Shall I start with 4?")])
    g = glance.Glance()
    while g.rows is None:
        time.sleep(0.01)
    g.stop.set()
    lines = g.lines(44, 4)
    assert "1: go there" in lines[1] and "Shall I start with 4?" in lines[2]


def test_the_list_never_hides_the_words(herdr):
    """@relation(R-SES-5, TC-SES-5, scope=function)"""
    for i in range(9):
        herdr.add(f"w{i}:p1", f"session {i}", "done", [("assistant", "One sentence that is long enough to be cut. " * 5)])
    g = glance.Glance()
    while g.rows is None:
        time.sleep(0.01)
    g.stop.set()
    for room in range(20):
        lines = g.lines(60, room)
        assert len(lines) <= max(0, room) and (not lines or "more" in lines[-1])
    assert len(g.lines(60, 20)) == 13


SESSIONS = ["Applications status", "Session status check", "KELLER", "studi", "European castle metrics", "newsroom",
            "PC power usage at idle", "Vegapunk", "thesis"]


@pytest.mark.parametrize("words, title", [
    ("keller", "KELLER"), ("killer", "KELLER"), ("study", "studi"), ("go to the castle", "European castle metrics"),
    ("news room", "newsroom"), ("status applications", "Applications status"), ("power usage", "PC power usage at idle"),
    ("assist end", "Voice for all"), ("vaga punk", "Vegapunk"), ("punk", "Vegapunk"), ("go to bunk", "Vegapunk"),
    ("room", "newsroom"), ("these says", "thesis"), ("forward i was newsroom", "newsroom"),
    ("thank you", None), ("status", None), ("hello world", None), ("go to the", None)])
def test_a_name_that_was_not_heard_exactly(words, title):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    hits = go.ranked(words, [{"title": t} for t in SESSIONS] + [{"title": "Voice for all", "own": "assistant"}])
    assert (go.sure(hits) and hits[0][1]["title"]) == (title or False)


class Go(Window):
    def __init__(self, words="", voice=True):
        import test_talk
        old, test_talk.PROGRAM = test_talk.PROGRAM, GO.format(words=words, voice=voice)
        try:
            super().__init__()
        finally:
            test_talk.PROGRAM = old


def went(herdr):
    return [c for c in herdr.calls() if c[1:2] == ["focus"]]


@pytest.fixture
def sessions(herdr):
    (herdr.folder / "config").mkdir()
    recorder = "while :; do head -c 3200 /dev/zero || exit; sleep 0.1; done"
    (herdr.folder / "config" / "config.toml").write_text(f'recorder = "{recorder}"\n')
    waiting(herdr)
    herdr.state["workspaces"] = [{"workspace_id": "w8", "label": "holiday"}]
    herdr.save()


@pytest.mark.parametrize("words, there", [
    ("garden", ["agent", "focus", "w2:p1"]), ("go to holiday", ["workspace", "focus", "w8"])])
def test_say_a_name_and_be_there(herdr, sessions, words, there):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    assert Go(words).closed()
    assert went(herdr) == [there]


def test_whisper_with_the_names_helps_when_the_quick_words_fit_nothing(herdr, sessions, monkeypatch):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    monkeypatch.setattr("test_glance.GO", GO.replace("go.main()", """
class Ears:
    again, ready = True, threading.Event()
    def __init__(self, own, names): self.names = names
    def load(self): self.ready.set()
    def read(self, pcm): return [("garden", 1)] if "garden" in self.names else []
go.engine = Ears
go.main()"""))
    (herdr.folder / "config" / "config.toml").write_text(      # a short sound, then silence
        'recorder = "sleep 1; for i in 1 2 3 4 5; do head -c 3200 /dev/urandom; sleep 0.1; done; '
        'while :; do head -c 3200 /dev/zero || exit; sleep 0.1; done"\n')
    assert Go("completely different").closed()
    assert went(herdr) == [["agent", "focus", "w2:p1"]]


def test_it_waits_while_the_user_still_speaks(herdr, sessions, monkeypatch):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    herdr.add("w5:p1", "shop backend", "idle", tab_id="w5:t1")
    slowly = GO.replace("{words!r}.split() if len(pcm) > 12000 else []", "{words!r}.split()[:len(pcm) // 20000]")
    monkeypatch.setattr("test_glance.GO", slowly)
    (herdr.folder / "config" / "config.toml").write_text(      # two seconds of sound, the second word after 0.6 s
        'recorder = "for i in $(seq 18); do head -c 3200 /dev/urandom; sleep 0.1; done; '
        'while :; do head -c 3200 /dev/zero || exit; sleep 0.1; done"\n')
    assert Go("shop backend").closed()
    assert went(herdr) == [["agent", "focus", "w5:p1"]]


def test_without_the_quick_model_the_other_recognition_is_used(herdr, sessions, monkeypatch):
    """@relation(R-SES-6, R-MOD-3, TC-SES-6, TC-MOD-3, scope=function)"""
    monkeypatch.setattr("test_glance.GO", GO.replace("self.model = True", "self.model = None"))
    stt = herdr.folder / "stt"
    stt.write_text("#!/bin/sh\necho thesis\n")
    stt.chmod(0o755)
    with open(herdr.folder / "config" / "config.toml", "a") as f:
        f.write(f'speech_command = "{stt}"\n')
    w = Go()
    w.until("shop")
    time.sleep(0.5)
    w.press("\r")
    assert w.closed()
    assert went(herdr) == [["agent", "focus", "w3:p1"]]


def test_a_dead_microphone_is_named(herdr, sessions):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    (herdr.folder / "config" / "config.toml").write_text('recorder = "exit 1"\n')
    w = Go()
    w.until("Type a name. The microphone gives no sound.")
    w.press("the\r")      # several keys at once, as over SSH
    assert w.closed()
    assert went(herdr) == [["agent", "focus", "w3:p1"]]


def test_the_list_comes_back_when_herdr_was_away(herdr, monkeypatch):
    """@relation(R-SES-5, TC-SES-5, scope=function)"""
    real, away = glance.agents, [True]
    monkeypatch.setattr(glance, "agents", lambda: sys.exit("herdr does not answer") if away[0] else real())
    herdr.add("w1:p1", "shop", "done", [("assistant", "The page is ready.")])
    g = glance.Glance()
    time.sleep(0.2)
    assert g.rows is None
    away[0] = False
    for _ in range(40):
        time.sleep(0.05)
        if g.rows:
            break
    g.stop.set()
    assert [a["title"] for a in g.rows] == ["shop"]


@pytest.mark.parametrize("words, title", [
    ("küc", "Ku\u0308che"), ("grosse", "Größe"), ("हिन्दी", "हिन्दी"), ("東京", "東京プロジェクト")])
def test_names_in_other_letters(words, title):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    assert go.sure(go.ranked(words, [{"title": title}, {"title": "shop"}], False))


def test_wide_letters_take_two_columns():
    """@relation(R-SES-5, TC-SES-5, scope=function)"""
    assert width.columns("東京") == 4 and width.cut("東京プロジェクト", 9) == "東京プロ…"
    assert all(width.columns(x) <= 11 for x in width.wrap("東京プロジェクト abc", 11))
    assert width.columns(width.pad("東京", 7)) == 7 and width.cut("shop", 4) == "shop"


def test_type_a_name_without_the_voice(herdr, sessions):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    w = Go(voice=False)
    w.until("shop")
    w.press("the")
    w.until("the▏")
    assert not went(herdr)
    w.press("\r")
    assert w.closed()
    assert went(herdr) == [["agent", "focus", "w3:p1"]]


def test_an_unclear_name_goes_nowhere(herdr, sessions):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    w = Go("completely different")
    w.until("Nothing has a name like this.")
    time.sleep(0.6)
    w.press("\x1b")
    assert w.closed()
    assert not went(herdr)


@pytest.mark.skipif(not os.environ.get("SPEECH"), reason="needs a download: SPEECH=small")
def test_real_speech_finds_a_name(tmp_path):
    """@relation(R-SES-6, TC-SES-6, scope=function)"""
    import subprocess

    from herdr_meta import quick
    quick.download()
    q = quick.Quick()
    q.load()
    wav = tmp_path / "x.wav"
    subprocess.run(["espeak-ng", "-v", "en-us", "-s", "130", "-w", str(wav), "go to newsroom"], check=True)
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-ar", "16000", "-ac", "1", "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    said = " ".join(q.listen()(pcm + bytes(32000)))
    hits = go.ranked(said, [{"title": t} for t in SESSIONS])
    assert hits and hits[0][1]["title"] == "newsroom", said
