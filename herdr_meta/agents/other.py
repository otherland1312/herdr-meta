"""Any agent that herdr can start. All that is known about it comes from herdr: its state and its screen."""
import shutil
import time

from ..config import ROOT, herdr

ANSWER = """
## Your answer
The user does not see what you write here. At the end of every request run `bin/meta answer "TEXT"` once, with your answer.
"""


class Other:
    """@relation(R-MOD-1, R-MOD-2, scope=class)"""
    rules = "AGENTS.md"      # the file with rules that this agent reads in its folder
    own_files = ()           # further files that prepare() writes, so that nothing of the user is replaced
    model = ""               # the model for meta when the user names none
    takes_when_busy = False  # may a message be sent while it works?

    def __init__(self, kind):
        self.kind = kind

    # As a session that gets messages

    def names(self):
        """More about the sessions of this kind, by session id: {"name", "status", "waitingFor"}."""
        return {}

    def screen(self, pane):
        code, out = herdr("agent", "read", pane, "--source", "visible")
        return "" if code else "\n".join(line.rstrip() for line in out.splitlines() if line.strip())

    def messages(self, a):
        """[(role, text)], oldest first. The role is user, assistant or screen."""
        text = self.screen(a["pane_id"])
        return [("screen", text)] if text else []

    def active(self, a):
        """When something last happened, in seconds since 1970, or None when nobody knows."""
        return None

    def draft(self, pane):
        """Unsent text in the input box, None when there is no input box. Here nobody can know: it says that there is none."""
        return ""

    def mark(self, a):
        """What is there before a message is sent, for arrived()."""
        return self.screen(a["pane_id"])

    def arrived(self, a, text, before):
        """Did the message arrive? The screen shows its beginning, or the agent began to work.

        @relation(R-SEND-1, scope=function)
        """
        start = "".join(text.split())[:40]
        for _ in range(20):
            time.sleep(0.4)
            now = self.screen(a["pane_id"])
            if "".join(now.split()).count(start) > "".join(before.split()).count(start):
                return True
        return False

    def messages_by(self, a):
        """Who can send to this session with the message system of the agent: "program" (then there is a message()),
        "meta" (only the model has a tool for it) or None. Without one the text is typed.

        @relation(R-SEND-6, scope=function)
        """
        return None

    def first(self, text):
        """The arguments that give a new session its first message, or [] when this agent takes none. Then it is typed."""
        return []

    # As the session meta

    def prepare(self, folder, model):
        """Rules and permissions in the folder of meta."""
        self.write_rules(folder, ANSWER)

    def write_rules(self, folder, more=""):
        """The rules of this program, and those of the user from rules.local.md."""
        own = folder / "rules.local.md"
        text = (ROOT / "home" / "rules.md").read_text() + more
        (folder / self.rules).write_text(text + (f"\n## Rules of the user\n{own.read_text()}" if own.exists() else ""))

    def arguments(self, name):
        """For the start of the program."""
        return []

    def installed(self):
        return bool(shutil.which(self.kind))
