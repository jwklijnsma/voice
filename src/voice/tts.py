"""Optional spoken output (Farsi and Dutch) with local Piper voices."""

from __future__ import annotations

import io
import logging
import threading
import wave
from pathlib import Path

log = logging.getLogger("voice.tts")

FARSI_VOICES = ["fa_IR-gyro-medium", "fa_IR-amir-medium", "fa_IR-reza_ibrahim-medium", "fa_IR-ganji-medium"]
DUTCH_VOICES = ["nl_NL-mls-medium", "nl_BE-nathalie-medium", "nl_BE-rdh-medium"]


class PiperTTS:
    def __init__(self, voice_path: str) -> None:
        try:
            from piper_tts import PiperVoice
        except ImportError:  # piper-tts < 1.9
            from piper import PiperVoice

        path = Path(voice_path).expanduser()
        if not path.exists():
            raise FileNotFoundError(
                f"Piper voice {path} not found. Download one: "
                f"python -m piper_tts.download_voices {FARSI_VOICES[0]} (or {DUTCH_VOICES[0]})"
            )
        self.voice = PiperVoice.load(str(path))
        self.name = path.stem
        self._lock = threading.Lock()

    def synthesize(self, text: str) -> bytes:
        buf = io.BytesIO()
        with self._lock, wave.open(buf, "wb") as wav:
            self.voice.synthesize_wav(text, wav)
        return buf.getvalue()


def load(voice_path: str, lang: str = "fa") -> PiperTTS | None:
    if not voice_path:
        return None
    try:
        tts = PiperTTS(voice_path)
        log.info("%s speech output: %s", lang, tts.name)
        return tts
    except Exception as e:
        log.warning("%s speech output off: %s", lang, e)
        return None


def load_voices(paths: dict[str, str]) -> dict[str, PiperTTS]:
    """{"fa": path, "nl": path} -> the voices that loaded."""
    voices = {lang: load(path, lang) for lang, path in paths.items() if path}
    return {lang: v for lang, v in voices.items() if v}
