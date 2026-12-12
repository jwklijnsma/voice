"""Settings, read from VOICE_* environment variables and overridden by CLI flags."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(f"VOICE_{name}", default)


def _hosts(raw: str) -> list[str]:
    return [h.strip().rstrip("/") for h in raw.split(",") if h.strip()]


@dataclass
class Settings:
    # Ollama servers, tried in order; the first one that is up and has the model is used.
    ollama_hosts: list[str] = field(
        default_factory=lambda: _hosts(
            _env("OLLAMA_URL", os.environ.get("OLLAMA_HOST", "http://localhost:11434"))
        )
    )
    model: str = field(default_factory=lambda: _env("MODEL", "gemma4:12b"))
    # spoken = everyday spoken Farsi (محاوره), formal = written/standard Farsi
    style: str = field(default_factory=lambda: _env("STYLE", "spoken"))
    # Speech recognition
    stt_backend: str = field(default_factory=lambda: _env("STT_BACKEND", "auto"))  # auto|faster-whisper|mlx
    stt_model: str = field(default_factory=lambda: _env("STT_MODEL", ""))  # empty = pick per backend
    stt_device: str = field(default_factory=lambda: _env("STT_DEVICE", "auto"))  # auto|cpu|cuda
    language: str = field(default_factory=lambda: _env("LANGUAGE", "nl"))
    # Segmenting: how long a pause ends a sentence, and the longest piece before it is cut anyway.
    silence_ms: int = field(default_factory=lambda: int(_env("SILENCE_MS", "650")))
    max_segment_s: float = field(default_factory=lambda: float(_env("MAX_SEGMENT_S", "12")))
    # Piper voice (.onnx) for Farsi speech output; empty = no server-side speech.
    tts_voice: str = field(default_factory=lambda: _env("TTS_VOICE", ""))
    context_turns: int = field(default_factory=lambda: int(_env("CONTEXT_TURNS", "3")))
