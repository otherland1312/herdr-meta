"""Tools for the meta session: list, peek at, message and jump to the herdr sessions.

meta sessions              every session: state, waiting time, folder, last request
meta peek TARGET [-n N]    last N messages of a session
meta send TARGET TEXT      put TEXT into a session (refused if it is asking something)
meta jump TARGET           show that session on screen
meta answer TEXT           the answer for the user, for agents without a hook
TARGET is a pane id (w3:p4) or the title. To peek and jump, a unique part of the title is enough.
"""
# Requirements: R-SES-1, R-SES-2, R-SES-3, R-SEND-1, R-SEND-2, R-SEND-3, R-SEND-4, R-SEND-5, R-TALK-5, R-MOD-2
import argparse
import json
import os
import sys
import time

from .agents import of
from .config import NAME, herdr, home, result, say

STATES = "blocked = asks the user something; done = finished, not looked at yet; idle = seen; working = busy"
PREFIX = "(By voice, through meta) "
RANK = {"blocked": 0, "done": 1, "unknown": 2, "idle": 3, "working": 4}


def doing(text):
    """For the window. Without the folder of meta, for example when a person tries a command, nobody has to know."""
    if (home() / "state").exists():
        say("progress", text)


def die(msg):
    sys.exit(f"NOT DONE: {msg}")


def agents():
    """All agents in herdr except meta itself."""
    found = result("agent", "list")
    if found is None:
        die("herdr does not answer")
    names, rows = {}, []
    for a in found["agents"]:
        if a.get("name") == NAME or a["pane_id"] == os.environ.get("HERDR_PANE_ID"):
            continue
        kind = a.get("agent") or "?"
        a["about"], a["sid"] = of(kind), (a.get("agent_session") or {}).get("value", "")
        if kind not in names:
            names[kind] = a["about"].names()
        more = names[kind].get(a["sid"], {})
        a["title"] = more.get("name") or a.get("terminal_title_stripped") or a.get("name") or kind
        a["own_status"], a["waiting_for"] = more.get("status"), more.get("waitingFor")
        active = a["about"].active(a)
        a["age"] = active and time.time() - active
        rows.append(a)
    return rows


def find(target, rows, exact=False):
    hit = [a for a in rows if a["pane_id"] == target]
    hit = hit or [a for a in rows if a["title"].lower() == target.lower()]
    if not exact:
        hit = hit or [a for a in rows if target.lower() in a["title"].lower()]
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
    doing("Looking at your sessions")
    rows = agents()
    rows.sort(key=lambda a: (RANK.get(a["agent_status"], 2), -(a["age"] or 0)))
    print(STATES)
    for a in rows:
        last = dict(a["about"].messages(a))      # the last text of each role
        extra = f" | says itself: {a['own_status']}" if a["own_status"] == "busy" and a["agent_status"] != "working" else ""
        extra += f" | waiting for: {a['waiting_for']}" if a["waiting_for"] else ""
        state = f"{a['agent_status']}, last activity {fmt(a['age'])} ago{extra}"
        print(f"\n{a['pane_id']} [{state}] {a['title']} ({a['about'].kind})\n"
              f"  folder: {a.get('foreground_cwd') or a.get('cwd')}")
        if "screen" in last:
            print(f"  its screen ends with: …{short(last['screen'][-400:], 400)}")
        else:
            print(f"  user last said: {short(last.get('user', ''), 160) or '?'}\n"
                  f"  it last said: …{short(last.get('assistant', '')[-220:], 220) or '?'}")


def cmd_peek(a):
    doing("Reading a session")
    t = find(a.target, agents())
    print(f"{t['pane_id']} {t['title']} [{t['agent_status']}]")
    for role, text in t["about"].messages(t)[-a.n:]:
        print(f"\n--- {role}\n{text[-3000:]}")
    if t["agent_status"] == "blocked":
        print("\n--- its screen now\n" + t["about"].screen(t["pane_id"])[-3000:])


def cmd_send(a):
    text = a.text.strip()
    if not text:
        die("empty message")
    if text[0] in "/!#":
        die("messages must not start with / ! or #")
    doing("Putting the message in")
    text = PREFIX + text.removeprefix(PREFIX)
    t = find(a.target, agents(), exact=True)
    pane, about, who = t["pane_id"], t["about"], f"{t['pane_id']} {t['title']}"
    if t["agent_status"] in ("blocked", "unknown") or t["waiting_for"]:
        die(f"{who} is showing a question or its state is unclear. The user must look at it.")
    if t["agent_status"] == "working" and not about.takes_when_busy:
        die(f"{who} is working. A message can only be sent when it is finished.")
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
    code, out = herdr("agent", "prompt", pane, text)
    if code:
        die(out)
    seen = about.arrived(t, text, before)
    log = home() / "state" / "sent.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a") as f:
        f.write(json.dumps({"time": time.strftime("%F %T"), "pane": pane, "title": t["title"],
                            "text": text, "confirmed": seen}, ensure_ascii=False) + "\n")
    state = "it is busy and will read it next" if t["agent_status"] == "working" else "it is starting on it"
    print(f"SENT to {who}: {state}" if seen else
          f"SENT to {who}, but arrival is not confirmed. Do not send again; tell the user to check.")


def cmd_answer(a):
    say("reply", a.text)
    print("The user sees it.")


def cmd_jump(a):
    doing("Going there")
    t = find(a.target, agents())
    code, out = herdr("agent", "focus", t["pane_id"])
    print(f"now showing {t['pane_id']} {t['title']}" if not code else out)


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
    q = s.add_parser("answer")
    q.add_argument("text")
    q.set_defaults(f=cmd_answer)
    q = s.add_parser("jump")
    q.add_argument("target")
    q.set_defaults(f=cmd_jump)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
