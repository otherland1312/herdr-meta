"""Shows the meta session itself in the floating pane, to type or to read.

@relation(R-TALK-7, scope=file)
"""
from .attach import attach
from .config import meta_status
from .start import start

if __name__ == "__main__":
    if meta_status() is None:
        print("Starting meta …")
        start()
    attach()
