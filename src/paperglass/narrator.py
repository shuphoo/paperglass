"""The built-in narrator: Kokoro, an open speech model that runs on this computer.

Nothing is bundled. The first time a narrator voice is used, Paperglass installs the
`kokoro-onnx` package with pip and downloads the model (about 205 MB) into its home folder.
After that it works offline, and every spoken line is cached on disk.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import io
import os
import site
import subprocess
import sys
import threading
import urllib.request
import wave

from . import config
from .llm import LLMError

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL = "kokoro-v1.0.fp16.onnx"
STYLES = "voices-v1.0.bin"
FILES = {  # name -> (size in bytes, sha256)
    MODEL: (177464787, "c1610a859f3bdea01107e73e50100685af38fff88f5cd8e5c56df109ec880204"),
    STYLES: (28214398, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
}
TOTAL = sum(size for size, _ in FILES.values())
# id (letters and digits only, starts with "pg") -> (label, Kokoro voice)
VOICES = {
    "pgbmgeorge": ("Narrator · George", "bm_george"),
    "pgbfemma": ("Narrator · Emma", "bf_emma"),
    "pgbmfable": ("Narrator · Fable", "bm_fable"),
    "pgbflily": ("Narrator · Lily", "bf_lily"),
    "pgbmdaniel": ("Narrator · Daniel", "bm_daniel"),
    "pgbfisabella": ("Narrator · Isabella", "bf_isabella"),
}

_status = {"state": "idle", "message": "", "percent": 0}
_status_lock = threading.Lock()
_worker: threading.Thread | None = None
_engine = None
_engine_lock = threading.Lock()


def is_narrator(voice_id: str) -> bool:
    return voice_id in VOICES


def voices() -> list[dict]:
    return [{"id": key, "name": label} for key, (label, _) in VOICES.items()]


def _folder():
    path = config.home() / "narrator"
    path.mkdir(exist_ok=True)
    return path


def _installed() -> bool:
    return importlib.util.find_spec("kokoro_onnx") is not None


def ready() -> bool:
    return _installed() and all((_folder() / name).exists() for name in FILES)


def _set(state: str, message: str = "", percent: int = 0) -> None:
    with _status_lock:
        _status.update(state=state, message=message, percent=percent)


def status() -> dict:
    if ready():
        return {"state": "ready", "message": "", "percent": 100}
    with _status_lock:
        return dict(_status)


def prepare() -> dict:
    """Start the one-time setup in the background (safe to call repeatedly) and report where it is."""
    global _worker
    with _status_lock:
        running = _worker is not None and _worker.is_alive()
        if not running and not ready():
            _status.update(state="installing", message="Setting up the narrator", percent=0)
            _worker = threading.Thread(target=_prepare, daemon=True)
            _worker.start()
    return status()


def _prepare() -> None:
    try:
        if not _installed():
            _set("installing", "Installing the narrator (one time)")
            done = subprocess.run([sys.executable, "-m", "pip", "install", "kokoro-onnx"],
                                  capture_output=True, text=True, timeout=1200)
            user_site = site.getusersitepackages()
            if os.path.isdir(user_site) and user_site not in sys.path:
                site.addsitedir(user_site)
            importlib.invalidate_caches()
            if done.returncode != 0 or not _installed():
                tail = (done.stderr or done.stdout or "").strip().splitlines()[-3:]
                raise RuntimeError("the install failed: " + " ".join(tail)[:300])
        got = sum(size for name, (size, _) in FILES.items() if (_folder() / name).exists())
        for name, (size, digest) in FILES.items():
            target = _folder() / name
            if target.exists():
                continue
            part = target.with_suffix(target.suffix + ".part")
            sha = hashlib.sha256()
            request = urllib.request.Request(RELEASE + name, headers={"User-Agent": "paperglass"})
            with urllib.request.urlopen(request, timeout=60) as response, open(part, "wb") as out:
                while True:
                    block = response.read(1 << 18)
                    if not block:
                        break
                    out.write(block)
                    sha.update(block)
                    got += len(block)
                    _set("downloading", "Downloading the narrator's voice (one time, about 205 MB)",
                         min(99, int(100 * got / TOTAL)))
            if sha.hexdigest() != digest:
                part.unlink(missing_ok=True)
                raise RuntimeError("the downloaded voice file did not match its fingerprint")
            part.replace(target)
        _set("ready", "", 100)
    except Exception as err:  # reported to the window, which offers the other voices
        _set("failed", f"The narrator could not be set up ({err}).")


def _load():
    global _engine
    if _engine is None:
        import onnxruntime
        from kokoro_onnx import Kokoro

        options = onnxruntime.SessionOptions()
        # A few threads on the fast cores beat "all cores" by a wide margin on laptop processors.
        options.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2))
        options.inter_op_num_threads = 1
        session = onnxruntime.InferenceSession(str(_folder() / MODEL), options, providers=["CPUExecutionProvider"])
        _engine = Kokoro.from_session(session, str(_folder() / STYLES))
    return _engine


def warm() -> None:
    """Load the model in the background so the first spoken line does not wait for it."""
    def run():
        try:
            with _engine_lock:
                _load()
        except Exception:
            pass  # speak() reports the real error when a line is asked for

    if _engine is None and ready():
        threading.Thread(target=run, daemon=True).start()


def speak(text: str, voice_id: str) -> bytes:
    """One narration line as WAV bytes."""
    text = text.strip()
    if not text or len(text) > 2500:
        raise LLMError("local", "Nothing to say, or the line is too long.", 400)
    if voice_id not in VOICES:
        raise LLMError("local", "Unknown voice.", 400)
    if not ready():
        raise LLMError("local", "The narrator is not set up yet.", 409)
    folder = config.home() / "audio"
    folder.mkdir(exist_ok=True)
    name = hashlib.sha256("|".join((voice_id, MODEL, text)).encode("utf-8")).hexdigest()[:32]
    cached = folder / (name + ".wav")
    with _engine_lock:  # one line at a time; a second request for the same line then finds the cache
        if cached.exists():
            return cached.read_bytes()
        try:
            import numpy

            samples, rate = _load().create(text, voice=VOICES[voice_id][1], speed=1.0, lang="en-gb")
            pcm = (numpy.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        except LLMError:
            raise
        except Exception as err:
            raise LLMError("local", f"The narrator could not speak this line ({type(err).__name__}: {err}).", 500)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(int(rate))
            out.writeframes(pcm)
        audio = buffer.getvalue()
        tmp = cached.with_suffix(".tmp")
        tmp.write_bytes(audio)
        tmp.replace(cached)
        return audio
