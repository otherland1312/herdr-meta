"""Tools for the meta session: list, peek at, message and show the herdr sessions.

meta sessions              every session: state, waiting time, folder, last request
meta peek TARGET [-n N]    last N messages of a session
meta send TARGET TEXT      put TEXT into a session (refused if it is asking something)
meta new FOLDER            start a new session there: --space NAME, --tab NAME, --agent KIND, --text MESSAGE, --make
meta show WHAT             put it on the screen: a session, tab, workspace, file or web address
meta show FILE --in TARGET a file, from the folder of that session
meta show TITLE --text T   a longer text or table
meta computer              memory, processor, disks, graphics card, and the programs that use the most
meta next                  go to the next session that waits for the user
meta answer TEXT           the answer for the user, for agents without a hook
TARGET is a pane id (w3:p4) or the title. To peek and show, a unique part of the title is enough.
"""
import argparse
import json
import os
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path

from . import computer, new, show
from .agents import of
from .config import NAME, PREFIX, TYPED, herdr, home, read_json, result, say, settings, state_file, write_json

STATES = "blocked = asks the user something; done = finished, not looked at yet; idle = seen; working = busy"
RANK = {"blocked": 0, "done": 1, "unknown": 2, "idle": 3, "working": 4}
ROUND = 1800      # seconds. After such a break a new round begins


def doing(text):
    """For the window. Without the folder of meta, for example when a person tries a command, nobody has to know."""
    if (home() / "state").exists():
        say("progress", text)


def die(msg):
    sys.exit(f"NOT DONE: {msg}")


def agents(names=True):
    """All agents in herdr except meta. Without names it is faster, and the titles are those of herdr.

    @relation(R-MOD-2, scope=function)
    """
    found = result("agent", "list")
    if found is None:
        die("herdr does not answer")
    more_of, rows, own = {}, [], home().resolve()
    for a in found["agents"]:
        # while meta starts it has no name yet, but it is in its folder
        if a.get("name") == NAME or a["pane_id"] == os.environ.get("HERDR_PANE_ID") or Path(a.get("cwd") or "/").resolve() == own:
            continue
        kind = a.get("agent") or "?"
        a["about"], a["sid"] = of(kind), (a.get("agent_session") or {}).get("value", "")
        if names and kind not in more_of:
            more_of[kind] = a["about"].names()
        more = more_of.get(kind, {}).get(a["sid"], {})
        a["title"] = more.get("name") or a.get("terminal_title_stripped") or a.get("name") or kind
        a["own_status"], a["waiting_for"] = more.get("status"), more.get("waitingFor")
        a["address"] = more.get("address")
        active = a["about"].active(a)
        a["age"] = active and time.time() - active
        rows.append(a)
    own = own_names(rows) if names else {}
    for a in rows:
        a["own"] = own.get(a["pane_id"], "")
    return rows


def plain(text):
    """For comparing: small letters, and ü is always one character. File names on a Mac have two."""
    return unicodedata.normalize("NFC", text).casefold()


def find(target, rows, exact=False):
    """@relation(R-SEND-4, scope=function)"""
    hit, low = [a for a in rows if a["pane_id"] == target], plain(target)
    # title and tab in one step: when one session has the title and another the tab, nobody knows which one is meant
    hit = hit or [a for a in rows if low in (plain(a["title"]), plain(a["own"]))]
    if not exact:
        hit = hit or [a for a in rows if low in plain(f"{a['title']}\n{a['own']}")]
    if len(hit) != 1:
        die(f"{len(hit)} sessions match '{target}'. " + "; ".join(f"{a['pane_id']} {a['title']}" for a in hit))
    return hit[0]


def short(s, n):
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def fmt(sec):
    if sec is None:
        return "?"
    m = int(sec // 60)
    return f"{m}m" if m < 60 else f"{m // 60}h{m % 60:02d}m" if m < 1440 else f"{m // 1440}d{m % 1440 // 60}h"


def cmd_sessions(_):
    """@relation(R-SES-1, scope=function)"""
    doing("Looking at your sessions")
    rows = agents()
    waiting(rows)      # marks those that the user has kept
    rows.sort(key=lambda a: (RANK.get(a["agent_status"], 2), -(a["age"] or 0)))
    print(STATES)
    for a in rows:
        last = dict(a["about"].messages(a))      # the last text of each role
        extra = f" | says itself: {a['own_status']}" if a["own_status"] == "busy" and a["agent_status"] != "working" else ""
        extra += " | the user wants to come back to it" if a["kept"] else ""
        extra += f" | waiting for: {a['waiting_for']}" if a["waiting_for"] else ""
        state = f"{a['agent_status']}, last activity {fmt(a['age'])} ago{extra}"
        print(f"\n{a['pane_id']} [{state}] {a['title']} ({a['about'].kind})\n"
              f"  folder: {a.get('foreground_cwd') or a.get('cwd')}"
              + (f"\n  the user calls its tab: {a['own']}" if a["own"] else ""))
        if "screen" in last:
            print(f"  its screen ends with: …{short(last['screen'][-400:], 400)}")
        else:
            print(f"  user last said: {short(last.get('user', ''), 160) or '?'}\n"
                  f"  it last said: …{short(last.get('assistant', '')[-220:], 220) or '?'}")


def cmd_peek(a):
    """@relation(R-SES-2, scope=function)"""
    doing("Reading a session")
    t = find(a.target, agents())
    print(f"{t['pane_id']} {t['title']} [{t['agent_status']}]")
    for role, text in t["about"].messages(t)[-a.n:]:
        print(f"\n--- {role}\n{text[-3000:]}")
    if t["agent_status"] == "blocked":
        print("\n--- its screen now\n" + t["about"].screen(t["pane_id"])[-3000:])


def record(t, text, seen, how):
    """@relation(R-SEND-5, scope=function)"""
    log = home() / "state" / "sent.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a") as f:
        f.write(json.dumps({"time": time.strftime("%F %T"), "pane": t["pane_id"], "title": t["title"],
                            "text": text, "confirmed": seen, "how": how}, ensure_ascii=False) + "\n")


def message(text):
    """The message with the words in front that say how the user gave it.

    @relation(R-SEND-4, R-TALK-10, scope=function)
    """
    text = text.strip()
    if not text:
        die("empty message")
    if text[0] in "/!#":
        die("messages must not start with / ! or #")
    typed = (read_json(state_file("request")) or {}).get("typed")      # the window writes down how the user said it
    return (TYPED if typed else PREFIX) + text.removeprefix(PREFIX).removeprefix(TYPED)


def cmd_new(a):
    """@relation(R-SES-8, scope=function)"""
    text = message(a.text) if a.text is not None else ""
    doing("Starting a new session")
    try:
        pane, name, tab, state, given = new.start(a.folder, a.space, a.tab, a.agent, text, a.make)
    except new.Refused as e:
        die(str(e))
    if text:
        record({"pane_id": pane, "title": tab}, text, given, "new")
    print(f"STARTED {pane}: the tab {tab} in the space {name}. Do not start it again.")
    if state == "asks":
        print("It asks the user something first, usually if the folder is trusted. The user must answer there. "
              + ("The message comes after that by itself." if given else "The message is NOT in yet." if text else ""))
    elif text and not given:
        print("The message is NOT in. Look with peek before you send it.")


def cmd_send(a):
    """@relation(R-SEND-1, R-SEND-2, R-SEND-3, R-SEND-6, scope=function)"""
    text = message(a.text)
    doing("Putting the message in")
    t = find(a.target, agents(), exact=True)
    pane, about, who = t["pane_id"], t["about"], f"{t['pane_id']} {t['title']}"
    if t["agent_status"] in ("blocked", "unknown") or t["waiting_for"]:
        die(f"{who} is showing a question or its state is unclear. The user must look at it.")
    by = about.messages_by(t) if settings()["delivery"] == "message" else None
    if t["agent_status"] == "working" and not (by or about.takes_when_busy):
        die(f"{who} is working. A message can only be sent when it is finished.")
    if not by:      # a message does not touch the input box
        try:
            d = about.draft(pane)
        except RuntimeError as e:
            die(str(e))
        if d is None:
            die(f"no input box visible in {who}; it may be showing a dialog.")
        if d:
            die(f"the user has unsent text in {who}: '{short(d, 80)}'")
    before = about.mark(t)
    now = result("agent", "get", pane)      # the last look, directly before sending
    if not now or now["agent"]["agent_status"] in ("blocked", "unknown"):
        die(f"{who} has just begun to ask something.")
    if by == "meta":      # only the model has the tool. The hook compares its message with this one, and does the rest
        file = state_file("checked")
        file.parent.mkdir(parents=True, exist_ok=True)
        write_json(file, {"time": time.time(), "to": t["address"], "text": text, "before": before,
                          "session": {k: t[k] for k in ("pane_id", "title", "sid")}})
        print(f"CHECKED, NOT SENT YET. Now call the tool SendMessage once, with exactly this:\n"
              f"to: {t['address']}\nmessage: {text}")
        return
    if by == "program":
        if problem := about.message(t, text):
            die(problem)
        seen = True
    else:
        code, out = herdr("agent", "prompt", pane, text)
        if code:
            die(out)
        seen = about.arrived(t, text, before)
    record(t, text, seen, "message" if by else "type")
    state = "it is busy and will read it next" if t["agent_status"] == "working" else "it is starting on it"
    print(f"SENT to {who}: {state}" if seen else
          f"SENT to {who}, but arrival is not confirmed. Do not send again; tell the user to check.")


def cmd_answer(a):
    """@relation(R-TALK-5, scope=function)"""
    say("reply", a.text)
    print("The user sees it.")


def cmd_show(a):
    """@relation(R-SES-3, R-SHOW-1, scope=function)"""
    doing("Putting it on the screen")
    try:
        if a.text:
            print(show.text(a.target, a.text))
            return
        rows = agents()
        start = find(a.folder, rows) if a.folder else {}
        print(show.show(a.target, rows, start.get("foreground_cwd") or start.get("cwd")))
    except show.Unclear as e:
        die(str(e))


def cmd_computer(_):
    """@relation(R-SHOW-3, scope=function)"""
    doing("Looking at your computer")
    print(computer.state())


def own_names(rows):
    """The names that the user gave to tabs, by pane, when the session is the only one in its tab."""
    label = {t["tab_id"]: t.get("label") or "" for t in (result("tab", "list") or {}).get("tabs", [])}
    alone = Counter(a.get("tab_id") for a in rows)
    names = {a["pane_id"]: label.get(a.get("tab_id"), "") for a in rows if alone[a.get("tab_id")] == 1}
    return {pane: name for pane, name in names.items() if name and not name.isdigit()}


def kept():
    """{pane: the counter of its state}. These sessions wait although the user has seen them. The next work in one ends it."""
    return read_json(state_file("kept")) or {}


def keep(a, on=True):
    """Keeps a session in the list, or takes it out.

    @relation(R-SES-7, scope=function)
    """
    file, panes = state_file("kept"), kept()
    panes.pop(a["pane_id"], None)
    if on:
        panes[a["pane_id"]] = a.get("state_change_seq")
    file.parent.mkdir(parents=True, exist_ok=True)
    write_json(file, panes)


def arrived(a):
    """The user is at this session now. herdr then calls a finished one seen. When its last words are a question, it still waits.
    Gives these words.

    @relation(R-SES-7, scope=function)
    """
    from .glance import last_words  # the list needs this file too
    try:
        words = last_words(a)
    except Exception:      # a session that cannot be read is no reason to stop
        return ""
    if a["agent_status"] == "done" and words.endswith("?"):
        keep(a)
    return words


def waiting(rows):
    """Those that wait for the user: questions first, then the finished ones, then those that are kept, the longest wait first.

    @relation(R-SES-4, R-SES-5, R-SES-7, scope=function)
    """
    old = kept()
    for a in rows:
        a["kept"] = a["agent_status"] == "idle" and a["pane_id"] in old and old[a["pane_id"]] == a.get("state_change_seq")
    rows = [a for a in rows if a["agent_status"] in ("blocked", "done") or a["kept"]]
    return sorted(rows, key=lambda a: (RANK[a["agent_status"]], -(a["age"] or 0)))


def go_on():
    """Shows the next session that waits for the user, and says which one it is. Those that ask come first.

    A round is remembered: what was shown does not come again until all were shown, except when it asks something new.

    @relation(R-SES-4, scope=function)
    """
    rows = waiting(agents(names=False))
    file = state_file("round")
    old = read_json(file) or {}
    seen = old["seen"] if time.time() - old.get("time", 0) < ROUND else {}
    here = next((a for a in rows if a.get("focused")), None)
    if here:
        seen[here["pane_id"]] = here.get("state_change_seq")
    left = [a for a in rows if a["pane_id"] not in seen or seen[a["pane_id"]] != a.get("state_change_seq")]
    for i, a in enumerate(left):
        code, _ = herdr("agent", "focus", a["pane_id"])
        if code:      # closed in this moment
            continue
        seen[a["pane_id"]] = a.get("state_change_seq")
        file.parent.mkdir(parents=True, exist_ok=True)
        write_json(file, {"time": time.time(), "seen": seen})
        words = arrived(a)
        why = "asks you something" if a["agent_status"] == "blocked" else "still waits" if a["kept"] else "is finished"
        more = len(left) - i - 1
        return (f"{a['title']} {why}. " + (f"{more} more after this." if more else "This is the last one.")
                + (f" “{short(words, 150)}”" if words else ""))
    file.unlink(missing_ok=True)
    still = [a["title"] for a in rows if a["agent_status"] == "blocked" or a["kept"]]
    if still == [here and here["title"]]:
        return "Only the session in front of you is still waiting."
    return f"You have seen all. Still waiting: {', '.join(still)}." if still else "Nothing is waiting for you."


def later():
    """The key for the session in front: come back to it, or no longer.

    @relation(R-SES-7, scope=function)
    """
    a = next((a for a in agents(names=False) if a.get("focused")), None)
    if not a:
        return "There is no session in front of you."
    if a["agent_status"] == "blocked":
        return f"{a['title']} asks you something, so it waits anyway."
    if a["agent_status"] == "working":
        return f"{a['title']} is still working. It waits for you when it is finished."
    waits = any(x is a for x in waiting([a]))
    keep(a, not waits)
    return f"{a['title']} no longer waits." if waits else f"{a['title']} waits for you again. The same key takes it out."


def cmd_later(_):
    herdr("notification", "show", NAME, "--body", later())


def cmd_next(a):
    doing("Going to the next one")
    text = go_on()
    print(text)
    if a.tell:
        herdr("notification", "show", NAME, "--body", text)


def main(argv=None):
    p = argparse.ArgumentParser(prog="meta", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(required=True)
    s.add_parser("sessions").set_defaults(f=cmd_sessions)
    q = s.add_parser("peek")
    q.add_argument("target")
    q.add_argument("-n", type=int, default=6)
    q.set_defaults(f=cmd_peek)
    q = s.add_parser("send")
    q.add_argument("target")
    q.add_argument("text")
    q.set_defaults(f=cmd_send)
    q = s.add_parser("new")
    q.add_argument("folder")
    q.add_argument("--space")
    q.add_argument("--tab")
    q.add_argument("--agent", choices=sorted(new.KINDS), metavar="KIND")
    q.add_argument("--text")
    q.add_argument("--make", action="store_true")
    q.set_defaults(f=cmd_new)
    q = s.add_parser("answer")
    q.add_argument("text")
    q.set_defaults(f=cmd_answer)
    q = s.add_parser("show", aliases=["jump"])
    q.add_argument("target")
    q.add_argument("--in", dest="folder", metavar="SESSION")
    q.add_argument("--text")
    q.set_defaults(f=cmd_show)
    s.add_parser("computer").set_defaults(f=cmd_computer)
    s.add_parser("later").set_defaults(f=cmd_later)
    q = s.add_parser("next")
    q.add_argument("--tell", action="store_true")
    q.set_defaults(f=cmd_next)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
