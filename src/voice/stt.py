"""Speech recognition: faster-whisper (CPU/CUDA) and mlx-whisper (Apple Silicon).

Each utterance is either Dutch or Farsi. With language=None the language is detected,
but only Dutch and Farsi are allowed: Whisper often mistakes Farsi for Arabic or Urdu,
and short Dutch for German or Afrikaans.
"""

from __future__ import annotations

import logging
import platform
import re
import threading
from collections.abc import Sequence
from typing import Protocol

import numpy as np

log = logging.getLogger("voice.stt")

ALLOWED = ("nl", "fa")
# What Whisper may say instead, mapped to the language it most likely was.
_NEAR = {
    "fa": "fa", "ar": "fa", "ur": "fa", "ps": "fa", "tg": "fa", "ku": "fa", "az": "fa",
    "nl": "nl", "af": "nl", "de": "nl", "fy": "nl", "en": "nl", "lb": "nl", "da": "nl",
}  # fmt: skip

# Lines Whisper tends to invent on silence or noise, mostly from TV subtitles.
_HALLUCINATIONS = re.compile(
    r"(ondertitel|amara\.org|bedankt voor het kijken|bedankt voor het luisteren|"
    r"tv gelderland|abonneer|subtitles by|thanks for watching|^\W*muziek\W*$|^\W*\[.*\]\W*$|"
    r"زیرنویس|مشترک شوید|ممنون که تماشا)",
    re.IGNORECASE,
)


def clean(text: str) -> str:
    text = " ".join(text.split())
    if not text or _HALLUCINATIONS.search(text):
        return ""
    if not re.search(r"\w", text):
        return ""
    return text


def pick_language(
    probs: Sequence[tuple[str, float]], allowed: Sequence[str] = ALLOWED, fallback: str = "nl"
) -> str:
    """Most likely allowed language from Whisper's (language, probability) list."""
    score = dict.fromkeys(allowed, 0.0)
    for lang, p in probs:
        target = lang if lang in score else _NEAR.get(lang)
        if target in score:
            # a near language counts for half: evidence, not the language itself
            score[target] += p if lang == target else p / 2
    best = max(score, key=score.get)
    return best if score[best] > 0 else fallback


class Transcriber(Protocol):
    name: str
    model_name: str

    def transcribe(
        self, audio: np.ndarray, *, final: bool, prompt: str = "", language: str | None = None
    ) -> tuple[str, str]: ...


def _is_apple_silicon() -> bool:
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def _has(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


class FasterWhisper:
    name = "faster-whisper"

    def __init__(self, model: str = "", device: str = "auto") -> None:
        from faster_whisper import WhisperModel

        if device == "auto":
            device = "cuda" if _cuda_available() else "cpu"
        # large-v3-turbo is fast on a GPU; on a CPU "small" keeps up with live speech.
        self.model_name = model or ("large-v3-turbo" if device == "cuda" else "small")
        compute = "float16" if device == "cuda" else "int8"
        log.info("loading faster-whisper %s on %s (%s)", self.model_name, device, compute)
        self.model = WhisperModel(self.model_name, device=device, compute_type=compute)
        self.device = device

    def transcribe(
        self, audio: np.ndarray, *, final: bool, prompt: str = "", language: str | None = None
    ) -> tuple[str, str]:
        if language is None:
            _, _, probs = self.model.detect_language(audio)
            language = pick_language(probs)
        segments, _ = self.model.transcribe(
            audio,
            language=language,
            beam_size=5 if final else 1,
            vad_filter=False,
            condition_on_previous_text=False,
            initial_prompt=prompt or None,
            without_timestamps=True,
        )
        parts = [s.text for s in segments if not (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0)]
        return clean(" ".join(parts)), language


class MlxWhisper:
    name = "mlx"

    def __init__(self, model: str = "") -> None:
        import mlx_whisper

        self._mlx = mlx_whisper
        self.model_name = model or "mlx-community/whisper-large-v3-turbo"
        log.info("loading mlx-whisper %s", self.model_name)
        self._run(np.zeros(16000, dtype=np.float32), "nl", "")  # load the weights now

    def _run(self, audio: np.ndarray, language: str | None, prompt: str) -> dict:
        return self._mlx.transcribe(
            audio,
            path_or_hf_repo=self.model_name,
            language=language,
            condition_on_previous_text=False,
            initial_prompt=prompt or None,
            temperature=0.0,
        )

    def transcribe(
        self, audio: np.ndarray, *, final: bool, prompt: str = "", language: str | None = None
    ) -> tuple[str, str]:
        out = self._run(audio, language, prompt)
        if language is None:
            detected = out.get("language") or "nl"
            language = _NEAR.get(detected, "nl")
            if detected != language:  # e.g. Farsi heard as Arabic: run again as Farsi
                out = self._run(audio, language, prompt)
        parts = [
            s["text"]
            for s in out.get("segments", [])
            if not (s.get("no_speech_prob", 0) > 0.6 and s.get("avg_logprob", 0) < -1.0)
        ]
        return clean(" ".join(parts)), language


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


def load(backend: str = "auto", model: str = "", device: str = "auto") -> Transcriber:
    backend = pick_backend(backend)
    if backend == "mlx":
        return MlxWhisper(model)
    if backend == "faster-whisper":
        return FasterWhisper(model, device)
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

    def transcribe(
        self, audio: np.ndarray, *, final: bool, prompt: str = "", language: str | None = None
    ) -> tuple[str, str]:
        self._ready.wait()
        if self._model is None:
            raise RuntimeError(self.error or "speech recognition not loaded")
        with self.lock:
            return self._model.transcribe(audio, final=final, prompt=prompt, language=language)
