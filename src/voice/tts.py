"""Optional Farsi speech output with a local Piper voice."""

from __future__ import annotations

import io
import logging
import threading
import wave
from pathlib import Path

log = logging.getLogger("voice.tts")

FARSI_VOICES = ["fa_IR-gyro-medium", "fa_IR-amir-medium", "fa_IR-reza_ibrahim-medium", "fa_IR-ganji-medium"]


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
                f"python -m piper_tts.download_voices {FARSI_VOICES[0]} --download-dir ~/.voice/voices"
            )
        self.voice = PiperVoice.load(str(path))
        self.name = path.stem
        self._lock = threading.Lock()

    def synthesize(self, text: str) -> bytes:
        buf = io.BytesIO()
        with self._lock, wave.open(buf, "wb") as wav:
            self.voice.synthesize_wav(text, wav)
        return buf.getvalue()


def load(voice_path: str) -> PiperTTS | None:
    if not voice_path:
        return None
    try:
        tts = PiperTTS(voice_path)
        log.info("Farsi speech output: %s", tts.name)
        return tts
    except Exception as e:
        log.warning("speech output off: %s", e)
        return None
