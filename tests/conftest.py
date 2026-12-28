import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class Herdr:
    def __init__(self, folder):
        self.folder, self.state = folder, {"agents": []}
        self.save()

    def save(self):
        (self.folder / "herdr.json").write_text(json.dumps(self.state))

    def add(self, pane, title, status="idle", talk=(), **more):
        path = self.folder / "claude" / "projects" / "-work" / f"id-{pane}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps({"type": r, "message": {"content": t}}) + "\n" for r, t in talk))
        self.state["agents"].append({"pane_id": pane, "terminal_title_stripped": title, "agent": "claude", "agent_status": status,
                                     "state_change_seq": 1,
                                     "agent_session": {"value": f"id-{pane}"}, "cwd": "/work", "transcript": str(path)} | more)
        self.save()
        return path

    def calls(self):
        p = self.folder / "calls.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


@pytest.fixture
def herdr(tmp_path, monkeypatch):
    for name in [n for n in os.environ if n.startswith("HERDR_")]:
        monkeypatch.delenv(name)
    (tmp_path / "none").mkdir()
    fake = tmp_path / "none" / "claude"      # the real one would list real sessions
    fake.write_text("#!/bin/sh\necho '[]'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake.parent}:{os.environ['PATH']}")
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    monkeypatch.setenv("FAKE_HERDR", str(tmp_path))
    monkeypatch.setenv("HERDR_BIN_PATH", str(ROOT / "tests" / "fake_herdr"))
    monkeypatch.setenv("HERDR_META_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HERDR_PLUGIN_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))      # no model for the quick words
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    from herdr_meta.agents import claude, other
    for module in (claude, other):
        monkeypatch.setattr(module, "time", SimpleNamespace(sleep=lambda s: None))
    return Herdr(tmp_path)
