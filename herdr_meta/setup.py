"""Checks what is needed, gets the speech model, and adds the keys when the user says yes."""
# Requirements: R-SET-4, R-SET-5
import array
import os
import sys
import time
import tomllib
from pathlib import Path

from . import quick
from .agents import of
from .config import config_file, herdr, home, settings
from .ears import ON_PROCESSOR, Recording, engine, recorder

KEYS = {"talk": "f9", "next": "f10", "open": "shift+f9"}
MARK = "# --- herdr-meta ---"


def herdr_config():
    if own := os.environ.get("HERDR_CONFIG_PATH"):
        return Path(own).expanduser()
    return Path(os.environ.get("XDG_CONFIG_HOME", "~/.config")).expanduser() / "herdr" / "config.toml"


def missing_keys(text):
    """The keys that are not bound yet, as text for config.toml. Raises when one is used for something else."""
    bound = tomllib.loads(text).get("keys", {}).get("command", [])
    out = ""
    for action, key in KEYS.items():
        if any(b.get("command") == f"herdr-meta.{action}" for b in bound):
            continue
        if used := next((b for b in bound if b.get("key") == key), None):
            raise ValueError(f"{key} is already used for: {used.get('command')}")
        out += f'\n[[keys.command]]\nkey = "{key}"\ntype = "plugin_action"\ncommand = "herdr-meta.{action}"\n'
    return out and f"\n{MARK}{out}"


def add_keys(path, addition):
    """Adds the keys, and takes the old file back when herdr does not accept the new one."""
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


def main():
    print("\n  meta: set up and check\n")
    own = settings()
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
    if not own["speech_command"]:
        print("  … Speech model. The first time it is downloaded, up to 2.2 GB", flush=True)
    ears = engine(own, download=True)
    ears.load()
    if ears.device == "cuda" and own["speech_model"] == "auto":      # for the day when the card is full
        from faster_whisper import download_model
        download_model(ON_PROCESSOR)
    good &= line(not ears.error, "Speech model", str(ears.error) if ears.error else
                 {"cuda": "on the graphics card", "cpu": "on the processor"}.get(ears.device, own["speech_command"]))
    if own["live"] and own["language"] in ("auto", "en"):
        try:
            quick.download()
            line(True, "Live words", "word by word in English")
        except (OSError, RuntimeError) as e:
            line(False, "Live words", f"{e}. They come from Whisper instead, more slowly.")
    path = herdr_config()
    try:
        addition = missing_keys(path.read_text() if path.exists() else "")
        if not addition:
            line(True, "Keys", "are set")
        else:
            print(f"\n  This would be added to {path}:\n{addition}")
            if input("  Add it? A copy of the old file is kept. [y/N] ").strip().lower() == "y":
                line(True, "Keys", f"added, old file: {add_keys(path, addition)}")
            else:
                line(True, "Keys", "not added")
    except (ValueError, RuntimeError) as e:
        good = line(False, "Keys", f"{e}. Choose other keys by hand, see the README.")
    if path.exists() and tomllib.loads(path.read_text()).get("ui", {}).get("toast", {}).get("delivery", "off") == "off":
        print('\n  Tip: herdr shows no notifications now. With delivery = "herdr" under [ui.toast] in its settings you see the\n'
              "  answer of meta also when you have closed the window.")
    print("\n  Ready. Press F9 in any pane and speak. F10 goes to the next session that waits." if good else
          "\n  Something is missing, see above.")
    print("  At its first start the agent may ask if you trust the folder of meta. Open meta and answer once.\n")
    if sys.stdin.isatty():
        input("  Enter: close ")
    return not good


if __name__ == "__main__":
    sys.exit(main())
