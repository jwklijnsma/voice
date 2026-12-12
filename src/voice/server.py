"""FastAPI app: the web UI, a status API, text translation and the live WebSocket."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from contextlib import asynccontextmanager
from importlib.resources import files

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, stt, tts
from .config import Settings
from .session import Session
from .translate import Translator

log = logging.getLogger("voice.server")
STATIC = files("voice") / "static"


class TextIn(BaseModel):
    text: str
    model: str | None = None
    style: str | None = None


def create_app(
    settings: Settings | None = None, *, transcriber=None, translator=None, speaker=None
) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.stt is None:
            app.state.stt = stt.LazyTranscriber(
                backend=settings.stt_backend,
                model=settings.stt_model,
                device=settings.stt_device,
                language=settings.language,
            )
            app.state.stt.start()
        if app.state.tts is None and settings.tts_voice:
            app.state.tts = await asyncio.to_thread(tts.load, settings.tts_voice)
        yield
        await app.state.translator.aclose()

    app = FastAPI(title="voice", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.stt = transcriber
    app.state.translator = translator or Translator(settings.ollama_hosts, settings.model, settings.style)
    app.state.tts = speaker

    @app.get("/api/status")
    async def status():
        return {
            "version": __version__,
            "stt": app.state.stt.info() if app.state.stt else {"ready": False},
            "ollama": await app.state.translator.status(),
            "model": settings.model,
            "style": settings.style,
            "tts": bool(app.state.tts),
            "silence_ms": settings.silence_ms,
        }

    @app.post("/api/translate")
    async def translate(body: TextIn):
        text = body.text.strip()
        if not text:
            raise HTTPException(400, "empty text")
        try:
            fa = await app.state.translator.translate(text, model=body.model, style=body.style)
        except Exception as e:
            raise HTTPException(502, str(e)) from e
        return {"nl": text, "fa": fa}

    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        await socket.accept()
        send_lock = asyncio.Lock()

        async def send(msg: dict) -> None:
            async with send_lock:
                with contextlib.suppress(Exception):
                    await socket.send_text(json.dumps(msg, ensure_ascii=False))

        session = Session(settings, app.state.stt, app.state.translator, app.state.tts, send)
        session.start()
        await send(
            {
                "type": "hello",
                "stt": app.state.stt.info() if app.state.stt else {},
                "model": settings.model,
                "tts": bool(app.state.tts),
            }
        )
        try:
            while True:
                msg = await socket.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes"):
                    await session.on_audio(msg["bytes"])
                elif msg.get("text"):
                    try:
                        await session.on_control(json.loads(msg["text"]))
                    except (ValueError, TypeError):
                        await send({"type": "error", "message": "bad message"})
        except WebSocketDisconnect:
            pass
        finally:
            await session.close()

    @app.get("/")
    async def index():
        return FileResponse(str(STATIC / "index.html"))

    app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
    return app
