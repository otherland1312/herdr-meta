"""Checks what is needed and adds the keys when the user says yes. The speech recognition comes only when the user wants it."""
import array
import importlib
import importlib.util
import os
import subprocess
import sys
import termios
import threading
import time
import tomllib
import tty
from pathlib import Path

from . import quick
from .agents import of
from .config import ROOT, config_file, herdr, home, settings
from .ears import ON_PROCESSOR, Recording, engine, installed, recorder

KEYS = {"later": "f7", "go": "f8", "talk": "f9", "next": "f10", "open": "shift+f9"}
MARK = "# --- herdr-meta ---"


def herdr_config():
    if own := os.environ.get("HERDR_CONFIG_PATH"):
        return Path(own).expanduser()
    return Path(os.environ.get("XDG_CONFIG_HOME", "~/.config")).expanduser() / "herdr" / "config.toml"


def missing_keys(text, actions=tuple(KEYS)):
    """The keys that are not bound yet, as text for config.toml. Raises when one is used for something else.

    @relation(R-SET-4, scope=function)
    """
    bound = tomllib.loads(text).get("keys", {}).get("command", [])
    out = ""
    for action in actions:
        key = KEYS[action]
        if any(b.get("command") == f"herdr-meta.{action}" for b in bound):
            continue
        if used := next((b for b in bound if b.get("key") == key), None):
            raise ValueError(f"{key} is already used for: {used.get('command')}")
        out += f'\n[[keys.command]]\nkey = "{key}"\ntype = "plugin_action"\ncommand = "herdr-meta.{action}"\n'
    return out and f"\n{MARK}{out}"


def add_keys(path, addition):
    """Adds the keys, and takes the old file back when herdr does not accept the new one.

    @relation(R-SET-4, scope=function)
    """
    old = path.read_text() if path.exists() else ""
    backup = path.with_name(f"config.toml.before-meta-{time.strftime('%Y%m%d-%H%M%S')}")
    path.parent.mkdir(parents=True, exist_ok=True)
    backup.write_text(old)
    path.write_text(old.rstrip("\n") + "\n" + addition)
    code, out = herdr("config", "check")
    if code:
        path.write_text(old)
        raise RuntimeError(f"herdr did not accept the new settings, so the old ones are back: {out}")
    herdr("server", "reload-config")
    return backup


def line(ok, what, more=""):
    print(f"  {'✓' if ok else '✗'} {what}{'  ' + more if more else ''}", flush=True)
    return ok


def press(text, keys=""):
    """Waits for one key, without Enter. Only these keys count, or any when there are none. What was typed before the question
    is thrown away: it was no answer to it."""
    if not sys.stdin.isatty():
        return input(text).strip().lower()[:1]
    print(text, end="", flush=True)
    old = termios.tcgetattr(0)
    try:
        tty.setcbreak(0)
        termios.tcflush(0, termios.TCIFLUSH)
        while (k := os.read(0, 1).decode("latin-1").lower()) and keys and k not in keys:
            pass
    finally:
        termios.tcsetattr(0, termios.TCSANOW, old)
    print(k if k.isprintable() else "", flush=True)
    return k


def wait(text, work):
    """Runs work and shows that it goes on. Without a window it only prints the text."""
    if not sys.stdin.isatty():
        print(f"  … {text}", flush=True)
        return work()
    t, began, i, old = threading.Thread(target=work, daemon=True), time.monotonic(), 0, termios.tcgetattr(0)
    try:
        tty.setcbreak(0)      # keys are not shown while nobody reads them
        t.start()
        while t.is_alive():
            print(f"\r  {'⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[i % 10]} {text}  {time.monotonic() - began:.0f} s", end="", flush=True)
            i += 1
            t.join(0.1)
    finally:
        termios.tcsetattr(0, termios.TCSANOW, old)
        print("\r\x1b[K", end="", flush=True)


def yes(question):
    return press(f"  {question} Press y or n: ", "yn") == "y"


def add_voice():
    """Installs the speech recognition, when the user wants it.

    @relation(R-SET-6, scope=function)
    """
    print("\n  Voice is not installed. With it you speak into the F9 window. Without it you type there.\n"
          "  It runs on this computer and needs about 1 GB, or 4.7 GB with an NVIDIA graphics card.\n"
          "  Everything else works without it, and you can add it later.\n")
    if not yes("Add voice now?"):
        return False
    if subprocess.run(["bash", ROOT / "scripts" / "build.sh", "speech"]).returncode:
        raise RuntimeError("The installation of the speech recognition stopped, see above. Run the setup again.")
    importlib.invalidate_caches()
    return True


def check_voice(own):
    """The agent, the microphone and the speech models. The first time they are downloaded.

    @relation(R-SET-5, scope=function)
    """
    there = of(own["agent"]).installed()
    good = line(there, f"The agent for meta: {own['agent']}", "" if there else "install it first, or set another agent")
    line(True, "Folder of meta", str(home()))
    line(True, "Settings", str(config_file()) + ("" if config_file().exists() else " (not there, so the defaults count)"))
    try:
        rec = Recording(recorder(own["recorder"]))
        time.sleep(1.5)
        rec.close()
        level = max(map(abs, array.array("h", rec.sound())), default=0)
        good &= line(level > 0, "Microphone", f"loudest {level * 100 // 32768} %" if level else "gives no sound")
    except RuntimeError as e:
        good = line(False, "Microphone", str(e))
    ears = engine(own, download=True)
    wait("Loading the speech model. The first time it is downloaded, up to 2.2 GB", ears.load)
    if ears.device == "cuda" and own["speech_model"] == "auto":      # for the day when the card is full
        from faster_whisper import download_model
        download_model(ON_PROCESSOR)
    good &= line(not ears.error, "Speech model", str(ears.error) if ears.error else
                 {"cuda": "on the graphics card", "cpu": "on the processor"}.get(ears.device, own["speech_command"]))
    if own["live"] and own["language"] in ("auto", "en") and importlib.util.find_spec("sherpa_onnx"):
        try:
            quick.download()
            line(True, "Live words", "word by word in English")
        except (OSError, RuntimeError) as e:
            line(False, "Live words", f"{e}. They come from Whisper instead, more slowly.")
    return good


def no_notifications(path):
    """@relation(R-SET-5, scope=function)"""
    try:
        return tomllib.loads(path.read_text()).get("ui", {}).get("toast", {}).get("delivery", "off") == "off"
    except (OSError, ValueError):      # there is no file, or the line about the keys has said what is wrong
        return False


def main():
    """@relation(R-SET-4, R-SET-5, R-SET-6, scope=function)"""
    print("\n  meta: set up and check\n")
    own, good = settings(), True
    path = herdr_config()
    try:
        addition = missing_keys(path.read_text() if path.exists() else "")
        if not addition:
            line(True, "Keys", "are set")
        else:
            print(f"\n  This would be added to {path}:\n{addition}")
            if yes("Add it? A copy of the old file is kept."):
                line(True, "Keys", f"added, old file: {add_keys(path, addition)}")
            else:
                line(True, "Keys", "not added")
    except (ValueError, RuntimeError) as e:
        good = line(False, "Keys", f"{e}. Choose other keys by hand, see the README.")
    except OSError as e:      # some systems write this file themselves, for example NixOS
        good = line(False, "Keys", f"The file cannot be changed ({e.strerror}). Add the lines above by hand.")
    voice = installed(own)
    try:
        voice = voice or add_voice()
        if voice:
            good &= check_voice(own)
    except RuntimeError as e:
        good = line(False, "Voice", str(e))
    if no_notifications(path):
        print('\n  Tip: herdr shows no notifications now. With delivery = "herdr" under [ui.toast] in its settings you see the\n'
              "  answer of meta also when you have closed the window, and F10 says how many sessions are left.")
    if not good:
        print("\n  Something is missing, see above.\n")
    elif voice:
        print("\n  Ready. Press F9 in any pane and speak. F10 goes to the next session that waits, F8 to one by its name.\n"
              "  At its first start the agent may ask if you trust the folder of meta. Open meta and answer once.\n")
    else:
        print("\n  Ready. F10 goes to the next session that waits, F8 to one by its name. F9 shows all that wait, and there\n"
              "  you can type a message for any session.\n"
              "  For the voice run this setup again.\n")
    if sys.stdin.isatty():
        press("  Any key: close ")
    return not good


if __name__ == "__main__":
    sys.exit(main())
