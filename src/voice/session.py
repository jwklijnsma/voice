"""One live conversation (one browser tab or phone) over a WebSocket.

Pipeline, each stage its own task so nothing waits on the slowest step:

    mic PCM --> Segmenter --> [utterances] --> Whisper (Dutch or Farsi?) --> [text]
            --> Ollama (to the other language) --> translation (+ speech)

While someone speaks, live partial transcripts are sent too.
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
from .config import Settings, guess_lang, other

log = logging.getLogger("voice.session")

Send = Callable[[dict], Awaitable[None]]
SOURCES = ("auto", "nl", "fa")


class Session:
    PARTIAL_EVERY = 0.7  # seconds between live partial transcripts

    def __init__(self, settings: Settings, stt, translator, voices: dict | None, send: Send) -> None:
        self.s = settings
        self.stt = stt
        self.translator = translator
        self.voices = voices or {}
        self.send = send
        self.seg = Segmenter(silence_ms=settings.silence_ms, max_segment_s=settings.max_segment_s)
        self.model = settings.model
        self.style = settings.style
        self.source = settings.source if settings.source in SOURCES else "auto"
        self.speak: set[str] = set()  # languages the server speaks (the browser does the rest)
        # The conversation so far as {"nl": ..., "fa": ...} pairs, for translation context.
        self.history: deque[dict] = deque(maxlen=max(0, settings.context_turns))
        self.last_lang = "nl" if self.source == "auto" else self.source
        self._audio_q: asyncio.Queue = asyncio.Queue()
        self._text_q: asyncio.Queue = asyncio.Queue()
        self._next_id = 0
        self._partial_task: asyncio.Task | None = None
        self._last_partial = 0.0
        self._current_id: int | None = None
        self._tasks: list[asyncio.Task] = []
        self._last_level = 0.0

    def start(self) -> None:
        self._tasks = [
            asyncio.create_task(self._stt_worker()),
            asyncio.create_task(self._translate_worker()),
        ]

    async def close(self) -> None:
        for t in [*self._tasks, self._partial_task]:
            if t:
                t.cancel()
        await asyncio.gather(*[t for t in self._tasks if t], return_exceptions=True)

    def _new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def _fixed_lang(self) -> str | None:
        return None if self.source == "auto" else self.source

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
            # No language detection for partials: the last sentence's language is the best guess.
            lang = self._fixed_lang() or self.last_lang
            text, lang = await asyncio.to_thread(
                self.stt.transcribe, audio, final=False, prompt=self._prompt(lang), language=lang
            )
            if text and uid == self._current_id:
                await self.send({"type": "partial", "id": uid, "lang": lang, "text": text})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.debug("partial failed: %s", e)

    async def _discard_current(self) -> None:
        if self._current_id is not None:
            await self.send({"type": "discard", "id": self._current_id})
            self._current_id = None

    async def on_control(self, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "config":
            self.model = msg.get("model") or self.model
            self.style = msg.get("style") or self.style
            if msg.get("source") in SOURCES:
                self.source = msg["source"]
                if self.source != "auto":
                    self.last_lang = self.source
            if "speak" in msg:
                self.speak = {lang for lang in (msg.get("speak") or []) if lang in ("nl", "fa")}
            if msg.get("silence_ms"):
                self.seg.set_silence_ms(int(msg["silence_ms"]))
        elif kind == "flush":
            utt = self.seg.flush()
            if utt is not None:
                await self._queue_utterance(utt)
            else:
                await self._discard_current()
        elif kind == "drop":
            # The phone is about to say a translation out loud: forget what the mic picked up
            # so far, so its own voice is not translated back.
            self.seg.flush()
            await self._discard_current()
        elif kind == "text" and str(msg.get("text", "")).strip():
            uid = self._new_id()
            text = str(msg["text"]).strip()[:2000]
            lang = msg.get("lang") if msg.get("lang") in ("nl", "fa") else guess_lang(text)
            await self.send({"type": "final", "id": uid, "lang": lang, "text": text})
            await self._text_q.put((uid, text, lang))
        elif kind == "clear":
            self.history.clear()

    # -- workers -----------------------------------------------------------

    def _prompt(self, lang: str) -> str:
        # The last sentences in this language help Whisper with names and spelling.
        return " ".join(h[lang] for h in list(self.history)[-2:] if h.get(lang))[-200:]

    async def _stt_worker(self) -> None:
        while True:
            uid, audio = await self._audio_q.get()
            try:
                t0 = time.monotonic()
                fixed = self._fixed_lang()
                text, lang = await asyncio.to_thread(
                    self.stt.transcribe,
                    audio,
                    final=True,
                    prompt=self._prompt(fixed or self.last_lang),
                    language=fixed,
                )
                if not text:
                    await self.send({"type": "discard", "id": uid})
                    continue
                self.last_lang = lang
                await self.send({
                    "type": "final", "id": uid, "lang": lang, "text": text,
                    "stt_ms": int((time.monotonic() - t0) * 1000),
                    "audio_s": round(len(audio) / SAMPLE_RATE, 2),
                })  # fmt: skip
                await self._text_q.put((uid, text, lang))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.exception("transcription failed")
                await self.send({"type": "error", "id": uid, "message": f"speech recognition: {e}"})

    async def _translate_worker(self) -> None:
        while True:
            uid, text, src = await self._text_q.get()
            tgt = other(src)
            t0 = time.monotonic()
            first = None
            parts: list[str] = []
            context = [(h[src], h[tgt]) for h in self.history]
            try:
                async for piece in self.translator.stream(
                    text, context=context, model=self.model, style=self.style, source=src, target=tgt
                ):
                    if first is None:
                        first = time.monotonic()
                    parts.append(piece)
                    await self.send({"type": "tr_delta", "id": uid, "lang": tgt, "text": piece})
                out = "".join(parts).strip()
                self.history.append({src: text, tgt: out})
                await self.send({
                    "type": "tr_done", "id": uid, "lang": tgt, "text": out, "model": self.model,
                    "ms": int((time.monotonic() - t0) * 1000),
                    "first_ms": int(((first or time.monotonic()) - t0) * 1000),
                })  # fmt: skip
                voice = self.voices.get(tgt)
                if out and voice and tgt in self.speak:
                    wav = await asyncio.to_thread(voice.synthesize, out)
                    await self.send(
                        {"type": "tts", "id": uid, "lang": tgt, "wav": base64.b64encode(wav).decode()}
                    )
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("translation failed: %s", e)
                await self.send({"type": "error", "id": uid, "message": f"translation: {e}"})
