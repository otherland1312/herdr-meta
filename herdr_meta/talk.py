"""The window behind the hotkey: record, show the words, give them to meta, show the answer."""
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
from .attach import attach
from .config import NAME, herdr, meta_status, read_json, result, settings, state_file, write_json
from .dictate import load
from .ears import LONGEST, RATE, Live, Recording
from .glance import Glance
from .sessions import go_on
from .width import wrap

SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
BOLD, DIM, RED, CYAN, GREEN, YELLOW, END = "\x1b[1m", "\x1b[2m", "\x1b[31m", "\x1b[36m", "\x1b[32m", "\x1b[33m", "\x1b[0m"
F9, ENTER = "\x1b[20~", ("\r", "\n")
F10 = "\x1b[21~"
STAY = 600      # seconds that an answer stays when nobody touches a key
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
    """The words so far: settled ones bright, the others dim. Of a long text the end.

    @relation(R-TALK-2, scope=function)
    """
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


def draw(*lines, keep=1):
    """Each line is (style, text), or a ready line. The last ones (keep) always stay: the keys, and what is being typed."""
    size = os.get_terminal_size()
    width, out, last = max(20, size.columns - 4), [], 0
    for i, line in enumerate(lines):
        last = len(out) if i <= len(lines) - keep else last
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


def edit(line, k):
    """The typed line after this key."""
    return line[:-1] if k in ("\x7f", "\x08") else line + k if k and k != "esc" and k.isprintable() else line


def listen(ears, quick, command, live_words, glance, answer=None, send="send"):
    """Records until Enter or F9, or until the recording ends by itself. Who types needs no recording: without a command, without
    a sound, or simply because it is quiet here. Gives (recording, was it sent, typed text).

    @relation(R-TALK-1, R-TALK-2, R-TALK-6, R-TALK-10, R-SES-4, R-SES-5, scope=function)
    """
    rec = Recording(command) if command else None
    live = Live(ears, rec.sound, quick) if rec else None
    if live and live_words:
        live.thread.start()
    began, line = time.monotonic(), ""
    try:
        while True:
            size = os.get_terminal_size()
            width = max(20, size.columns - 4)
            over = rec and (rec.ended.is_set() or time.monotonic() - began > LONGEST)
            mute = not rec or over and len(rec.pcm) < RATE // 5
            if over and not mute and not line:
                return live, False, ""
            if line or mute:
                top = [(YELLOW, "The microphone gives no sound. You can type.")] if rec and mute else [
                    (CYAN + BOLD, "Type a message for one of your sessions")]
                words = wrap(line + "▏", width)[-max(1, size.lines - 8):]
                voice = "" if rec else "Tab: add the voice    "
                hint = f"Enter: {send}    Esc: cancel" if line else f"F10: next that waits    {voice}Esc: close"
            else:
                level = max(map(abs, array.array("h", rec.sound()[-3200:])), default=0)
                top = [(RED + BOLD, f"● Listening  {int(time.monotonic() - began)}s"), (CYAN, "▮" * min(30, level // 500))]
                words = spoken(*live.text(), width, size.lines - 8)
                hint = f"Enter or F9: {send}    Esc: cancel    You can also type"
            if answer:
                top = [(DIM, "meta: " + " ".join(answer.split())[-3 * width:]), "", *top]
            room = size.lines - 5 - len(top) - max(1, len(words)) - (3 if answer else 0)
            draw(*top, "", *(words or [""]), "", (DIM, hint), *glance.lines(width, room))
            k = key(0.1)
            if k == "esc" or not line and glance.go(k):
                raise Closed
            if k == F10 and not line:
                herdr("notification", "show", NAME, "--body", go_on())
                raise Closed
            if k == "\t" and not command:
                raise NoVoice
            if k == F9 or k in ENTER:
                if line.strip():
                    return live, True, line.strip()
                if not mute:
                    return live, True, ""
            line = edit(line, k)
    finally:
        if rec:
            rec.close()
            live.stop.set()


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
    """The window is closed early. A program of its own waits for the answer, because herdr ends this one.

    @relation(R-TALK-6, scope=function)
    """
    subprocess.Popen([sys.executable, "-P", "-m", "herdr_meta.talk", "--later", str(began)], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def notify(began):
    """Waits up to five minutes for the answer and shows it as a notification.

    @relation(R-TALK-6, scope=function)
    """
    for _ in range(600):
        if text := since("reply", began):
            herdr("notification", "show", NAME, "--body", text[:240])
            return
        time.sleep(0.5)


def in_front():
    """The pane of meta when it is the session in front of the user, below this window."""
    r = result("agent", "get", NAME)
    return r["agent"]["pane_id"] if r and r["agent"].get("focused") else None


def into_field(pane, text):
    """Puts the words where the user types to meta. The user sends them. False when there is no field.

    @relation(R-TALK-12, scope=function)
    """
    r = result("agent", "get", pane)
    if not r or r["agent"]["agent_status"] in ("blocked", "unknown") or of(settings()["agent"]).draft(pane) is None:
        return False
    return not herdr("pane", "send-text", pane, text + " ")[0]


def finish(*lines, look="look at meta"):
    """Shows the end of a request and stays open for the next one. Gives the typed text, True to speak, or False to close.

    @relation(R-TALK-1, R-TALK-11, scope=function)
    """
    line, end = "", time.monotonic() + STAY
    while time.monotonic() < end:
        width = max(20, os.get_terminal_size().columns - 4)
        below = wrap(line + "▏", width)[-4:] if line else [f"▏{DIM}Type an answer or something new{END}"]
        hint = "Enter: send    Esc: close" if line else f"F9: speak    Tab: {look}    F10: next that waits    Esc: close"
        below = [(f"{CYAN}›{END} " if n == 0 else "  ") + x for n, x in enumerate(below)]
        draw(*lines, "", *below, "", (DIM, hint), keep=len(below) + 3)
        k = key(1)
        if k:
            end = time.monotonic() + STAY
        if k == "esc":
            return False
        if k in ENTER and line.strip():
            return line.strip()
        if k == F9:
            return line.strip() or True
        if not line and k == F10:
            herdr("notification", "show", NAME, "--body", go_on())
            return False
        if not line and k == "\t":
            attach()
            return False
        line = edit(line, k)
    return False


def ask(text, typed=False):
    """Gives the text to meta and waits for the answer.

    @relation(R-TALK-4, R-TALK-5, R-TALK-6, scope=function)
    """
    file = state_file("request")
    file.parent.mkdir(parents=True, exist_ok=True)
    said, i = (DIM, f"“{text}”"), 0
    while meta_status() == "working":      # so that the answer belongs to this request
        draw((CYAN + BOLD, f"{SPIN[i % 10]} meta is finishing something else"), "", said, "", (DIM, "Esc: do not send"))
        i += 1
        if key(0.3) == "esc":
            return finish((YELLOW + BOLD, "Not sent."), said)
    unsent = of(settings()["agent"]).draft(result("agent", "get", NAME)["agent"]["pane_id"])
    if unsent:
        there = (DIM, f"There: {unsent[:200]}")
        return finish((YELLOW + BOLD, "Not sent. You have unsent text in meta: press Tab."), said, there)
    began = quiet = time.time()
    write_json(file, {"time": began, "typed": typed})
    code, out = herdr("agent", "prompt", NAME, text)
    if code:
        why = (RED + BOLD, "meta could not take this. It may be asking you something: press Tab.")
        return finish(why, said, (DIM, out[:200]), look="answer meta")
    i = 0
    while True:
        if answer := since("reply", began):
            return finish(said, "", (GREEN + BOLD, "✓ meta"), ("", answer))
        if i % 10 == 9:
            status = meta_status()
            if status == "blocked":
                asks = (YELLOW + BOLD, "meta is asking you something: press Tab to answer it there.")
                return finish(asks, said, look="answer meta")
            if status == "working":
                quiet = time.time()
            elif time.time() - quiet > QUIET:
                return finish((YELLOW + BOLD, "meta stopped without an answer: press Tab to look."), said)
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
    """The recording ended by itself. Nobody may be there, so ask.

    @relation(R-TALK-1, scope=function)
    """
    draw((YELLOW + BOLD, "The recording has ended. Send this?"), "", ("", text), "",
         (DIM, "Enter or F9: send    other keys: do not send"))
    k = key(600)
    return k == F9 or k in ENTER


def run():
    own, glance = settings(), Glance()
    command, ears, quick = load(own)
    if command and meta_status() is None:      # it starts while you speak
        threading.Thread(target=warm, daemon=True).start()
    front = in_front()
    again, last = True, read_json(state_file("reply")) or {"time": 0}
    answer = last["text"] if time.time() - last["time"] < STAY and last["text"].rstrip().endswith("?") else None      # still open
    while again:
        if isinstance(again, str):      # typed below the answer
            live, sent, typed = None, True, again
        else:
            live, sent, typed = listen(ears, quick, command, own["live"], glance, answer,
                                       "put it into the field" if front else "send")
        text = typed or spin(live.finish, "Writing down what you said", (DIM, " ".join(live.text()).strip()))
        if not text:
            again = finish((YELLOW + BOLD, "I did not hear any words."))
            continue
        if front and into_field(front, text):
            return
        front = None
        if not sent and not confirmed(text):
            return
        if meta_status() is None:
            spin(start, "Starting meta", (DIM, text))
        again = ask(text, bool(typed))
        answer = (read_json(state_file("reply")) or {}).get("text")


def main():
    """@relation(R-TALK-1, R-SET-6, scope=function)"""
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
