import os
import subprocess
import threading
import time

import pytest

from herdr_meta import config, quick
from herdr_meta.ears import RATE, WINDOW, Ears, Live, Recording, card_has_room, engine, recorder, same


class Script:
    """A speech model that says what the test wants, one answer for each reading."""

    def __init__(self, *answers):
        self.answers, self.ready, self.error, self.got = list(answers), threading.Event(), None, []
        self.again = True
        self.ready.set()

    def read(self, pcm):
        self.got.append(len(pcm))
        return self.answers.pop(0)


def speech(folder, text):
    subprocess.run(["espeak-ng", "-v", "en-us", "-s", "150", "-w", folder / "a.wav", text], check=True)
    return subprocess.run(["ffmpeg", "-v", "error", "-i", folder / "a.wav", "-ar", str(RATE), "-ac", "1", "-f", "s16le", "-"],
                          check=True, capture_output=True).stdout


def test_words_settle_when_two_readings_agree():
    """@relation(R-TALK-2, TC-TALK-2, scope=function)"""
    live = Live(Script([("We have to", 1)], [("we have two new", 2)], [("we have two new shops.", 3)]), lambda: b"")
    live.step(b"")
    assert live.text() == ("", "We have to")
    live.step(b"")
    assert live.text() == ("we have", "two new")
    live.step(b"")
    assert live.text() == ("we have two new", "shops.")


def test_a_long_recording_keeps_its_beginning():
    """@relation(R-TALK-3, TC-TALK-3, scope=function)"""
    pcm = bytes((WINDOW + 5) * RATE * 2)
    ears = Script([("First part.", 10.0), ("Second part.", 18.0), ("Third", 24.0)], [("Third part.", 7.0)])
    live = Live(ears, lambda: pcm)
    live.step(pcm)
    assert live.text() == ("First part. Second part.", "Third")
    assert live.finish() == "First part. Second part. Third part."
    assert ears.got[1] == 7 * RATE * 2      # only the rest is read again


class Stream:
    """A quick model that hears one more word each time."""
    model = True

    def __init__(self):
        self.ready = threading.Event()
        self.ready.set()

    def listen(self):
        said = []

        def words(pcm):
            said.append(f"quick{len(said)}")
            return list(said)
        return words


@pytest.mark.parametrize("english, shows", [(True, "quick"), (False, "Guten Tag")])
def test_quick_words_only_in_english(english, shows):
    """@relation(R-TALK-2, TC-TALK-2, scope=function)"""
    ears = Script(*[[("Guten Tag", 1.0)]] * 200)
    ears.english = lambda pcm: english
    live = Live(ears, lambda: bytes(int(3 * RATE * 2) + len(ears.got) * RATE), Stream())
    live.thread.start()
    time.sleep(0.6)
    settled, last = live.text()
    live.stop.set()
    assert shows in f"{settled} {last}"
    assert not (english and ears.got)      # Whisper rests


def test_no_lost_sentences():
    """@relation(R-TALK-3, TC-TALK-3, scope=function)"""
    live = Live(Script([("One short part.", 1.0)]), lambda: b"")
    live.fast = "one short part and then much more that whisper left out".split()
    assert live.finish() == "one short part and then much more that whisper left out"


def test_same_ignores_case_and_signs():
    """@relation(R-TALK-2, TC-TALK-2, scope=function)"""
    assert same("Hello, world now".split(), "hello world then".split()) == 2


def test_the_window_never_downloads(tmp_path, monkeypatch):
    """@relation(R-TALK-8, R-PRIV-1, TC-TALK-8, TC-PRIV-1, scope=function)"""
    pytest.importorskip("faster_whisper")
    import huggingface_hub.constants
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", str(tmp_path))
    ears = Ears("tiny")
    ears.load()
    assert "Run the setup" in str(ears.error)


def test_recording_reads_a_program():
    rec = Recording(recorder("printf 'abcde'"))
    rec.ended.wait(5)
    assert rec.sound() == b"abcd"      # whole samples only
    rec.close()


def test_own_speech_recognition(tmp_path):
    """@relation(R-MOD-3, TC-MOD-3, scope=function)"""
    program = tmp_path / "hear"
    program.write_text('#!/bin/sh\n[ "$1" = --fast ] && head -c 4 "$2" && echo " $(wc -c < "$2")"\n')
    program.chmod(0o755)
    own = config.DEFAULTS | {"speech_command": f"{program} --fast"}
    ears = engine(own)
    ears.load()
    live = Live(ears, lambda: bytes(3200))
    assert live.finish().split() == ["RIFF", "3244"]


def test_own_speech_recognition_that_fails():
    """@relation(R-MOD-3, TC-MOD-3, scope=function)"""
    for command, says in (("no-such-program", "not found"), ("false", "speech_command failed")):
        ears = engine(config.DEFAULTS | {"speech_command": command})
        ears.load()
        with pytest.raises(RuntimeError, match=says):
            ears.read(bytes(3200))


def test_nothing_records_after_the_end():
    """@relation(R-PRIV-1, TC-PRIV-1, scope=function)"""
    rec = Recording(recorder("while :; do head -c 3200 /dev/zero || exit; sleep 0.02; done | cat"))
    time.sleep(0.3)
    rec.close()
    size = len(rec.pcm)
    time.sleep(0.3)
    assert size and len(rec.pcm) == size


def test_no_large_model_without_a_card(monkeypatch):
    """@relation(R-TALK-8, TC-TALK-8, scope=function)"""
    ctranslate2 = pytest.importorskip("ctranslate2")
    monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 0)
    assert not card_has_room()


@pytest.mark.skipif(not os.environ.get("SPEECH"), reason="needs a download: SPEECH=small")
def test_real_speech_word_by_word(tmp_path):
    """@relation(R-TALK-2, R-PRIV-3, TC-TALK-2, TC-PRIV-3, scope=function)"""
    quick.download()
    q = quick.Quick()
    q.load()
    pcm, words, seen = speech(tmp_path, "We have to put a new feature into the shop."), q.listen(), []
    for n in range(3200, len(pcm) + 32000, 3200):      # a tenth of a second each time, and silence at the end
        now = words((pcm + bytes(32000))[:n])
        if not seen or now != seen[-1]:
            seen.append(now)
    print(*map(" ".join, seen), sep="\n")
    assert "feature" in seen[-1] and len(seen) >= 8      # not in chunks


@pytest.mark.skipif(not os.environ.get("SPEECH"), reason="needs a download: SPEECH=small")
def test_real_speech_live_and_final(tmp_path):
    """@relation(R-TALK-2, R-TALK-3, R-PRIV-1, TC-TALK-2, TC-TALK-3, TC-PRIV-1, scope=function)"""
    text = ("We have to put a new feature into the shop. The articles need a dark mode button. After that, please ask the garden "
            "session for the old photos. Then write the third chapter of my thesis, and tell me where I am needed tomorrow.")
    pcm = speech(tmp_path, text)
    ears = Ears(os.environ["SPEECH"], "en", download=True)
    ears.load()
    assert not ears.error, ears.error
    now = [0]
    live = Live(ears, lambda: pcm[: now[0]])
    seen = []
    for now[0] in range(RATE * 2 * 2, len(pcm), RATE * 2 * 2):      # two more seconds each time
        live.step(pcm[: now[0]])
        seen.append(" ".join(live.text()))
    print(*seen, sep="\n")
    assert "feature" in seen[1]      # after four seconds, long before the end
    now[0] = len(pcm)
    final = live.finish().lower()
    print(final)
    assert all(word in final for word in ("feature", "button", "photos", "chapter", "tomorrow"))
