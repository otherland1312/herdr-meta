"""Hook of Claude Code in the session meta: its last words are the answer for the window."""
# Requirements: R-TALK-5
import json
import sys

from .config import say

if __name__ == "__main__":
    d = json.load(sys.stdin)
    if d["hook_event_name"] == "Stop":
        say("reply", d.get("last_assistant_message") or "Done.")
