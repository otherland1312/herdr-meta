"""Claude Code. Its conversations are in files, its input box is known, and a hook reports the answers of meta."""
import json
import os
import re
import subprocess
import time
from collections import Counter
from pathlib import Path

from ..config import PREFIX, ROOT, TYPED, herdr, settings
from .other import Other


def projects():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude")).expanduser() / "projects"


def tail(path, size=4_000_000):
    with open(path, "rb") as f:
        f.seek(0, 2)
        n = f.tell()
        f.seek(max(0, n - size))
        lines = f.read().decode("utf-8", "replace").splitlines()
    for line in lines[1 if n > size else 0:]:
        try:
            yield json.loads(line)
        except ValueError:
            pass


def plain(line):
    return re.sub(r"\x1b\[[0-9;:]*m", "", line)


class Agent(Other):
    """@relation(R-MOD-1, scope=class)"""
    rules = "CLAUDE.md"
    own_files = (".claude/settings.json",)
    model = "sonnet"
    takes_when_busy = True      # it puts messages in a queue

    def names(self):
        try:
            r = subprocess.run(["claude", "agents", "--json"], capture_output=True, text=True, timeout=15)
            found = json.loads(r.stdout)
            count = Counter(c.get("name") for c in found)
            # the message system knows a session by its name, so the name must be the only one
            return {c["sessionId"]: c | {"address": count[c.get("name")] == 1 and c.get("name")} for c in found}
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            return {}

    def file(self, a):
        return next(projects().glob(f"*/{a['sid']}.jsonl"), None) if a["sid"] else None

    def active(self, a):
        path = self.file(a)
        return path and path.stat().st_mtime

    def messages(self, a):
        """@relation(R-SES-1, R-SES-2, scope=function)"""
        path, out = self.file(a), []
        if not path:
            return out
        for e in tail(path):
            if by_meta := self.from_meta(e):
                out.append(("user", by_meta))
                continue
            if e.get("type") not in ("user", "assistant") or e.get("isMeta") or e.get("isSidechain"):
                continue
            if e["type"] == "user" and (e.get("origin") or {}).get("kind", "human") != "human":
                continue
            c = (e.get("message") or {}).get("content")
            text = c if isinstance(c, str) else "\n".join(
                b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")
            text = re.sub(r"<system-reminder>.*?</system-reminder>", "", text, flags=re.S).strip()
            if text and not text.startswith(("<", "This session is being continued")):
                out.append((e["type"], text))
        return out

    def from_meta(self, e):
        """The text of a message that came from meta through the message system."""
        text = (e.get("message") or {}).get("content")
        if e.get("type") != "user" or (e.get("origin") or {}).get("kind") != "peer" or not isinstance(text, str):
            return None
        found = re.search(r"<cross-session-message[^>]*>\n(.*)\n</cross-session-message>", text, re.S)
        return found and found[1].startswith((PREFIX, TYPED)) and found[1]

    def draft(self, pane):
        """Text that stands in the input box and is not sent. Dim text is only a suggestion. None: there is no input box.

        @relation(R-SEND-3, scope=function)
        """
        code, out = herdr("pane", "read", pane, "--source", "visible", "--format", "ansi")
        if code:
            raise RuntimeError(f"cannot read the screen of {pane}: {out}")
        lines = out.splitlines()
        first = max((i for i, line in enumerate(lines) if plain(line).startswith("❯")), default=None)
        if first is None:
            return None
        end = next((i for i, line in enumerate(lines[first:], first) if plain(line).startswith("──")), first + 1)
        dim, text = False, ""
        for style, ch in re.findall(r"\x1b\[([0-9;:]*)m|(.)", " ".join(lines[first:end])):
            if ch:
                text += "" if dim else ch
            # colours may have a 2 in them, so they go first
            for part in [] if ch else re.sub(r"[34]8;(2;\d+;\d+;\d+|5;\d+)", "", style or "0").split(";"):
                dim = part == "2" or dim and part not in ("0", "22")
        return " ".join(text.replace("\xa0", " ").replace("❯", " ", 1).split())

    def mark(self, a):
        path = self.file(a)
        return path.stat().st_size if path else 0

    def messages_by(self, a):
        """@relation(R-SEND-6, scope=function)"""
        return "meta" if a.get("address") and settings()["agent"] == "claude" else None

    def arrived(self, a, text, before, message=False):
        """A message that the session holds back stands in the file too, but not as a <cross-session-message>.

        @relation(R-SEND-1, scope=function)
        """
        start = json.dumps(text.splitlines()[0][:60], ensure_ascii=False)[1:-1]
        for _ in range(20):
            time.sleep(0.4)
            if path := self.file(a):
                with open(path, "rb") as f:
                    f.seek(before)
                    new = f.read().decode("utf-8", "replace").splitlines()
                    if any(start in line and (not message or "<cross-session-message" in line) for line in new):
                        return True
        return False

    def first(self, text):
        return [text]      # it waits behind the question if the folder is trusted

    def prepare(self, folder, model):
        """@relation(R-PRIV-2, R-SEND-6, scope=function)"""
        self.write_rules(folder)
        rights = json.loads((ROOT / "home" / "claude.json").read_text())
        rights["model"] = model
        if settings()["delivery"] == "message":      # the hook lets only a checked message through
            rights["permissions"]["deny"].remove("SendMessage")
            hook = rights["hooks"]["Stop"][0]["hooks"]
            rights["hooks"] |= {when: [{"matcher": "SendMessage", "hooks": hook}] for when in ("PreToolUse", "PostToolUse")}
        (folder / ".claude").mkdir(exist_ok=True)
        (folder / ".claude" / "settings.json").write_text(json.dumps(rights, indent=2) + "\n")

    def arguments(self, name):
        return ["--name", name]
