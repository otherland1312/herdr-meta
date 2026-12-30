"""The window behind F8: say or type a name, and be there. Only the names are compared, no model is asked."""
import array
import os
import re
import sys
import termios
import threading
import time
import tty
import unicodedata
from difflib import SequenceMatcher

from .config import herdr, result, settings
from .dictate import names
from .ears import RATE, Live, Recording, engine, installed, recorder
from .quick import Quick, folder
from .sessions import agents, arrived, plain, waiting
from .talk import BOLD, CYAN, DIM, END, ENTER, GREEN, RED, draw, key
from .width import cut

F8, UP, DOWN, BACK = "\x1b[19~", "\x1b[A", "\x1b[B", ("\x7f", "\x08")
SURE, APART = 0.72, 0.12      # how well a name must fit, and how much better than the next
STILL, SILENT = 0.35, 0.4      # seconds without a new word, and without a sound
PAUSE, NOISE = 0.25, 1.5      # so long it must be silent before it goes, or so long no new word came in a loud room
FILL = set("go to the a switch show me open take please pane session tab workspace "
           "geh gehe zu zur zum zeig zeige mir die der das wechsel wechsle bitte".split())
SOUNDS = [("th", "0"), ("sh", "8"), ("ch", "8"), ("ph", "f"), ("ck", "k"), ("wh", "w"), ("x", "ks"), ("c", "k"), ("q", "k"),
          ("z", "s"), ("v", "f"), ("d", "t"), ("b", "p"), ("g", "k")]
OPEN = str.maketrans("eiouy", "aaaaa")      # at the beginning a vowel counts, but not which one
SAME_SOUND = 0.8
INSIDE = 0.9
STATES = {"blocked": "asks", "done": "finished", "kept": "still waits", "working": "works", "workspace": "workspace",
          "tab": "tab"}


def parts(text):
    # signs that belong to the letter before, as in Hindi, do not end a word
    return "".join(c if c.isalnum() or unicodedata.category(c)[0] == "M" else " " for c in plain(text)).split()


def sound(word):
    """What stays the same when a word is heard wrongly: its consonants. “these says” and “thesis” are both 0s."""
    word = re.sub(r"[^a-z]", "", word)
    for a, b in SOUNDS:
        word = word.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", word[:1].translate(OPEN) + re.sub("[aeiouyhw]", "", word[1:]))


def like(a, b):
    """1 for the same word, less for one that sounds or is written nearly like it, 0 for another one."""
    if a == b:
        return 1
    if len(a) < 3 or len(b) < 3:
        return 0.8 if b.startswith(a) else 0
    if b.startswith(a):
        return 0.95
    if len(a) > 3 and a in b:      # “punk” for Vegapunk
        return INSIDE
    if len(a) > 3 and len(b) > len(a) + 2 and len(sound(a)) > 2 and sound(a) == sound(b[-len(a):]):      # heard as “bunk”
        return SAME_SOUND
    near = SequenceMatcher(None, a, b, autojunk=False).ratio()
    if near < SAME_SOUND and min(len(a), len(b)) > 3 and len(sound(a)) > 1 and sound(a) == sound(b):
        return SAME_SOUND
    return near if near >= 0.7 else 0


def fit(text, title, spoken=True):
    """@relation(R-SES-6, scope=function)"""
    said, name = parts(text), parts(title)
    if spoken:      # who types leaves them out, and “the” may be the beginning of a name
        said = [w for w in said if w not in FILL]
    if not said or not name:
        return 0
    best = whole_fit(said, name)
    # who was not understood says it again. Then the last words count, a little less than all of them
    return max([best, *(whole_fit(said[-n:], name) - 0.15 for n in range(1, min(4, len(said))))]) if spoken else best


def whole_fit(said, name):
    each = sum(max(like(w, n) for n in name) for w in said) / len(said)
    whole = "".join(said)      # “assist end” is one word for the ear
    joined = max(like(whole, n) for n in [*name, "".join(name)])
    return max(each, joined) + (0.15 if whole == "".join(name) else 0)


def ranked(text, targets, spoken=True):
    """[(how well it fits, target)], the best first."""
    out = [(max(fit(text, n, spoken) for n in (t["title"], t.get("own") or "")), t) for t in targets]
    return sorted([x for x in out if x[0] >= 0.5], key=lambda x: -x[0])


def sure(hits):
    """@relation(R-SES-6, scope=function)"""
    return bool(hits) and hits[0][0] >= SURE and (len(hits) == 1 or hits[0][0] - hits[1][0] >= APART)


def places():
    """Sessions first, those that wait at the top. Then workspaces and tabs with a name that no session has.

    @relation(R-SES-6, scope=function)
    """
    rows = agents()
    first = waiting(rows)
    out = [{"kind": "agent", "id": a["pane_id"], "title": a["title"],
            "state": "kept" if a["kept"] else a["agent_status"], "own": a["own"], "row": a}
           for a in [*first, *(a for a in rows if a not in first)]]
    known = {t[n].lower() for t in out for n in ("title", "own")}
    for kind in ("workspace", "tab"):
        for r in (result(kind, "list") or {}).get(f"{kind}s", []):
            title = r.get("label") or ""
            if title and not title.isdigit() and title.lower() not in known:
                known.add(title.lower())
                out.append({"kind": kind, "id": r[f"{kind}_id"], "title": title, "state": kind})
    return out


class Voice:
    """The words so far. Without a microphone or speech recognition there are none, and the user types.

    @relation(R-SES-6, R-MOD-3, scope=class)
    """

    def __init__(self, own):
        self.rec = self.live = self.words = None
        self.peak, self.heard, self.start, self.closer = 0, 0, 0, None
        self.asked = 0      # until where Whisper has had its second look
        self.why = "" if installed(own) else "Type a name. For the voice run the setup."
        if self.why:
            return
        try:
            self.rec = Recording(recorder(own["recorder"]))
        except (RuntimeError, OSError) as e:
            self.why = f"Type a name. {e}"
            return
        self.ears = engine(own, names())      # it knows the names, so it hears also the rare ones
        threading.Thread(target=self.ears.load, daemon=True).start()
        if own["language"] in ("auto", "en") and folder().exists():
            self.quick = Quick()
            threading.Thread(target=self._load, daemon=True).start()
        else:
            self._whisper()

    def _whisper(self):
        """Slower: it reads again and again."""
        live = Live(self.ears, self.rec.sound)
        live.thread.start()
        self.live = live

    def _load(self):
        self.quick.load()
        if self.quick.model:
            self.words = self.quick.listen()
        else:
            self._whisper()

    def text(self):
        if self.live:
            return " ".join(self.live.text()).strip()
        return " ".join(self.words(self.rec.sound())) if self.words else ""

    def listen(self):
        """Notices when there was a sound, compared with the loudest so far."""
        level = self.level()
        self.peak = max(self.peak, level)
        if level > max(300, self.peak * 0.15):
            self.heard = time.monotonic()

    def silent(self):
        return time.monotonic() - self.heard

    def problem(self):
        """Why no words will come, or nothing."""
        if self.rec and self.rec.ended.is_set():
            return "The recording has ended." if len(self.rec.sound()) > RATE else "The microphone gives no sound."
        return str(self.ears.error) if self.live and self.ears.error else ""

    def look_closer(self):
        """The quick model knows no names. When it was no help and the user is silent, Whisper reads what was said last."""
        if self.live or self.asked == self.heard or self.silent() < SILENT or not self.ears.again or not self.ears.ready.is_set():
            return
        self.asked, start = self.heard, self.start
        sound = self.rec.sound()
        self.start = max(0, len(sound) - RATE // 2 * 2)      # what comes next is a new try

        def read():
            try:
                self.closer = " ".join(t for t, _ in self.ears.read(sound[start:]))
            except Exception:      # then the quick words and the keyboard are all there is
                self.closer = None
        threading.Thread(target=read, daemon=True).start()

    def end(self):
        """All words. Only the speech recognition of the user needs this, because it reads just once."""
        return self.live.finish() if self.live and not self.live.ears.again else self.text()

    def level(self):
        return max(map(abs, array.array("h", self.rec.sound()[-3200:])), default=0) if self.rec else 0

    def close(self):
        if self.live:
            self.live.stop.set()
        if self.rec:
            self.rec.close()


def line(chosen, t, width):
    sign = {"blocked": f"{RED}●{END}", "done": f"{GREEN}✓{END}"}.get(t["state"], " ")
    title = f"{t['own']}: {t['title']}" if t.get("own") and t["own"].lower() != t["title"].lower() else t["title"]
    title, state = cut(title, max(10, width - 24)), STATES.get(t["state"], "")
    return f"{BOLD}❯ {sign}{BOLD} {title}{END}  {DIM}{state}{END}" if chosen else f"  {sign} {title}  {DIM}{state}{END}"


def go(t):
    code, out = herdr(t["kind"], "focus", t["id"])
    if code:
        raise RuntimeError(out)
    if "row" in t:
        arrived(t["row"])


def run():
    """@relation(R-SES-6, scope=function)"""
    targets = []
    failed = []

    def load():
        try:
            targets.extend(places())
        except (Exception, SystemExit) as e:
            failed.append(str(e))
    loading = threading.Thread(target=load, daemon=True)
    loading.start()
    voice, said, typed, at, since = Voice(settings()), "", "", 0, time.monotonic()
    try:
        while True:
            if not typed and (now := voice.text()) != said:
                said, since, at = now, time.monotonic(), 0
            voice.listen()
            text = typed or said
            hits = ranked(text, targets, not typed)
            if voice.rec and not typed and targets and not sure(hits):
                voice.look_closer()
                better = ranked(voice.closer or "", targets)
                if better and (not hits or better[0][0] > hits[0][0]):
                    text, hits, since = voice.closer, better, 0
            still = time.monotonic() - since
            if not typed and sure(hits) and still > STILL and (voice.silent() > PAUSE or still > NOISE):
                return go(hits[0][1])
            size = os.get_terminal_size()
            shown = [t for _, t in hits] if text else targets
            shown = shown[: max(1, size.lines - 8)]
            at = max(0, min(at, len(shown) - 1))
            none = (failed or ["There is no other session."])[0]
            empty = "Nothing has a name like this." if text else "" if loading.is_alive() else none
            problem = voice.why or (why := voice.problem()) and f"Type a name. {why}"
            draw((CYAN + BOLD, problem) if problem else (RED + BOLD, "● Say or type a name"),
                 (CYAN, "▮" * min(30, voice.level() // 500)), f"{BOLD}{typed}▏{END}" if typed else text, "",
                 *([line(i == at, t, size.columns) for i, t in enumerate(shown)] or [(DIM, empty)]), "",
                 (DIM, "Enter: go   ↑↓: choose   Esc: close"))
            k = key(0.05)
            if k == "esc":
                return None
            if k in (UP, DOWN):
                at += 1 if k == DOWN else -1
            elif k == F8 or k in ENTER:
                if loading.is_alive():      # who is that fast does not have to press it again
                    loading.join(5)
                    shown = [t for _, t in ranked(text, targets, not typed)] if text else targets
                if not text and voice.rec and (text := voice.end()):
                    said, since, shown = text, time.monotonic(), [t for _, t in ranked(text, targets)]
                if shown and (text or k in ENTER):
                    return go(shown[at])
            elif k in BACK:
                typed = typed[:-1]
            elif k and k.isprintable():
                typed, at = typed + k, 0
    finally:
        voice.close()


def main():
    os.environ.pop("HERDR_PANE_ID", None)      # the pane below counts too
    old = termios.tcgetattr(0)
    try:
        tty.setcbreak(0)
        sys.stdout.write("\x1b[?25l\x1b[2J")
        run()
    except KeyboardInterrupt:
        pass
    except (Exception, SystemExit) as e:
        draw((RED + BOLD, "Something went wrong."), ("", str(e) or type(e).__name__), "", (DIM, "any key: close"))
        key(120)
    finally:
        termios.tcsetattr(0, termios.TCSADRAIN, old)
        sys.stdout.write("\x1b[?25h")
        sys.stdout.flush()
        os._exit(0)      # do not wait for a speech model that is still loading


if __name__ == "__main__":
    main()
