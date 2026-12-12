"""Cut a live 16 kHz mono stream into utterances with a small adaptive energy VAD.

The browser already applies noise suppression and echo cancellation, so an energy
detector with an adaptive noise floor is enough and costs nothing. Whisper sees
whole utterances (with a little audio before the speech started), which gives far
better Dutch transcripts than fixed-size chunks.
"""

from __future__ import annotations

from collections import deque

import numpy as np

SAMPLE_RATE = 16000


def pcm16_to_float(data: bytes) -> np.ndarray:
    """Little-endian signed 16-bit PCM -> float32 in [-1, 1]."""
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0


class Segmenter:
    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        frame_ms: int = 30,
        silence_ms: int = 650,
        min_speech_ms: int = 250,
        max_segment_s: float = 12.0,
        pre_roll_ms: int = 300,
        min_level: float = 0.006,
        ratio: float = 3.0,
    ) -> None:
        self.sr = sample_rate
        self.frame = int(sample_rate * frame_ms / 1000)
        self.silence_frames = max(1, silence_ms // frame_ms)
        self.min_speech_frames = max(1, min_speech_ms // frame_ms)
        self.max_frames = int(max_segment_s * 1000 / frame_ms)
        self.min_level = min_level
        self.ratio = ratio
        self.noise = min_level / 2
        self._pending = np.zeros(0, dtype=np.float32)
        self._preroll: deque[np.ndarray] = deque(maxlen=max(1, pre_roll_ms // frame_ms))
        self._frames: list[np.ndarray] = []
        self._levels: list[float] = []
        self._speech_frames = 0
        self._silent_run = 0
        self.active = False
        self.level = 0.0
        # The first ~0.5 s only measures the room, so a noisy room isn't taken for speech.
        self._warmup: list[float] = []
        self._warmup_frames = 15

    def set_silence_ms(self, ms: int, frame_ms: int = 30) -> None:
        self.silence_frames = max(1, int(ms) // frame_ms)

    @property
    def threshold(self) -> float:
        return max(self.min_level, self.noise * self.ratio)

    def current(self) -> np.ndarray:
        """Audio of the utterance in progress (for live partial transcripts)."""
        if not self._frames:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._frames)

    def feed(self, samples: np.ndarray) -> list[np.ndarray]:
        """Add audio; returns the utterances that finished in it."""
        done: list[np.ndarray] = []
        buf = np.concatenate([self._pending, samples.astype(np.float32, copy=False)])
        n = len(buf) // self.frame
        for i in range(n):
            out = self._frame(buf[i * self.frame : (i + 1) * self.frame])
            if out is not None:
                done.append(out)
        self._pending = buf[n * self.frame :]
        return done

    def flush(self) -> np.ndarray | None:
        """End the utterance in progress now (mic stopped)."""
        return self._finish() if self.active else None

    # -- internals ---------------------------------------------------------

    def _frame(self, f: np.ndarray) -> np.ndarray | None:
        rms = float(np.sqrt(np.mean(f * f)) + 1e-9)
        self.level = rms
        if len(self._warmup) < self._warmup_frames:
            self._warmup.append(rms)
            self.noise = max(self.min_level / 2, float(np.median(self._warmup)))
            self._preroll.append(f)
            return None
        loud = rms > self.threshold
        if not self.active:
            # Track the background level only while nobody speaks.
            self.noise = 0.95 * self.noise + 0.05 * min(rms, self.threshold)
            if loud:
                self.active = True
                self._frames = list(self._preroll)
                self._levels = [0.0] * len(self._frames)
                self._speech_frames = 0
                self._silent_run = 0
            else:
                self._preroll.append(f)
                return None
        self._frames.append(f)
        self._levels.append(rms)
        if loud:
            self._speech_frames += 1
            self._silent_run = 0
        else:
            self._silent_run += 1
        if self._silent_run >= self.silence_frames:
            return self._finish()
        if len(self._frames) >= self.max_frames:
            return self._cut_long()
        return None

    def _finish(self) -> np.ndarray | None:
        frames, speech = self._frames, self._speech_frames
        # keep a short tail of the trailing silence, drop the rest
        if self._silent_run > 4:
            frames = frames[: len(frames) - self._silent_run + 4]
        self._reset()
        if speech < self.min_speech_frames:
            return None  # a click or a cough
        return np.concatenate(frames)

    def _cut_long(self) -> np.ndarray:
        """Too long without a pause: cut at the quietest moment of the last 2 s."""
        window = min(len(self._levels) - 1, int(2000 / (1000 * self.frame / self.sr)))
        start = len(self._levels) - window
        cut = start + int(np.argmin(self._levels[start:]))
        head = np.concatenate(self._frames[:cut])
        self._frames = self._frames[cut:]
        self._levels = self._levels[cut:]
        self._speech_frames = sum(1 for lv in self._levels if lv > self.threshold)
        return head

    def _reset(self) -> None:
        self.active = False
        self._frames = []
        self._levels = []
        self._speech_frames = 0
        self._silent_run = 0
        self._preroll.clear()
