"""OpenCode. Like any other agent, with permissions for the commands of meta, and with messages through its own server."""
import json
import subprocess

from ..config import ROOT
from .other import Other


class Agent(Other):
    """@relation(R-MOD-1, scope=class)"""
    own_files = ("opencode.json",)

    def messages_by(self, a):
        return "program" if a["sid"] else None      # herdr knows the session when its OpenCode integration is installed

    def message(self, a, text):
        """Puts the text into the queue of the session. Returns what went wrong, or None.

        @relation(R-SEND-6, scope=function)
        """
        try:
            r = subprocess.run(["opencode", "api", "session.prompt", "--param", f"sessionID={a['sid']}", "--data",
                                json.dumps({"text": text})], capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            return "OpenCode did not answer in time. The message may have arrived. Do not send again; tell the user to look."
        except OSError as e:
            return f"the program opencode does not start: {e}"
        return f"OpenCode did not take the message: {(r.stdout or r.stderr).strip()[:200]}" if r.returncode else None

    def first(self, text):
        return ["--prompt", text]

    def prepare(self, folder, model):
        """@relation(R-PRIV-2, scope=function)"""
        super().prepare(folder, model)
        rights = json.loads((ROOT / "home" / "opencode.json").read_text())
        if model:
            rights["model"] = model
        (folder / "opencode.json").write_text(json.dumps(rights, indent=2) + "\n")
