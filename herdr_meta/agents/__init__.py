"""What the program must know about one kind of coding agent. One file for each kind. Agents without a file use other.py.

A new file NAME.py has a class Agent(Other) and changes only what is different. NAME is the name in herdr (herdr agent start
--help shows them). docs/agents.md explains it with an example."""
from importlib import import_module
from pathlib import Path

from .other import Other

KNOWN = {p.stem for p in Path(__file__).parent.glob("*.py")} - {"__init__", "other"}


def of(kind):
    """@relation(R-MOD-1, R-MOD-2, scope=function)"""
    return import_module(f".{kind}", __name__).Agent(kind) if kind in KNOWN else Other(kind)
