"""One invented session of the demo: looks like an agent, reports its state to herdr, and shows what it is told."""
import json
import os
import subprocess
import sys
import time

name, state, *lines = sys.argv[1:]
pane, seq = os.environ["HERDR_PANE_ID"], iter(range(1, 100))
BOX = "\x1b[2m" + "─" * 86 + "\x1b[0m"
SHOP = "(By voice, through meta) The articles in the shop should have a dark mode."
NEEDED = ("Two sessions wait for you.\n1. garden: may it delete the old photos (2 GB)?\n2. thesis: chapter 3 is finished. "
          "Shall it start with chapter 4?")


def report(s):
    subprocess.run(["herdr", "pane", "report-agent", "--source", "demo", "--agent", "claude", "--state", s,
                    "--seq", str(next(seq)), pane], capture_output=True)


def draw():
    print("\x1b[2J\x1b[H\n" + "\n\n".join("  " + x for x in lines) + f"\n\n  {BOX}\n  ❯ \n  {BOX}\x1b[A\x1b[5G", end="", flush=True)      # the cursor waits in the input box


def hook(**d):
    subprocess.run([sys.executable, "-m", "herdr_meta.hook"], input=json.dumps(d), text=True, check=True)


print(f"\x1b]0;{name}\x07", end="")
if state == "done":      # herdr calls it so when it was working and nobody has looked since
    report("working")
    time.sleep(0.3)
    state = "idle"
report(state)
draw()
for line in sys.stdin:
    text = line.replace("\x1b[200~", "").replace("\x1b[201~", "").strip()
    if not text:
        continue
    report("working")
    if name != "meta":
        lines += [f"\x1b[1m> {text}\x1b[0m", "\x1b[33m✻ Looking at the article page…\x1b[0m"]
        draw()
        continue
    hook(hook_event_name="PreToolUse", tool_input={"command": "bin/meta sessions"})
    time.sleep(2)
    if "needed" in text.lower():
        answer = NEEDED
    else:
        hook(hook_event_name="PreToolUse", tool_input={"command": "bin/meta send"})
        subprocess.run(["herdr", "agent", "prompt", "shop", SHOP], capture_output=True)
        time.sleep(1.2)
        answer = "I told shop: the articles should have a dark mode. It is starting on it."
    report("idle")
    hook(hook_event_name="Stop", last_assistant_message=answer)
