"""Hook of Claude Code in the session meta: its last words go to the window, and it may send only what was checked."""
import json
import re
import sys
import time

from .agents import of
from .config import read_json, say, state_file, write_json
from .sessions import record

FRESH = 60      # seconds. An older check says nothing about the session now


def checked():
    return read_json(state_file("checked")) or {}


def may_send(d):
    """Only the message that bin/meta send has checked, word for word, and only once.

    @relation(R-SEND-1, R-SEND-6, scope=function)
    """
    c, asked = checked(), d["tool_input"]
    right = (c and not c.get("used") and time.time() - c["time"] < FRESH and asked.get("to") == c["to"]
             and asked.get("message", "").strip() == c["text"].strip())
    if right:
        write_json(state_file("checked"), c | {"used": True})
    why = "It was checked." if right else "NOT DONE: run bin/meta send first, then send exactly the message that it prints, once."
    return {"permissionDecision": "allow" if right else "deny", "permissionDecisionReason": why}


def was_sent(d):
    """@relation(R-SEND-1, R-SEND-5, R-SEND-6, scope=function)"""
    c, answer = checked(), d.get("tool_response")
    if re.search(r'"success\\*": *false', json.dumps(answer)):      # the answer is JSON, or a text with JSON in it
        return {"additionalContext": "NOT DONE. Tell the user why. Do not send it again."}
    t = c["session"]
    seen = of("claude").arrived(t, c["text"], c["before"], message=True)
    record(t, c["text"], seen, "message")
    return {"additionalContext": f"SENT to {t['pane_id']} {t['title']}, and it arrived." if seen else
            f"SENT to {t['pane_id']} {t['title']}, but it is not in the conversation. The session may hold it until the user "
            "agrees there. Do not send again; tell the user to look."}


if __name__ == "__main__":
    d = json.load(sys.stdin)
    event = d["hook_event_name"]
    if event == "Stop":
        say("reply", d.get("last_assistant_message") or "Done.")
    elif d.get("tool_name") == "SendMessage":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event} | (may_send if event == "PreToolUse" else was_sent)(d)}))
