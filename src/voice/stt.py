"""Speech recognition backends: faster-whisper (CPU/CUDA) and mlx-whisper (Apple Silicon)."""

from __future__ import annotations

import logging
import platform
import re
import threading
from typing import Protocol

import numpy as np

log = logging.getLogger("voice.stt")

# Lines Whisper tends to invent on silence or noise, mostly from Dutch TV subtitles.
_HALLUCINATIONS = re.compile(
    r"(ondertitel|amara\.org|bedankt voor het kijken|bedankt voor het luisteren|"
    r"tv gelderland|abonneer|subtitles by|thanks for watching|^\W*muziek\W*$|^\W*\[.*\]\W*$)",
    re.IGNORECASE,
)


def clean(text: str) -> str:
    text = " ".join(text.split())
    if not text or _HALLUCINATIONS.search(text):
        return ""
    if not re.search(r"\w", text):
        return ""
    return text


class Transcriber(Protocol):
    name: str
    model_name: str

    def transcribe(self, audio: np.ndarray, *, final: bool, prompt: str = "") -> str: ...


def _is_apple_silicon() -> bool:
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def _has(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


class FasterWhisper:
    name = "faster-whisper"

    def __init__(self, model: str = "", device: str = "auto", language: str = "nl") -> None:
        from faster_whisper import WhisperModel

        if device == "auto":
            device = "cuda" if _cuda_available() else "cpu"
        # large-v3-turbo is fast on a GPU; on a CPU "small" keeps up with live speech.
        self.model_name = model or ("large-v3-turbo" if device == "cuda" else "small")
        compute = "float16" if device == "cuda" else "int8"
        log.info("loading faster-whisper %s on %s (%s)", self.model_name, device, compute)
        self.model = WhisperModel(self.model_name, device=device, compute_type=compute)
        self.language = language
        self.device = device

    def transcribe(self, audio: np.ndarray, *, final: bool, prompt: str = "") -> str:
        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=5 if final else 1,
            vad_filter=False,
            condition_on_previous_text=False,
            initial_prompt=prompt or None,
            without_timestamps=True,
        )
        parts = []
        for s in segments:
            if s.no_speech_prob > 0.6 and s.avg_logprob < -1.0:
                continue
            parts.append(s.text)
        return clean(" ".join(parts))


class MlxWhisper:
    name = "mlx"

    def __init__(self, model: str = "", language: str = "nl") -> None:
        import mlx_whisper

        self._mlx = mlx_whisper
        self.model_name = model or "mlx-community/whisper-large-v3-turbo"
        self.language = language
        # Load the weights now instead of on the first sentence.
        log.info("loading mlx-whisper %s", self.model_name)
        self._mlx.transcribe(
            np.zeros(16000, dtype=np.float32), path_or_hf_repo=self.model_name, language=language
        )

    def transcribe(self, audio: np.ndarray, *, final: bool, prompt: str = "") -> str:
        out = self._mlx.transcribe(
            audio,
            path_or_hf_repo=self.model_name,
            language=self.language,
            condition_on_previous_text=False,
            initial_prompt=prompt or None,
            temperature=0.0,
        )
        parts = [
            s["text"]
            for s in out.get("segments", [])
            if not (s.get("no_speech_prob", 0) > 0.6 and s.get("avg_logprob", 0) < -1.0)
        ]
        return clean(" ".join(parts))


def _cuda_available() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def pick_backend(backend: str) -> str:
    if backend != "auto":
        return backend
    if _is_apple_silicon() and _has("mlx_whisper"):
        return "mlx"
    if _has("faster_whisper"):
        return "faster-whisper"
    if _has("mlx_whisper"):
        return "mlx"
    raise RuntimeError(
        "No speech recognition installed. Install one: pip install 'voice[whisper]' "
        "(or 'voice[mlx]' on an Apple Silicon Mac)."
    )


def load(backend: str = "auto", model: str = "", device: str = "auto", language: str = "nl") -> Transcriber:
    backend = pick_backend(backend)
    if backend == "mlx":
        return MlxWhisper(model, language)
    if backend == "faster-whisper":
        return FasterWhisper(model, device, language)
    raise ValueError(f"unknown STT backend {backend!r} (use auto, faster-whisper or mlx)")


class LazyTranscriber:
    """Loads the model in the background so the server starts at once."""

    def __init__(self, **kwargs) -> None:
        self._kwargs = kwargs
        self._model: Transcriber | None = None
        self.error: str | None = None
        self._ready = threading.Event()
        self.lock = threading.Lock()  # one transcription at a time per model

    def start(self) -> None:
        threading.Thread(target=self._load, name="stt-load", daemon=True).start()

    def _load(self) -> None:
        try:
            self._model = load(**self._kwargs)
        except Exception as e:  # shown in the UI
            log.exception("loading speech recognition failed")
            self.error = str(e)
        finally:
            self._ready.set()

    @property
    def ready(self) -> bool:
        return self._model is not None

    def info(self) -> dict:
        if self._model:
            return {"ready": True, "backend": self._model.name, "model": self._model.model_name}
        return {"ready": False, "error": self.error}

    def transcribe(self, audio: np.ndarray, *, final: bool, prompt: str = "") -> str:
        self._ready.wait()
        if self._model is None:
            raise RuntimeError(self.error or "speech recognition not loaded")
        with self.lock:
            return self._model.transcribe(audio, final=final, prompt=prompt)
