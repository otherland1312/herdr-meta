"""Settings, folders and the call to herdr."""
import hashlib
import json
import os
import subprocess
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "meta"
PREFIX = "(By voice, through meta) "      # so that the session expects words that were heard wrongly
TYPED = "(Through meta) "
DEFAULTS = {
    "home": "~/.local/share/herdr-meta",  # the folder of the meta session: its lists and its log
    "agent": "claude",                    # the program that meta runs in: any kind that herdr can start
    "model": "",                          # the model of meta. Empty: sonnet for Claude Code, else what the agent has as default
    "delivery": "type",                   # type: write into the input box. message: use the message system of the agent, if it has one
    "agent_args": [],                     # more arguments for the start of the agent
    "speech_model": "auto",               # auto: large-v3-turbo on a graphics card, small on the processor
    "speech_command": "",                 # your own speech recognition: a command that gets a WAV file and prints the text
    "language": "auto",                   # auto, or a code such as "en" or "de"
    "recorder": "",                       # empty: arecord, parecord, rec or ffmpeg, whichever is there
    "live": True,                         # show the words while you speak
}


def config_file():
    folder = os.environ.get("HERDR_PLUGIN_CONFIG_DIR")
    base = os.environ.get("XDG_CONFIG_HOME") or "~/.config"
    return Path(folder or f"{base}/herdr/plugins/config/herdr-meta").expanduser() / "config.toml"


def settings():
    """@relation(R-SET-5, R-MOD-3, R-SEND-6, scope=function)"""
    path, own = config_file(), {}
    if path.exists():
        own = tomllib.loads(path.read_text())
        if unknown := set(own) - set(DEFAULTS):
            raise ValueError(f"{path}: unknown setting {', '.join(sorted(unknown))}")
    if own.get("delivery", "type") not in ("type", "message"):
        raise ValueError(f'{path}: delivery is "type" or "message"')
    return DEFAULTS | own


def home():
    """@relation(R-SET-2, scope=function)"""
    return Path(os.environ.get("HERDR_META_HOME") or settings()["home"]).expanduser()


def state_file(name):
    """Between the window and the hook. Each herdr session has its own meta, and so its own file."""
    key = hashlib.sha256(os.environ.get("HERDR_SOCKET_PATH", "").encode()).hexdigest()[:8]
    return home() / "state" / f"{name}-{key}.json"


def herdr(*args, timeout=20):
    """Exit code and text of a herdr command."""
    r = subprocess.run([os.environ.get("HERDR_BIN_PATH", "herdr"), *map(str, args)],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout or r.stderr).strip()


def result(*args):
    """The result of a herdr command that answers with JSON, or None when it failed."""
    code, out = herdr(*args)
    return None if code else json.loads(out)["result"]


def meta_status():
    """idle, working, blocked, done or unknown. None when the meta session does not run."""
    r = result("agent", "get", NAME)
    return r and r["agent"]["agent_status"]


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)


def say(name, text):
    """For the window: name is progress or reply.

    @relation(R-TALK-5, scope=function)
    """
    state_file(name).parent.mkdir(parents=True, exist_ok=True)
    write_json(state_file(name), {"time": time.time(), "text": text})


def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None
