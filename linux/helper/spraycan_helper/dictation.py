"""Push-to-talk dictation: record the default microphone with pw-record (PipeWire) while the shortcut is
held, then transcribe locally with faster-whisper (CTranslate2): large-v3-turbo on an NVIDIA GPU, a
smaller model on the CPU. The language is detected per clip; Chinese comes out in simplified script.

The recording is a private file in $XDG_RUNTIME_DIR/spraycan/ (RAM), deleted after transcription.
Logs hold durations and timings only, never the recognized text.
"""
import logging
import os
import shutil
import signal
import subprocess
import threading
import time

log = logging.getLogger("spraycan.dictation")

ENGINE_NAME = "faster-whisper"
RATE = 16000
MIN_SECONDS = 0.3
MAX_SECONDS = 120
MODELS = ("auto", "large-v3-turbo", "medium", "small", "base")
# A short prompt in the target script nudges Whisper towards simplified characters and punctuation.
PROMPTS = {"zh": "以下是普通话的句子，使用简体中文和标点符号。"}


def available():
    if not shutil.which("pw-record"):
        return False
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def _cuda():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def _read_pcm(path):
    """16 kHz mono s16 WAV -> float32 samples. Reads the data chunk directly, so a header that a killed
    recorder left unfinished still works."""
    import numpy as np
    with open(path, "rb") as f:
        raw = f.read()
    start = raw.find(b"data")
    start = start + 8 if 0 <= start < 512 else 44
    pcm = raw[start:]
    pcm = pcm[:len(pcm) // 2 * 2]
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


class Dictation:
    def __init__(self):
        self._lock = threading.Lock()
        self._proc = None
        self._path = None
        self._started = 0.0
        self._model = None
        self._model_key = None
        self._model_lock = threading.Lock()
        self.active = {"device": None, "model": None}

    # ---- model ----
    def model(self, device="auto", name="auto"):
        """Loads (once) and returns the Whisper model; falls back to the CPU if the GPU load fails."""
        want_gpu = device in ("auto", "gpu") and _cuda()
        with self._model_lock:
            for gpu in ((True, False) if want_gpu else (False,)):
                chosen = name if name != "auto" else ("large-v3-turbo" if gpu else "small")
                key = (gpu, chosen)
                if self._model_key == key:
                    return self._model
                try:
                    from faster_whisper import WhisperModel
                    started = time.monotonic()
                    model = WhisperModel(chosen, device="cuda" if gpu else "cpu", compute_type="float16" if gpu else "int8")
                except Exception as error:
                    log.warning("whisper %s on %s failed to load: %s", chosen, "gpu" if gpu else "cpu", type(error).__name__)
                    continue
                self._model, self._model_key = model, key
                self.active = {"device": "gpu" if gpu else "cpu", "model": chosen}
                log.info("whisper %s on %s ready in %d ms", chosen, self.active["device"], (time.monotonic() - started) * 1000)
                return model
        raise RuntimeError("no Whisper model could be loaded")

    def warm(self, device="auto", name="auto"):
        threading.Thread(target=self._warm, args=(device, name), name="whisper-warm", daemon=True).start()

    def _warm(self, device, name):
        try:
            self.model(device, name)
        except Exception as error:
            log.warning("whisper warm-up failed: %s", error)

    # ---- recording ----
    @property
    def recording(self):
        return self._proc is not None

    def start(self, opts):
        """Starts recording; also loads the model in the background so it is ready on release."""
        with self._lock:
            self._kill()
            folder = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "spraycan")
            os.makedirs(folder, mode=0o700, exist_ok=True)
            self._path = os.path.join(folder, "dictation.wav")
            cmd = ["pw-record", "--rate", str(RATE), "--channels", "1", "--format", "s16"]
            if opts.get("target"):
                cmd += ["--target", str(opts["target"])]
            self._proc = subprocess.Popen(cmd + [self._path], stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._started = time.monotonic()
        self.warm(opts.get("device", "auto"), opts.get("model", "auto"))
        return {"status": "recording"}

    def _kill(self):
        if self._proc is None:
            return
        try:
            self._proc.send_signal(signal.SIGINT)  # pw-record finishes the WAV header on SIGINT
            self._proc.wait(timeout=2)
        except Exception:
            self._proc.kill()
        self._proc = None

    def _discard(self):
        if self._path and os.path.exists(self._path):
            os.unlink(self._path)

    def stop(self, opts):
        """Stops recording and returns {"status", "text", ...}. Blocks for the transcription."""
        with self._lock:
            if self._proc is None:
                return {"status": "idle", "text": ""}
            seconds = time.monotonic() - self._started
            self._kill()
            path = self._path
        try:
            if opts.get("cancel"):
                return {"status": "cancelled", "text": ""}
            if seconds < MIN_SECONDS:
                return {"status": "short", "text": ""}
            audio = _read_pcm(path)[:MAX_SECONDS * RATE]
        finally:
            self._discard()
        return self.transcribe(audio, opts, seconds)

    def transcribe(self, audio, opts, seconds=None):
        started = time.monotonic()
        model = self.model(opts.get("device", "auto"), opts.get("model", "auto"))
        t_model = time.monotonic()
        language = opts.get("language") or None
        if not language:
            language, _probability, _all = model.detect_language(audio)
        segments, info = model.transcribe(audio, language=language, beam_size=5, vad_filter=True,
                                          condition_on_previous_text=False, initial_prompt=PROMPTS.get(language))
        text = "".join(s.text for s in segments).strip()
        if language == "zh":
            try:
                import zhconv
                text = zhconv.convert(text, "zh-cn")
            except ImportError:
                pass
        timing = {"model": round((t_model - started) * 1000), "transcribe": round((time.monotonic() - t_model) * 1000)}
        log.info("dictation %.1f s audio, language=%s, %d chars, device=%s model=%s timing=%s",
                 len(audio) / RATE, language, len(text), self.active["device"], self.active["model"], timing)
        return {"status": "ok" if text else "empty", "text": text, "language": language,
                "seconds": round(seconds if seconds is not None else len(audio) / RATE, 2), "timing_ms": timing, **self.active}
