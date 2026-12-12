"""One live translation session (one browser tab) over a WebSocket.

Pipeline, each stage its own task so nothing waits on the slowest step:

    mic PCM --> Segmenter --> [utterances] --> STT --> [Dutch text] --> Ollama --> Farsi (+ speech)
                   \\--> live partial transcripts while you speak
"""

from __future__ import annotations

import asyncio
import base64
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable

import numpy as np

from .audio import SAMPLE_RATE, Segmenter, pcm16_to_float
from .config import Settings

log = logging.getLogger("voice.session")

Send = Callable[[dict], Awaitable[None]]


class Session:
    PARTIAL_EVERY = 0.7  # seconds between live partial transcripts

    def __init__(self, settings: Settings, stt, translator, tts, send: Send) -> None:
        self.s = settings
        self.stt = stt
        self.translator = translator
        self.tts = tts
        self.send = send
        self.seg = Segmenter(silence_ms=settings.silence_ms, max_segment_s=settings.max_segment_s)
        self.model = settings.model
        self.style = settings.style
        self.speak = False
        self.history: deque[tuple[str, str]] = deque(maxlen=max(0, settings.context_turns))
        self._audio_q: asyncio.Queue = asyncio.Queue()
        self._text_q: asyncio.Queue = asyncio.Queue()
        self._next_id = 0
        self._partial_task: asyncio.Task | None = None
        self._last_partial = 0.0
        self._current_id: int | None = None
        self._tasks: list[asyncio.Task] = []
        self._last_level = 0.0

    def start(self) -> None:
        self._tasks = [asyncio.create_task(self._stt_worker()), asyncio.create_task(self._translate_worker())]

    async def close(self) -> None:
        for t in [*self._tasks, self._partial_task]:
            if t:
                t.cancel()
        await asyncio.gather(*[t for t in self._tasks if t], return_exceptions=True)

    def _new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    # -- input -------------------------------------------------------------

    async def on_audio(self, data: bytes) -> None:
        for utt in self.seg.feed(pcm16_to_float(data)):
            await self._queue_utterance(utt)
        now = time.monotonic()
        if now - self._last_level > 0.1:
            self._last_level = now
            await self.send({"type": "level", "rms": round(self.seg.level, 4), "speaking": self.seg.active})
        if self.seg.active:
            if self._current_id is None:
                self._current_id = self._new_id()
            self._maybe_partial(now)

    async def _queue_utterance(self, utt: np.ndarray) -> None:
        uid = self._current_id or self._new_id()
        self._current_id = None
        if self._partial_task and not self._partial_task.done():
            self._partial_task.cancel()
        await self._audio_q.put((uid, utt))

    def _maybe_partial(self, now: float) -> None:
        if not self.stt.ready or now - self._last_partial < self.PARTIAL_EVERY:
            return
        if self._partial_task and not self._partial_task.done():
            return
        if not self._audio_q.empty() or self.stt.lock.locked():
            return  # finals first
        audio = self.seg.current()
        if len(audio) < SAMPLE_RATE * 0.5:
            return
        self._last_partial = now
        self._partial_task = asyncio.create_task(self._partial(self._current_id, audio))

    async def _partial(self, uid: int, audio: np.ndarray) -> None:
        try:
            text = await asyncio.to_thread(self.stt.transcribe, audio, final=False, prompt=self._prompt())
            if text and uid == self._current_id:
                await self.send({"type": "partial", "id": uid, "nl": text})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.debug("partial failed: %s", e)

    async def on_control(self, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "config":
            self.model = msg.get("model") or self.model
            self.style = msg.get("style") or self.style
            self.speak = bool(msg.get("speak", self.speak))
            if msg.get("silence_ms"):
                self.seg.set_silence_ms(int(msg["silence_ms"]))
        elif kind == "flush":
            utt = self.seg.flush()
            if utt is not None:
                await self._queue_utterance(utt)
            elif self._current_id is not None:
                await self.send({"type": "discard", "id": self._current_id})
                self._current_id = None
        elif kind == "text" and str(msg.get("text", "")).strip():
            uid = self._new_id()
            text = str(msg["text"]).strip()[:2000]
            await self.send({"type": "final", "id": uid, "nl": text})
            await self._text_q.put((uid, text))
        elif kind == "clear":
            self.history.clear()

    # -- workers -----------------------------------------------------------

    def _prompt(self) -> str:
        # The last Dutch sentences help Whisper with names and spelling.
        return " ".join(nl for nl, _ in list(self.history)[-2:])[-200:]

    async def _stt_worker(self) -> None:
        while True:
            uid, audio = await self._audio_q.get()
            try:
                t0 = time.monotonic()
                text = await asyncio.to_thread(self.stt.transcribe, audio, final=True, prompt=self._prompt())
                if not text:
                    await self.send({"type": "discard", "id": uid})
                    continue
                await self.send(
                    {
                        "type": "final",
                        "id": uid,
                        "nl": text,
                        "stt_ms": int((time.monotonic() - t0) * 1000),
                        "audio_s": round(len(audio) / SAMPLE_RATE, 2),
                    }
                )
                await self._text_q.put((uid, text))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.exception("transcription failed")
                await self.send({"type": "error", "id": uid, "message": f"speech recognition: {e}"})

    async def _translate_worker(self) -> None:
        while True:
            uid, text = await self._text_q.get()
            t0 = time.monotonic()
            first = None
            parts: list[str] = []
            try:
                async for piece in self.translator.stream(
                    text, context=list(self.history), model=self.model, style=self.style
                ):
                    if first is None:
                        first = time.monotonic()
                    parts.append(piece)
                    await self.send({"type": "fa_delta", "id": uid, "text": piece})
                fa = "".join(parts).strip()
                self.history.append((text, fa))
                done = {
                    "type": "fa_done",
                    "id": uid,
                    "fa": fa,
                    "model": self.model,
                    "ms": int((time.monotonic() - t0) * 1000),
                    "first_ms": int(((first or time.monotonic()) - t0) * 1000),
                }
                await self.send(done)
                if self.speak and self.tts and fa:
                    wav = await asyncio.to_thread(self.tts.synthesize, fa)
                    await self.send({"type": "tts", "id": uid, "wav": base64.b64encode(wav).decode()})
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("translation failed: %s", e)
                await self.send({"type": "error", "id": uid, "message": f"translation: {e}"})
