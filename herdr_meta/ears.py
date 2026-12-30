"""From the microphone to words, on this computer. The words come while you still speak.

English words come at once from a small model that listens to a stream (quick.py). Whisper cannot do that. For other languages
it reads the last seconds again and again, and a word counts as settled when two readings in a row agree on it. When the
recording gets long, its beginning is kept as it is. The text that is sent always comes from Whisper."""
import ctypes
import glob
import importlib.util
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import wave

RATE = 16000
WINDOW = 20      # seconds that are read again at most, before the beginning is kept
LONGEST = 300    # seconds of one recording
ROOM = 1500      # MiB that must be free on the graphics card
ON_CARD, ON_PROCESSOR = "large-v3-turbo", "small"
CHECK = 2.5      # seconds of speech until the language is checked
RECORDERS = [["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-"],
             ["parecord", "--raw", "--format=s16le", f"--rate={RATE}", "--channels=1"],
             ["rec", "-q", "-t", "raw", "-e", "signed", "-b", "16", "-r", str(RATE), "-c", "1", "-"],
             ["ffmpeg", "-v", "error", "-f", "avfoundation" if sys.platform == "darwin" else "pulse",
              "-i", ":default" if sys.platform == "darwin" else "default", "-ar", str(RATE), "-ac", "1", "-f", "s16le", "-"]]


def installed(own):
    """Can it hear? The speech recognition is not part of the small installation."""
    return bool(own["speech_command"] or importlib.util.find_spec("faster_whisper"))


def recorder(own=""):
    """The command that writes 16 bit mono sound to its output.

    @relation(R-MOD-3, scope=function)
    """
    if own:
        return ["sh", "-c", own]
    for r in RECORDERS:
        if shutil.which(r[0]):
            return r
    raise RuntimeError("No recorder found. Install alsa-utils (arecord), pulseaudio-utils (parecord), sox or ffmpeg.")


def card_has_room():
    """Is there an NVIDIA card with free memory? Trying a full one costs seconds.

    @relation(R-TALK-8, scope=function)
    """
    from ctranslate2 import get_cuda_device_count
    if not get_cuda_device_count():
        return False
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=3)
        return max(map(int, r.stdout.split())) > ROOM
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return True


class Ears:
    """Whisper. Loads in the background, on the graphics card when there is room.

    @relation(R-TALK-8, R-PRIV-1, scope=class)
    """
    again = True      # it may read the same sound again and again, for the live words

    def __init__(self, model="auto", language="auto", hotwords="", download=False):
        self.download = download      # only the setup may do that. Otherwise nothing goes to the internet.
        self.choice, self.language, self.hotwords = model, None if language == "auto" else language, hotwords
        self.model, self.device, self.error = None, None, None
        self.ready, self.lock = threading.Event(), threading.Lock()

    def load(self):
        try:
            try:
                if not card_has_room():
                    raise MemoryError
                self._load("cuda")
            except Exception:      # no NVIDIA card, no libraries, or no free memory
                self._load("cpu")
        except Exception as e:
            self.error = e
        self.ready.set()

    def _load(self, device):
        import numpy as np
        if device == "cuda":
            for lib in sorted(glob.glob(f"{sys.prefix}/lib/python3*/site-packages/nvidia/*/lib/*.so*")):
                try:
                    ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    continue
        from faster_whisper import WhisperModel
        name = self.choice if self.choice != "auto" else ON_CARD if device == "cuda" else ON_PROCESSOR
        try:
            model = WhisperModel(name, device=device, compute_type="int8_float16" if device == "cuda" else "int8",
                                 local_files_only=not self.download)
        except FileNotFoundError as e:
            raise RuntimeError(f"The speech model “{name}” is not here yet. Run the setup: "
                               "herdr plugin action invoke herdr-meta.setup") from e
        list(model.transcribe(np.zeros(RATE, np.float32), language="en")[0])      # the first reading is slow
        self.model, self.device = model, device

    def read(self, pcm):
        """[(text, end in seconds)] for each sentence or part of one."""
        import numpy as np
        self.ready.wait()
        if self.error:
            raise self.error
        audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
        with self.lock:
            try:
                return self._read(audio)
            except RuntimeError:
                if self.device != "cuda":
                    raise
                self._load("cpu")      # another program took the memory of the card
                return self._read(audio)

    def english(self, pcm):
        """False when the user surely speaks another language."""
        import numpy as np
        if self.language:
            return self.language == "en"
        with self.lock:
            language, sure, _ = self.model.detect_language(np.frombuffer(pcm, np.int16).astype(np.float32) / 32768)
        return language == "en" or sure < 0.6

    def _read(self, audio):
        parts, _ = self.model.transcribe(audio, language=self.language, beam_size=5 if self.device == "cuda" else 1,
                                         vad_filter=True, condition_on_previous_text=False, hotwords=self.hotwords or None)
        return [(p.text.strip(), p.end) for p in parts if p.text.strip()]


class Own:
    """The speech recognition of the user: any program that gets a WAV file as its last argument and prints the text.

    @relation(R-MOD-3, scope=class)
    """
    again, device = False, "own"      # nobody knows what a reading costs, so it reads only once

    def __init__(self, command, language):
        self.command, self.language, self.error, self.ready = shlex.split(command), language, None, threading.Event()

    def load(self):
        if not shutil.which(self.command[0]):
            self.error = RuntimeError(f"The program {self.command[0]} from speech_command was not found.")
        self.ready.set()

    def english(self, pcm):
        return True      # the quick words come only when the language is auto or en

    def read(self, pcm):
        self.ready.wait()
        if self.error:
            raise self.error
        with tempfile.TemporaryDirectory(prefix="herdr-meta-") as tmp:
            file = os.path.join(tmp, "speech.wav")
            with wave.open(file, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(RATE)
                w.writeframes(pcm)
            r = subprocess.run([*self.command, file], capture_output=True, text=True, timeout=300)
        if r.returncode:
            raise RuntimeError(f"speech_command failed: {(r.stderr or r.stdout).strip()[-300:]}")
        return [(r.stdout.strip(), len(pcm) / RATE / 2)] if r.stdout.strip() else []


def engine(own, words="", download=False):
    """The speech recognition that the settings ask for.

    @relation(R-MOD-3, scope=function)
    """
    if own["speech_command"]:
        return Own(own["speech_command"], own["language"])
    return Ears(own["speech_model"], own["language"], words, download)


def same(a, b):
    """How many words at the start of both are the same, apart from case and signs."""
    n = 0
    for x, y in zip(a, b, strict=False):
        if x.strip(".,!?;:…").lower() != y.strip(".,!?;:…").lower():
            break
        n += 1
    return n


class Live:
    """The words of a recording that still grows.

    @relation(R-TALK-2, scope=class)
    """

    def __init__(self, ears, sound, quick=None):
        self.ears, self.sound, self.quick = ears, sound, quick      # sound() gives the recording so far
        self.fast = None      # words of the quick model, None when Whisper shows the words
        self.kept, self.start = [], 0            # words of the beginning, and the byte where the rest begins
        self.words, self.settled = [], 0
        self.stop, self.thread = threading.Event(), threading.Thread(target=self._run, daemon=True)

    def _run(self):
        if self.quick:
            self.quick.ready.wait()
            if self.quick.model:
                threading.Thread(target=self._run_quick, daemon=True).start()
        self.ears.ready.wait()
        if not self.ears.again:
            return
        size, checked = 0, False
        while not self.stop.is_set() and not self.ears.error:
            pcm = self.sound()
            if self.fast is not None and not checked:
                if len(pcm) < CHECK * RATE * 2:
                    self.stop.wait(0.1)
                    continue
                checked = True
                if not self.ears.english(pcm):
                    self.fast = None
            # beside the quick words Whisper only has to read when the recording gets long
            idle = self.fast is not None and len(pcm) - self.start < (WINDOW + 5) * RATE * 2
            if idle or len(pcm) - size < RATE * 2 * (0.4 if self.fast is None else 5):      # wait for new sound
                self.stop.wait(0.05)
                continue
            size, began = len(pcm), time.monotonic()
            try:
                self.step(pcm)
            except Exception:      # the last reading reports what is wrong
                return
            self.stop.wait(min(2, time.monotonic() - began))      # rest as long as it worked

    def _run_quick(self):
        words = self.quick.listen()
        self.fast = []
        while not self.stop.is_set() and self.fast is not None:
            new = words(self.sound())
            if self.fast is not None:      # the other thread may have found another language
                self.fast = new
            self.stop.wait(0.05)

    def step(self, pcm):
        """@relation(R-TALK-3, scope=function)"""
        parts = self.ears.read(pcm[self.start:])
        words = " ".join(t for t, _ in parts).split()
        self.settled, self.words = same(self.words, words), words
        if len(pcm) - self.start > WINDOW * RATE * 2 and len(parts) > 1:
            self.kept += " ".join(t for t, _ in parts[:-1]).split()
            self.start += int(parts[-2][1] * RATE) * 2
            self.words, self.settled = parts[-1][0].split(), 0

    def text(self):
        """(settled words, words that may still change)"""
        if (fast := self.fast) is not None:
            return " ".join(fast[:-1]), " ".join(fast[-1:])      # only the last word still grows
        words, n = self.words, self.settled
        return " ".join(self.kept + words[:n]), " ".join(words[n:])

    def finish(self):
        """All words, after the end of the recording.

        @relation(R-TALK-3, scope=function)
        """
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join()
        seen = " ".join(self.text()).split()
        text = [*self.kept, *" ".join(t for t, _ in self.ears.read(self.sound()[self.start:])).split()]
        # Whisper sometimes leaves out whole sentences. Then what the user saw is better.
        return " ".join(seen if len(text) < len(seen) * 0.6 else text)


class Recording:
    """The microphone, read in the background."""

    def __init__(self, command):
        self.pcm, self.ended = bytearray(), threading.Event()
        self.process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        start_new_session=True)      # so that close() ends all parts of a pipeline
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while len(self.pcm) < LONGEST * RATE * 2 and (chunk := self.process.stdout.read1(3200)):
            self.pcm += chunk
        self.ended.set()

    def sound(self):
        return bytes(self.pcm[: len(self.pcm) // 2 * 2])

    def close(self):
        try:
            os.killpg(self.process.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):      # it has ended already. A Mac says the second one
            pass
        self.thread.join(1)
        self.process.wait()
