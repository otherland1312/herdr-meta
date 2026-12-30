"""Text in columns. A Chinese, Japanese or Korean character takes two of them, and then a line is longer than it seems."""
import textwrap
import unicodedata

FILL = "\ue000"      # stands for the second column while the text is measured


def wide(text):
    return "".join(c + FILL if unicodedata.east_asian_width(c) in "WF" else c for c in text)


def columns(text):
    return len(wide(text))


def wrap(text, width, **more):
    """@relation(R-TALK-2, scope=function)"""
    text = wide(text)
    return [line.replace(FILL, "") for line in textwrap.wrap(text, width - (FILL in text), **more)]


def cut(text, width):
    """At most so many columns, with … when something is missing."""
    text = wide(text)
    return (text if len(text) <= width else text[: width - 1 - (FILL in text)] + "…").replace(FILL, "")


def pad(text, width):
    return text + " " * (width - columns(text))
