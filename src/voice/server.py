"""FastAPI app: the web/phone UI, a status API, text translation and the live WebSocket."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from contextlib import asynccontextmanager
from importlib.resources import files
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, stt, tts
from .config import Settings, guess_lang, other
from .session import Session
from .translate import Translator

log = logging.getLogger("voice.server")
STATIC = files("voice") / "static"


class TextIn(BaseModel):
    text: str
    model: str | None = None
    style: str | None = None
    source: str | None = None  # nl or fa; guessed from the script when empty


def create_app(
    settings: Settings | None = None,
    *,
    transcriber=None,
    translator=None,
    voices: dict | None = None,
    ca_cert: Path | None = None,
) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if app.state.stt is None:
            app.state.stt = stt.LazyTranscriber(
                backend=settings.stt_backend, model=settings.stt_model, device=settings.stt_device
            )
            app.state.stt.start()
        if app.state.voices is None:
            paths = {"fa": settings.tts_voice, "nl": settings.tts_voice_nl}
            app.state.voices = await asyncio.to_thread(tts.load_voices, paths)
        yield
        await app.state.translator.aclose()

    app = FastAPI(title="voice", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.stt = transcriber
    app.state.translator = translator or Translator(settings.ollama_hosts, settings.model, settings.style)
    app.state.voices = voices

    def voice_langs() -> list[str]:
        return sorted(app.state.voices or {})

    @app.get("/api/status")
    async def status():
        return {
            "version": __version__,
            "stt": app.state.stt.info() if app.state.stt else {"ready": False},
            "ollama": await app.state.translator.status(),
            "model": settings.model,
            "style": settings.style,
            "source": settings.source,
            "voices": voice_langs(),
            "silence_ms": settings.silence_ms,
            "ca": bool(ca_cert),
        }

    @app.post("/api/translate")
    async def translate(body: TextIn):
        text = body.text.strip()
        if not text:
            raise HTTPException(400, "empty text")
        src = body.source if body.source in ("nl", "fa") else guess_lang(text)
        tgt = other(src)
        try:
            out = await app.state.translator.translate(
                text, model=body.model, style=body.style, source=src, target=tgt
            )
        except Exception as e:
            raise HTTPException(502, str(e)) from e
        return {src: text, tgt: out, "source": src, "target": tgt}

    @app.websocket("/ws")
    async def ws(socket: WebSocket):
        await socket.accept()
        send_lock = asyncio.Lock()

        async def send(msg: dict) -> None:
            async with send_lock:
                with contextlib.suppress(Exception):
                    await socket.send_text(json.dumps(msg, ensure_ascii=False))

        session = Session(settings, app.state.stt, app.state.translator, app.state.voices, send)
        session.start()
        await send({
            "type": "hello", "stt": app.state.stt.info() if app.state.stt else {},
            "model": settings.model, "voices": voice_langs(), "source": settings.source,
        })  # fmt: skip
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

    # The phone app: manifest and service worker must live at the root to cover the whole site.
    @app.get("/manifest.webmanifest")
    async def manifest():
        return FileResponse(str(STATIC / "manifest.webmanifest"), media_type="application/manifest+json")

    @app.get("/sw.js")
    async def service_worker():
        return FileResponse(
            str(STATIC / "sw.js"),
            media_type="text/javascript",
            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
        )

    @app.get("/ca.crt")
    async def ca():
        # Only the public certificate of the local authority, for installing on phones.
        if not ca_cert:
            raise HTTPException(404, "not running with --https")
        return Response(
            ca_cert.read_bytes(),
            media_type="application/x-x509-ca-cert",
            headers={"Content-Disposition": 'attachment; filename="voice-ca.crt"'},
        )

    app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")
    return app
