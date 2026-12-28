"""Shows the meta session itself in the floating pane, to type or to read."""
# Requirements: R-TALK-7
import os

from .config import NAME, meta_status
from .start import start

if __name__ == "__main__":
    if meta_status() is None:
        print("Starting meta …")
        start()
    program = os.environ.get("HERDR_BIN_PATH", "herdr")
    os.execvp(program, [program, "agent", "attach", NAME])
