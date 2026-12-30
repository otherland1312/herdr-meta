"""The words at once, while the user speaks: a small model that listens to a stream. It runs on the processor and knows only
English. What is sent comes from Whisper, which hears better and writes full stops."""
import hashlib
import os
import tarfile
import tempfile
import threading
import urllib.request
from pathlib import Path

NAME = "sherpa-onnx-nemo-streaming-fast-conformer-transducer-en-80ms-int8"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NAME}.tar.bz2"
SHA256 = "7bd33a914e93370a1ba9c2066d9e841bdcad8613fa2a00537c1ae15d851a14d8"
RATE = 16000


def folder():
    return Path(os.environ.get("XDG_CACHE_HOME") or "~/.cache").expanduser() / "herdr-meta" / NAME


def download():
    """Gets the model once, and takes it only when it is exactly the known file.

    @relation(R-PRIV-3, scope=function)
    """
    if folder().exists():
        return
    folder().parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder().parent) as tmp:
        file, known = Path(tmp, "model"), hashlib.sha256()
        with urllib.request.urlopen(URL, timeout=30) as web, open(file, "wb") as f:      # noqa: S310  a fixed https address
            while part := web.read(1 << 20):
                known.update(part)
                f.write(part)
        if known.hexdigest() != SHA256:
            raise RuntimeError("The model for the live words is not the expected file, so it was not used.")
        with tarfile.open(file) as t:
            t.extractall(tmp, filter="data")      # noqa: S202  the content is known
        Path(tmp, NAME).rename(folder())


class Quick:
    """Loads in the background. Without the model it stays silent, and Whisper shows the words.

    @relation(R-TALK-2, R-TALK-8, R-PRIV-1, scope=class)
    """

    def __init__(self):
        self.model, self.ready = None, threading.Event()

    def load(self):
        try:
            if folder().exists():
                from sherpa_onnx import OnlineRecognizer
                part = {n: str(folder() / f"{n}.int8.onnx") for n in ("encoder", "decoder", "joiner")}
                self.model = OnlineRecognizer.from_transducer(tokens=str(folder() / "tokens.txt"), num_threads=2,
                                                              decoding_method="greedy_search", **part)
        except Exception:      # the words then come from Whisper, more slowly
            self.model = None
        self.ready.set()

    def listen(self):
        """A function that takes the recording so far and gives its words."""
        stream, done = self.model.create_stream(), 0

        def words(pcm):
            nonlocal done
            import numpy as np
            if len(pcm) > done:
                stream.accept_waveform(RATE, np.frombuffer(pcm[done:], np.int16).astype(np.float32) / 32768)
                done = len(pcm)
            while self.model.is_ready(stream):
                self.model.decode_stream(stream)
            return self.model.get_result(stream).split()
        return words
