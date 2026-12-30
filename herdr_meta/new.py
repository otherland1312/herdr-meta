"""Starts a new session: a tab in a space, an agent in a folder, and its first message."""
import re
import time
from pathlib import Path

from .agents import of
from .config import NAME, herdr, result, settings

# what herdr can start, from: herdr agent start --help
KINDS = set("pi claude codex gemini cursor devin agy cline omp mastracode opencode copilot kimi kiro droid amp grok hermes kilo "
            "qodercli qwen letta maki muse".split())


class Refused(Exception):
    """Nothing was started, and this is why."""


def space(name, plain):
    """The workspace with this name, or None when it must be made. Without a name the one in front.

    @relation(R-SES-8, scope=function)
    """
    found = [w for w in (result("workspace", "list") or {}).get("workspaces", []) if plain(w.get("label") or "") != NAME]
    if name and plain(name) == NAME:
        raise Refused("the space of meta is only for meta.")
    hits = [w for w in found if w.get("focused")] if not name else [
        w for w in found if name == w["workspace_id"] or plain(w.get("label") or "") == plain(name)]
    if len(hits) > 1:
        ids = ", ".join(w["workspace_id"] for w in hits)
        raise Refused(f"{len(hits)} spaces have the name '{name}'. Use one of the ids: {ids}")
    if not hits and not name:
        raise Refused("name a space. These are open: " + ", ".join(w.get("label") or w["workspace_id"] for w in found))
    return hits[0] if hits else None


def where(folder, make):
    """@relation(R-SES-8, scope=function)"""
    path = Path(folder).expanduser()
    if not path.is_absolute():
        raise Refused(f"give the whole path of the folder, not '{folder}'.")
    if path.exists() and not path.is_dir():
        raise Refused(f"{path} is a file.")
    if not path.exists() and not make:
        raise Refused(f"{path} does not exist. With --make it is made, when the user wants a new folder.")
    return path


def free_name(tab):
    """herdr wants a name for each agent it starts, and each name only once."""
    taken = {a.get("name") for a in (result("agent", "list") or {"agents": []})["agents"]} | {NAME}
    base = re.sub(r"[^a-z0-9]+", "-", tab.lower()).strip("-")[:24] or "session"
    return next(n for n in (base, *(f"{base}-{i}" for i in range(2, 1000))) if n not in taken)


def start(folder, name=None, tab=None, kind=None, text="", make=False):
    """Everything is checked before anything is made. Gives (pane, name of the space, name of the tab, state, is the text in?).

    @relation(R-SES-8, scope=function)
    """
    from .sessions import plain
    path, kind = where(folder, make), kind or settings()["agent"]
    about, to = of(kind), space(name, plain)
    if not about.installed():
        raise Refused(f"the program {kind} is not installed.")
    tab = tab or path.name or kind
    if to:
        for t in (result("tab", "list") or {}).get("tabs", []):
            if t["workspace_id"] == to["workspace_id"] and plain(t.get("label") or "") == plain(tab):
                raise Refused(f"the space {to.get('label')} already has a tab {tab}. Send to it, or give another --tab.")
    path.mkdir(parents=True, exist_ok=True)
    if to:
        made = result("tab", "create", "--workspace", to["workspace_id"], "--cwd", path, "--label", tab, "--no-focus")
    else:
        made = result("workspace", "create", "--label", name, "--cwd", path, "--no-focus")
        if made:
            herdr("tab", "rename", made["root_pane"]["tab_id"], tab)
    if not made:
        raise Refused("herdr could not make the tab.")
    pane = made["root_pane"]["pane_id"]
    time.sleep(1)      # the shell needs a moment until it takes a command
    # herdr passes the text through the shell, and refuses line breaks there
    first = about.first(" ".join(text.split())) if text else []
    code, out = herdr("agent", "start", free_name(tab), "--kind", kind, "--pane", pane, "--timeout", "45000",
                      *(["--", *first] if first else []), timeout=60)
    there = result("agent", "get", pane)
    if not there:
        herdr("pane", "close", pane)      # only what was made here
        raise Refused(f"{kind} did not start: {out[:300]}")
    state = there["agent"]["agent_status"]
    ready = not code and state != "blocked"
    given = bool(first)
    if text and not first and ready:      # this agent takes no text at its start
        given = not herdr("agent", "prompt", pane, text)[0]
    return pane, (to or {}).get("label") or name, tab, state if ready else "asks", given
