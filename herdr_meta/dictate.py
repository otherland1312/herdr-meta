"""Speech for a field where the user also types: the words go into the field, and the user sends them."""
import threading
import time

from .config import NAME, home, result, settings
from .ears import RATE, Live, Recording, engine, installed, recorder
from .quick import Quick


def names():
    """The user's own words and the names of the sessions, so that the speech model knows how to write them.

    @relation(R-TALK-9, scope=function)
    """
    file = home() / "words.txt"
    lines = file.read_text().splitlines() if file.exists() else []
    own = [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    found = result("agent", "list") or {"agents": []}
    titles = [a.get("terminal_title_stripped") or "" for a in found["agents"] if a.get("name") != NAME]
    # the names that the user gave come first, because the model takes only so many words
    given = [r.get("label") or "" for kind in ("tab", "workspace") for r in (result(kind, "list") or {}).get(f"{kind}s", [])]
    more = [n[:40] for n in [*given, *titles] if n and not n.isdigit() and "--resume" not in n]
    return ", ".join(dict.fromkeys(own + more))


def load(own):
    """(recorder, speech model, model for the quick words). All None without the voice. The models load in the background."""
    if not installed(own):
        return None, None, None
    command, ears = recorder(own["recorder"]), engine(own, names())
    quick = Quick() if own["live"] and own["language"] in ("auto", "en") else None
    for model in (ears, quick):
        if model:
            threading.Thread(target=model.load, daemon=True).start()
    return command, ears, quick


class Dictation:
    """One line of text for the state, and the words at the end. It is off, listening or writing.

    @relation(R-TALK-12, scope=class)
    """

    def __init__(self):
        self.models, self.rec, self.live, self.writer, self.words, self.note = None, None, None, None, None, ""

    def busy(self):
        return bool(self.rec or self.writer)

    def begin(self):
        self.note, self.words = "", None
        try:
            self.models = self.models or load(settings())
            command, ears, quick = self.models
            if not command:
                self.note = "The voice is not installed. Press F9 outside of this window, then Tab, to add it."
                return
            self.rec = Recording(command)
            self.live = Live(ears, self.rec.sound, quick)
            self.live.thread.start()
            self.began = time.monotonic()
        except (RuntimeError, OSError, ValueError) as e:
            self.note = str(e)

    def cancel(self):
        if self.rec:
            self.live.stop.set()
            self.rec.close()
        self.rec, self.writer, self.words = None, None, None

    def end(self):
        """The recording is over. The words are there when take() gives them."""
        self.rec.close()
        self.rec, live = None, self.live

        def write():
            try:
                words = " ".join(live.finish().split())
                note = "" if words else "No words were heard."
            except Exception as e:
                words, note = "", str(e)
            if self.writer is me:      # not cancelled
                self.words, self.note = words, note
                self.writer = None
        me = self.writer = threading.Thread(target=write, daemon=True)
        me.start()

    def take(self):
        words, self.words = self.words, None
        return words

    def line(self, width):
        """What to show, the end of the words when they are long. Empty when there is nothing to say."""
        if self.writer:
            return "Writing down what you said    Esc: cancel"
        if not self.rec:
            return self.note
        if self.rec.ended.is_set():      # the microphone is gone, or the longest time is over
            if len(self.rec.pcm) < RATE // 5:
                self.cancel()
                self.note = "The microphone gives no sound."
                return self.note
            self.end()
            return self.line(width)
        said, keys = " ".join(self.live.text()).strip(), "    F9: put it into the field    Esc: cancel"
        head = f"● Listening {int(time.monotonic() - self.began)}s  "
        room = max(0, width - len(head) - len(keys))
        return head + (said if len(said) <= room else "…" + said[-(room - 1):] if room > 1 else "") + keys
