"""Who waits for the user, with the last question or sentence of each. No model is asked, so it is there at once."""
import re
import threading

from .agents.other import Other
from .config import herdr
from .sessions import agents, arrived, fmt, waiting
from .width import columns, cut, pad, wrap

MOST = 5
RED, GREEN, YELLOW, BOLD, DIM, END = "\x1b[31m", "\x1b[32m", "\x1b[33m", "\x1b[1m", "\x1b[2m", "\x1b[0m"


def gist(text):
    """The last question in the last sentences, else the last sentence. A very short one gets the sentence before it."""
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)                       # links
    text = re.sub(r"^\s*(?:[-*>#●⏺•]+|\d+\.)\s+|[*`]|^\s*\|.*\|\s*$", "", text, flags=re.M)      # signs of Markdown, and tables
    said = [s for line in text.splitlines() for s in re.split(r"(?<=[.!?…])\s+(?=[^a-zäöü])", line.strip())]
    said = [s for s in said if re.search(r"\w", s)]
    if not said:
        return ""
    i = next((i for i in range(len(said) - 1, max(-1, len(said) - 6), -1) if said[i].endswith("?")), len(said) - 1)
    return " ".join(said[i - 1 if len(said[i]) < 30 and i else i: i + 1])


def asked(screen):
    """The question of a dialog. “Do you want to proceed?” says little, so what it is about comes first."""
    lines = [x for x in (line.strip(" │┃|●⏺•\t") for line in screen.splitlines()) if x]
    i = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].endswith("?")), None)
    if i is None:
        return ""
    if not re.match(r"(do you want|would you like|allow|proceed)", lines[i], re.I):
        return lines[i]
    top = max((n + 1 for n in range(i) if re.match(r"[─━═╭╌]{5}", lines[n])), default=max(0, i - 3))
    about = [x for x in lines[top:i] if re.search(r"\w", x)][:2]
    return ": ".join([*about, lines[i]] if len(about) < 2 else about)


def last_words(a):
    """@relation(R-SES-5, scope=function)"""
    if a["agent_status"] == "blocked" and (question := asked(a["about"].screen(a["pane_id"]))):
        return question
    said = a["about"].messages(a) or Other.messages(a["about"], a)      # without a file, what stands on its screen
    return gist(next((text for role, text in reversed(said) if role != "user"), ""))


class Glance:
    """The list for the window. It is read in the background, so that the recording never has to wait.

    @relation(R-SES-5, scope=class)
    """

    def __init__(self):
        self.rows, self.stop = None, threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self.stop.is_set():
            try:
                rows = waiting(agents())
            except (Exception, SystemExit):      # herdr does not answer. The next try comes soon
                self.stop.wait(1)
                continue
            for a in rows[:MOST]:
                a["title"] = a["own"] or a["title"]
                try:
                    a["words"] = last_words(a)
                except Exception:      # a session that cannot be read still stands in the list
                    a["words"] = ""
            self.rows = rows
            self.stop.wait(3)

    def lines(self, width, room):
        """At most so many lines. Two for each session when there is room."""
        rows = (self.rows or [])[: max(0, min(MOST, room - 3))]
        if not rows:
            return []
        more = len(self.rows) - len(rows)
        each = 2 if 2 * len(rows) + 3 <= room else 1
        name = min(24, max(columns(a["title"]) for a in rows))
        keys = "1" if len(rows) == 1 else f"1 to {len(rows)}"
        out = [DIM + "─" * width + END, f"{BOLD}Waiting for you{END}{DIM}   {keys}: go there{END}"]
        times = any(a["age"] is not None for a in rows)
        for i, a in enumerate(rows, 1):
            sign = f"{RED}●{END}" if a["agent_status"] == "blocked" else f"{YELLOW}↺{END}" if a["kept"] else f"{GREEN}✓{END}"
            title = pad(cut(a["title"], name), name)
            wait = fmt(a["age"]) if a["age"] is not None else ""
            space = max(10, width - name - (14 if times else 6))
            said = a["words"]
            if columns(said) > space * each:      # then the question itself is more useful than the sentence before it
                said = re.split(r"(?<=[.!?…])\s+", said)[-1]
            words = wrap(said, space, max_lines=each, placeholder=" …") or [""]
            out.append(f"{i} {sign} {title}  {pad(words[0], space)} {DIM}{wait:>7}{END}")
            out += [" " * (name + 6) + w for w in words[1:]]
        return out + ([f"{DIM}+{more} more{END}"] if more > 0 else [])

    def go(self, key):
        """Shows the session with this number. False when there is none."""
        if not (key and key in "12345" and len(key) == 1) or int(key) > len(self.rows or []):
            return False
        a = self.rows[int(key) - 1]
        if herdr("agent", "focus", a["pane_id"])[0]:
            return False
        arrived(a)
        return True
