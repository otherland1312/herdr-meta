"""OpenCode. Like any other agent, with permissions for the commands of meta."""
# Requirements: R-MOD-1, R-PRIV-2
import json

from ..config import ROOT
from .other import Other


class Agent(Other):
    own_files = ("opencode.json",)

    def prepare(self, folder, model):
        super().prepare(folder, model)
        rights = json.loads((ROOT / "home" / "opencode.json").read_text())
        if model:
            rights["model"] = model
        (folder / "opencode.json").write_text(json.dumps(rights, indent=2) + "\n")
