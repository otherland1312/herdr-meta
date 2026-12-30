"""The session meta itself in the window, with a line below it: speak into its field, and how to get out."""
import os
import pty
import re
import select
import signal
import struct
import sys
import termios
import tty
from fcntl import ioctl

from .agents import of
from .config import NAME, result, settings
from .dictate import Dictation
from .width import cut

# also in the longer forms that some programs switch on
F9, SHIFT_F9 = re.compile(rb"\x1b\[20(?:;1(?::1)?)?~"), re.compile(rb"\x1b\[20;2(?::1)?~|\x1b\[33~")
ESC = (b"\x1b", b"\x1b[27u")
LINE = "F9: speak    Shift+F9: close this window, meta goes on"
NO_FIELD = "meta shows a question, so there is no field for your words."


def field():
    """Can words be typed now? At a question they would be an answer.

    @relation(R-TALK-12, scope=function)
    """
    r = result("agent", "get", NAME)
    if not r or r["agent"]["agent_status"] in ("blocked", "unknown"):
        return False
    return of(settings()["agent"]).draft(r["agent"]["pane_id"]) is not None


def attach():
    """Runs herdr's own view in a terminal that is one line smaller. Comes back when the user closes it or the session ends.

    @relation(R-TALK-7, R-TALK-12, scope=function)
    """
    program = os.environ.get("HERDR_BIN_PATH", "herdr")
    pid, fd = pty.fork()
    if not pid:
        os.execvp(program, [program, "agent", "attach", NAME])
    old, size, shown, voice = termios.tcgetattr(0), None, None, Dictation()
    tty.setraw(0)
    try:
        while True:
            now = os.get_terminal_size()
            if now != size:
                size, shown = now, None
                ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", max(1, size.lines - 1), size.columns, 0, 0))
            ready = select.select([0, fd], [], [], 0.05)[0]
            if fd in ready:
                try:
                    out = os.read(fd, 65536)
                except OSError:
                    out = b""
                if not out:
                    return
                os.write(1, out)
                shown = None
            elif not ready:      # only when nothing comes, so that it never lands inside a sequence of the other program
                if words := voice.take():
                    if field():
                        os.write(fd, f"{words} ".encode())
                    else:
                        voice.note = NO_FIELD
                text = cut(voice.line(size.columns - 2) or LINE, size.columns - 2)
                if text != shown:
                    os.write(1, f"\x1b7\x1b[{size.lines};1H\x1b[0;7m {text}\x1b[K\x1b[0m\x1b8".encode())
                    shown = text
            if 0 in ready:
                keys = os.read(0, 65536)
                if not keys or SHIFT_F9.search(keys):
                    return
                if F9.search(keys) or voice.rec and keys == b"\r":
                    if voice.rec:
                        voice.end()
                    elif not voice.busy():
                        voice.begin()
                elif voice.busy():      # nothing goes to meta while the user speaks
                    if keys in ESC:
                        voice.cancel()
                else:
                    voice.note = ""
                    os.write(fd, keys)
    finally:
        voice.cancel()
        os.close(fd)      # this ends only the view
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        os.waitpid(pid, 0)
        # the other program may have left its own modes on: screen, mouse, paste, long key names
        sys.stdout.write("\x1b[?1049l\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l\x1b[?2004l\x1b[?1004l\x1b[<u\x1b[r\x1b[0m\x1b[?25h")
        sys.stdout.flush()
        termios.tcsetattr(0, termios.TCSADRAIN, old)
