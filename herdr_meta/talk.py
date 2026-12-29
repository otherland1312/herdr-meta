"""The window behind the hotkey: record, show the words, give them to meta, show the answer."""
# Requirements: R-TALK-1, R-TALK-2, R-TALK-4, R-TALK-5, R-TALK-6, R-TALK-9, R-SES-4, R-SES-5, R-SET-6
import array
import codecs
import os
import re
import select
import subprocess
import sys
import termios
import threading
import time
import tty

from . import setup
from .agents import of
from .config import NAME, herdr, home, meta_status, read_json, result, settings, state_file
from .ears import LONGEST, RATE, Live, Recording, engine, installed, recorder
from .glance import Glance
from .quick import Quick
from .sessions import go_on
from .width import wrap

SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
BOLD, DIM, RED, CYAN, GREEN, YELLOW, END = "\x1b[1m", "\x1b[2m", "\x1b[31m", "\x1b[36m", "\x1b[32m", "\x1b[33m", "\x1b[0m"
F9, ENTER = "\x1b[20~", ("\r", "\n")
F10 = "\x1b[21~"
QUIET = 8      # seconds without work and without an answer, then something is wrong


class Closed(Exception):
    """The user closed the window."""


class NoVoice(Exception):
    """The user wants to install the speech recognition."""


typed, decode = [], codecs.getincrementaldecoder("utf-8")("replace").decode


def key(timeout):
    """The next key. Several can arrive at once, for example over SSH or when somebody types fast."""
    if not typed and select.select([0], [], [], timeout)[0]:
        got = os.read(0, 1024)
        typed.extend(re.findall(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1bO.|.", decode(got), re.S) if got else ["\x1b"])
    k = typed.pop(0) if typed else None
    return "esc" if k in ("\x1b", "\x03") else k


def spoken(settled, open_words, width, height):
    """The words so far: settled ones bright, the others dim. Of a long text the end."""
    n, out = len(settled.split()), []
    for line in wrap(f"{settled} {open_words}".strip(), width)[-height:] if height > 0 else []:
        out.append(line)
    skipped = len(f"{settled} {open_words}".split()) - sum(len(line.split()) for line in out)
    n = max(0, n - skipped)
    lines = []
    for line in out:
        words = line.split()
        bright, dim = words[:n], words[n:]
        n = max(0, n - len(words))
        lines.append(" ".join(bright) + (" " if bright and dim else "") + (DIM + " ".join(dim) + END if dim else ""))
    return lines


def draw(*lines):
    """Each line is (style, text), or a ready line. The last one names the keys, so it always stays."""
    size = os.get_terminal_size()
    width, out, last = max(20, size.columns - 4), [], 0
    for line in lines:
        last = len(out)
        if isinstance(line, str):
            out.append("  " + line)
            continue
        for part in line[1].split("\n"):
            out += [f"  {line[0]}{x}{END}" for x in wrap(part, width) or [""]]
    room = max(1, size.lines - 2)
    if len(out) > room:
        end = out[last:][:room]
        out = [*out[: max(0, room - len(end) - 1)], f"  {DIM}…{END}", *end][-room:]
    out = ["", *out]
    sys.stdout.write("\x1b[H" + "\r\n".join(x + "\x1b[K" for x in out) + "\x1b[J")
    sys.stdout.flush()


def names():
    """The user's own words and the names of the sessions, so that the speech model knows how to write them."""
    file = home() / "words.txt"
    lines = file.read_text().splitlines() if file.exists() else []
    own = [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    found = result("agent", "list") or {"agents": []}
    titles = [a.get("terminal_title_stripped") or "" for a in found["agents"] if a.get("name") != NAME]
    # the names that the user gave come first, because the model takes only so many words
    given = [r.get("label") or "" for kind in ("tab", "workspace") for r in (result(kind, "list") or {}).get(f"{kind}s", [])]
    more = [n[:40] for n in [*given, *titles] if n and not n.isdigit() and "--resume" not in n]
    return ", ".join(dict.fromkeys(own + more))


def listen(ears, quick, command, live_words, glance):
    """Records until Enter or F9. Gives the recording, and False when it ended in another way."""
    rec = Recording(command)
    live = Live(ears, rec.sound, quick)
    if live_words:
        live.thread.start()
    began, sent = time.monotonic(), False
    try:
        while time.monotonic() - began < LONGEST and not rec.ended.is_set():
            level = max(map(abs, array.array("h", rec.sound()[-3200:])), default=0)
            size = os.get_terminal_size()
            width = max(20, size.columns - 4)
            words = spoken(*live.text(), width, size.lines - 8)
            draw((RED + BOLD, f"● Listening  {int(time.monotonic() - began)}s"), (CYAN, "▮" * min(30, level // 500)), "",
                 *(words or [("", "")]), "", (DIM, "Enter or F9: send    Esc: cancel"),
                 *glance.lines(width, size.lines - 7 - max(1, len(words))))
            k = key(0.1)
            if glance.go(k):
                raise Closed
            if k == "esc":
                raise Closed
            if k == F9 or k in ENTER:
                sent = True
                break
    finally:
        rec.close()
        live.stop.set()
    if len(rec.pcm) < RATE // 5:
        raise RuntimeError("The microphone gave no sound. Check it with: arecord -d 3 test.wav")
    return live, sent


def spin(work, label, *below):
    """Runs work in the background and turns a circle until it is done."""
    box = {}

    def run():
        try:
            box["value"] = work()
        except Exception as e:
            box["error"] = e
    t = threading.Thread(target=run, daemon=True)
    t.start()
    i = 0
    while t.is_alive():
        draw((CYAN + BOLD, f"{SPIN[i % 10]} {label}"), "", *below)
        i += 1
        if key(0.1) == "esc":
            raise Closed
    if "error" in box:
        raise box["error"]
    return box["value"]


def since(name, began):
    d = read_json(state_file(name))
    return d["text"] if d and d["time"] >= began else None


def later(began):
    """The window is closed early. A program of its own waits for the answer, because herdr ends this one."""
    subprocess.Popen([sys.executable, "-P", "-m", "herdr_meta.talk", "--later", str(began)], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def notify(began):
    """Waits up to five minutes for the answer and shows it as a notification."""
    for _ in range(600):
        if text := since("reply", began):
            herdr("notification", "show", NAME, "--body", text[:240])
            return
        time.sleep(0.5)


def finish(*lines):
    """Shows the end of a request. True when the user wants to talk again."""
    draw(*lines, "", (DIM, "F9: again   F10: next that waits   o: meta   else: close"))
    k = key(120)
    if k == F10:
        herdr("notification", "show", NAME, "--body", go_on())
    if k == "o":
        program = os.environ.get("HERDR_BIN_PATH", "herdr")
        os.execvp(program, [program, "agent", "attach", NAME])
    return k == F9


def ask(text):
    """Gives the text to meta and waits for the answer."""
    said, i = (DIM, f"“{text}”"), 0
    while meta_status() == "working":      # so that the answer belongs to this request
        draw((CYAN + BOLD, f"{SPIN[i % 10]} meta is finishing something else"), "", said, "", (DIM, "Esc: do not send"))
        i += 1
        if key(0.3) == "esc":
            return finish((YELLOW + BOLD, "Not sent."), said)
    unsent = of(settings()["agent"]).draft(result("agent", "get", NAME)["agent"]["pane_id"])
    if unsent:
        return finish((YELLOW + BOLD, "Not sent. You have unsent text in meta: press o."), said, (DIM, f"There: {unsent[:200]}"))
    began = quiet = time.time()
    code, out = herdr("agent", "prompt", NAME, text)
    if code:
        return finish((RED + BOLD, "meta could not take this. It may be asking you something: press o."), said, (DIM, out[:200]))
    i = 0
    while True:
        if answer := since("reply", began):
            return finish(said, "", (GREEN + BOLD, "✓ meta"), ("", answer))
        if i % 10 == 9:
            status = meta_status()
            if status == "blocked":
                return finish((YELLOW + BOLD, "meta is asking you something: press o."), said)
            if status == "working":
                quiet = time.time()
            elif time.time() - quiet > QUIET:
                return finish((YELLOW + BOLD, "meta stopped without an answer: press o to look."), said)
        doing = since("progress", began) or "Working out where this goes"
        draw((CYAN + BOLD, f"{SPIN[i % 10]} {doing}"), "", said, "", (DIM, "Esc: close, and get a notification when it is done"))
        i += 1
        if key(0.1) == "esc":
            later(began)
            raise Closed


def start():
    """Starts meta in a program of its own, so that it gets ready also when the window is closed."""
    r = subprocess.run([sys.executable, "-P", "-m", "herdr_meta.start"], capture_output=True, text=True, start_new_session=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-400:] or "meta did not start.")


def warm():
    try:
        start()
    except RuntimeError:      # the second try, after the recording, reports it
        pass


def confirmed(text):
    """The recording ended by itself. Nobody may be there, so ask."""
    draw((YELLOW + BOLD, "The recording has ended. Send this?"), "", ("", text), "",
         (DIM, "Enter or F9: send    other keys: do not send"))
    k = key(600)
    return k == F9 or k in ENTER


def only_look(glance):
    """Without the speech recognition the window shows who waits."""
    while True:
        size = os.get_terminal_size()
        rows = glance.lines(max(20, size.columns - 4), size.lines - 4)
        draw(*(rows or [(BOLD, "Looking at your sessions" if glance.rows is None else "Nothing is waiting for you.")]), "",
             (DIM, "F10: next that waits    V: add the voice    Esc: close"))
        k = key(0.2)
        if k == "esc" or glance.go(k):
            raise Closed
        if k == F10:
            herdr("notification", "show", NAME, "--body", go_on())
            raise Closed
        if k in ("v", "V"):
            raise NoVoice


def run():
    own, glance = settings(), Glance()
    if not installed(own):
        only_look(glance)
    command = recorder(own["recorder"])
    ears = engine(own, names())
    threading.Thread(target=ears.load, daemon=True).start()
    quick = Quick() if own["live"] and own["language"] in ("auto", "en") else None
    if quick:
        threading.Thread(target=quick.load, daemon=True).start()
    if meta_status() is None:      # it starts while you speak
        threading.Thread(target=warm, daemon=True).start()
    again = True
    while again:
        live, sent = listen(ears, quick, command, own["live"], glance)
        settled = " ".join(live.text()).strip()
        text = spin(live.finish, "Writing down what you said", (DIM, settled))
        if not text:
            again = finish((YELLOW + BOLD, "I did not hear any words."))
            continue
        if not sent and not confirmed(text):
            return
        if meta_status() is None:
            spin(start, "Starting meta", (DIM, text))
        again = ask(text)


def main():
    os.environ.pop("HERDR_PANE_ID", None)      # the pane below counts too
    old = termios.tcgetattr(0)
    try:
        tty.setcbreak(0)
        sys.stdout.write("\x1b[?25l\x1b[2J")
        run()
    except (Closed, KeyboardInterrupt):
        pass
    except NoVoice:      # the setup asks if the user wants it
        termios.tcsetattr(0, termios.TCSADRAIN, old)
        sys.stdout.write("\x1b[?25h\x1b[2J\x1b[H")
        setup.main()
    except (Exception, SystemExit) as e:
        draw((RED + BOLD, "Something went wrong."), ("", str(e) or type(e).__name__), "", (DIM, "any key: close"))
        key(120)
    finally:
        termios.tcsetattr(0, termios.TCSADRAIN, old)
        sys.stdout.write("\x1b[?25h")
        sys.stdout.flush()
        os._exit(0)      # do not wait for a speech model that is still loading


if __name__ == "__main__":
    notify(float(sys.argv[2])) if sys.argv[1:2] == ["--later"] else main()
