"""Puts something on the screen: a session, a tab, a workspace, a file, a web page or a longer text. It changes nothing.

show.py is also the program in the pane that opens for a file, a text or a question about a web address."""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from .config import herdr, home, result

# Only these go to the program of the desktop. It would run others, for example a .desktop file.
DESKTOP = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".html", ".htm", ".mp4", ".webm", ".mp3", ".wav", ".ogg"}
LOCAL = ("localhost", "127.0.0.1", "::1")


class Unclear(Exception):
    """Nothing or too much fits. The text says what."""


def desktop(what):
    """Opens a file or an address with the program that the desktop has for it."""
    program = "open" if sys.platform == "darwin" else "xdg-open"
    screen = program == "open" or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if not screen or not shutil.which(program):
        raise Unclear(f"there is no desktop here that could open {what}")
    subprocess.Popen([program, str(what)], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def pane(**what):
    """Opens this program in a pane over the others. When it is closed, everything is as before."""
    more = [x for k, v in what.items() for x in ("--env", f"HERDR_META_{k.upper()}={v}")]
    code, out = herdr("plugin", "pane", "open", "--plugin", "herdr-meta", "--entrypoint", "show", "--focus", *more)
    if code:
        raise Unclear(f"herdr could not open the pane: {out}")


def known(url, rows):
    """Does the address stand in a session or in a list of the user? Then meta did not make it up, and it carries nothing away.

    @relation(R-SHOW-2, scope=function)
    """
    texts = [f.read_text(errors="replace") for f in home().glob("*.md") if f.name not in ("CLAUDE.md", "AGENTS.md")]
    texts += [text for a in rows for _, text in a["about"].messages(a)]
    return any(re.search(re.escape(url) + r"(?![\w/?#&=%-])", t) for t in texts)


def web(url, rows):
    """@relation(R-SHOW-1, R-SHOW-2, scope=function)"""
    if not urlsplit(url).hostname:
        raise Unclear(f"{url} is not a web address")
    if urlsplit(url).hostname in LOCAL or known(url, rows):
        desktop(url)
        return f"opened {url} in the browser"
    pane(url=url)
    return f"{url} stands in no session, so a pane asks the user first"


def file(path):
    """@relation(R-SHOW-1, R-SHOW-2, scope=function)"""
    if path.is_dir():
        raise Unclear(f"{path} is a folder. Name a file in it")
    if path.suffix.lower() in DESKTOP:
        desktop(path)
        return f"opened {path} on the desktop"
    with open(path, "rb") as f:
        if b"\0" in f.read(8192):
            raise Unclear(f"{path} is not a text, and it is not a kind of file that is opened")
    pane(file=path)
    return f"now showing {path}"


def text(title, words):
    """A longer text or a table that does not fit into the small window.

    @relation(R-SHOW-1, scope=function)
    """
    path = home() / "state" / "page.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {title}\n\n{words}\n")
    pane(file=path)
    return "now showing the text"


def places(target):
    """Tabs and workspaces with this name: [(kind, id, label)]"""
    out = []
    for kind in ("tab", "workspace"):
        rows = (result(kind, "list") or {}).get(f"{kind}s", [])
        out += [(kind, r[f"{kind}_id"], r.get("label") or "") for r in rows]
    exact = [p for p in out if target.lower() in (p[1].lower(), p[2].lower())]
    return exact or [p for p in out if target.lower() in p[2].lower()]


def show(target, rows, folder=None):
    """Shows what target names and says what was done. rows are the sessions, folder is where a relative path begins.

    @relation(R-SHOW-1, R-SES-3, scope=function)
    """
    if re.match(r"https?://", target, re.I):
        return web(target, rows)
    path = Path(folder or home(), Path(target).expanduser())
    if path.exists() and ("/" in target or path.is_file()):
        return file(path.resolve())
    if "/" in target:
        raise Unclear(f"{path} does not exist")
    low = target.lower()
    hit = [a for a in rows if low in (a["pane_id"].lower(), a["title"].lower())] or [a for a in rows if low in a["title"].lower()]
    if len(hit) == 1:
        code, out = herdr("agent", "focus", hit[0]["pane_id"])
        if code:
            raise Unclear(out)
        return f"now showing {hit[0]['pane_id']} {hit[0]['title']}"
    others = [] if hit else places(target)
    if len(others) == 1 or len({o[0] for o in others}) == len(others) == 2:      # a workspace and its only tab often share a name
        kind, which, label = others[0]
        code, out = herdr(kind, "focus", which)
        if code:
            raise Unclear(out)
        return f"now showing the {kind} {label}"
    names = [f"{a['pane_id']} {a['title']}" for a in hit] + [f"{which} {label}" for _, which, label in others]
    raise Unclear(f"{len(names)} things match '{target}'. " + "; ".join(names))


def main():
    """In the pane."""
    if url := os.environ.get("HERDR_META_URL"):
        print(f"\n  meta wants to open this address. It stands in none of your sessions:\n\n  {ascii(url)[1:-1]}\n")
        if input("  Open it? [y/N] ").strip().lower() == "y":
            desktop(url)
        return
    path = os.environ["HERDR_META_FILE"]
    env = os.environ | {"LESSSECURE": "1", "LESSOPEN": ""}      # less may start no other program
    name = re.sub(r"[^\w .-]", "_", Path(path).name).replace(".", "\\.")      # a point has a meaning for less
    less = ["less", "-R", "-~", f"-Ps{name}   q\\: close   /\\: search"]
    if bat := shutil.which("bat") or shutil.which("batcat"):
        colours = subprocess.Popen([bat, "--color=always", "--style=plain", "--paging=never", "--", path], stdout=subprocess.PIPE)
        subprocess.run(less, stdin=colours.stdout, env=env)
    else:
        subprocess.run([*less, "--", path], env=env)


if __name__ == "__main__":
    try:
        main()
    except (Unclear, OSError) as e:
        input(f"\n  {e}\n\n  Enter: close ")
