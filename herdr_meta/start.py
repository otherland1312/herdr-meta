"""Prepares the folder of the meta session and starts the session, or finds the one that is there."""
import fcntl
import shutil
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from .agents import of
from .config import NAME, ROOT, config_file, herdr, home, meta_status, result, settings

MARK = ".herdr-meta"      # says that the folder belongs to this program
YOURS = ("projects.md", "todo.md", "notes.md", "words.txt")


def prepare():
    """Rules and permissions are written anew, so that an update reaches them. The lists of the user stay.

    @relation(R-SET-2, R-LIST-1, scope=function)
    """
    to, own = home(), settings()
    agent = of(own["agent"])
    if not (to / MARK).exists():
        if there := [n for n in (agent.rules, "bin", *agent.own_files) if (to / n).exists()]:
            raise RuntimeError(f"{to} has its own {there[0]}. Choose another home, so that nothing of yours is replaced.")
        to.mkdir(parents=True, exist_ok=True)
        (to / MARK).write_text("This folder belongs to the herdr plugin herdr-meta.\n")
    (to / "state").mkdir(exist_ok=True)
    link = to / "bin"
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        raise RuntimeError(f"{link} is not from herdr-meta. Move it away.")
    link.symlink_to(ROOT / "bin")
    agent.prepare(to, own["model"] or agent.model)
    for name in YOURS:
        if not (to / name).exists():
            shutil.copyfile(ROOT / "home" / name, to / name)
    return to


def restored(folder):
    """After a restart herdr brings the session back, but without its name.

    @relation(R-SET-3, scope=function)
    """
    kind = settings()["agent"]
    for a in (result("agent", "list") or {"agents": []})["agents"]:
        if a.get("agent") == kind and not a.get("name") and Path(a.get("cwd") or "/").resolve() == folder.resolve():
            return a["pane_id"]
    return None


@contextmanager
def alone():
    """Only one program at a time may start meta.

    @relation(R-SET-3, scope=function)
    """
    config_file().parent.mkdir(parents=True, exist_ok=True)
    with open(config_file().parent / "start.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def start():
    """The status of the meta session, which runs afterwards.

    @relation(R-SET-3, R-MOD-1, scope=function)
    """
    with alone():
        if status := meta_status():
            return status
        folder = prepare()
        if pane := restored(folder):
            herdr("agent", "rename", pane, NAME)
            return meta_status()
        made = result("workspace", "create", "--label", NAME, "--cwd", folder, "--no-focus")
        if not made:
            raise RuntimeError("herdr could not make a workspace for meta.")
        time.sleep(1)      # the shell needs a moment until it takes a command
        own = settings()
        more = [*of(own["agent"]).arguments(NAME), *own["agent_args"]]
        code, out = herdr("agent", "start", NAME, "--kind", own["agent"], "--pane", made["root_pane"]["pane_id"],
                          "--timeout", "60000", *(["--", *more] if more else []), timeout=70)
        status = meta_status()
        if code and not status:
            herdr("workspace", "close", made["root_pane"]["pane_id"].split(":")[0])
            raise RuntimeError(f"meta did not start: {out[:300]}")
        return status


def restore():
    """When herdr starts: an update may have moved the plugin, and the session has lost its name. Starts nothing new.

    @relation(R-SET-2, R-SET-3, scope=function)
    """
    if (home() / MARK).exists():
        folder = prepare()
        if meta_status() is None and (pane := restored(folder)):
            herdr("agent", "rename", pane, NAME)


if __name__ == "__main__":
    try:
        print(restore() or "restored" if "--restore" in sys.argv else f"meta: {start()}")
    except RuntimeError as e:
        sys.exit(str(e))
