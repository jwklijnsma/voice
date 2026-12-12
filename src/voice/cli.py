"""voice - real-time Dutch speech to Farsi with local AI.

voice serve              start the web app on http://127.0.0.1:8765
voice check              check Ollama, the model and speech recognition
voice translate "tekst"  translate typed Dutch text once
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import threading
import time
import webbrowser

from . import __version__
from .config import Settings


def _settings(a: argparse.Namespace) -> Settings:
    s = Settings()
    if getattr(a, "ollama", None):
        s.ollama_hosts = [h.strip().rstrip("/") for h in a.ollama.split(",") if h.strip()]
    for name in ("model", "style", "stt_backend", "stt_model", "stt_device", "tts_voice"):
        v = getattr(a, name, None)
        if v:
            setattr(s, name, v)
    if getattr(a, "silence_ms", None):
        s.silence_ms = a.silence_ms
    return s


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--ollama", help="Ollama URL(s), comma separated, tried in order (env VOICE_OLLAMA_URL)")
    p.add_argument("--model", help="Ollama model for translation (default gemma4:12b, env VOICE_MODEL)")
    p.add_argument("--style", choices=["spoken", "formal"], help="spoken (default) or formal Farsi")


def cmd_serve(a: argparse.Namespace) -> int:
    import uvicorn

    from .server import create_app

    s = _settings(a)
    app = create_app(s)
    scheme = "https" if a.ssl_certfile else "http"
    host_shown = "localhost" if a.host in ("127.0.0.1", "0.0.0.0", "::") else a.host
    url = f"{scheme}://{host_shown}:{a.port}/"
    print(f"voice {__version__}: {url}  (Ollama {', '.join(s.ollama_hosts)}, model {s.model})")
    if a.host not in ("127.0.0.1", "localhost", "::1") and not a.ssl_certfile:
        print(
            "note: browsers only allow the microphone on https:// or localhost; "
            "use --ssl-certfile/--ssl-keyfile for other devices."
        )
    if a.open:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    uvicorn.run(
        app,
        host=a.host,
        port=a.port,
        log_level=a.log_level,
        ssl_certfile=a.ssl_certfile,
        ssl_keyfile=a.ssl_keyfile,
        ws_max_size=4 * 1024 * 1024,
    )
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    from . import stt
    from .translate import Translator

    s = _settings(a)
    ok = True

    async def ollama() -> bool:
        tr = Translator(s.ollama_hosts, s.model, s.style)
        try:
            for st in await tr.status():
                mark = "up" if st["up"] else f"DOWN ({st.get('error')})"
                print(f"ollama {st['host']}: {mark}, {len(st['models'])} models")
            host = await tr.host_for(s.model)
            t0 = time.monotonic()
            fa = await tr.translate("Goedemorgen, hoe gaat het met je?")
            print(f"model {s.model} on {host}: {fa}  ({time.monotonic() - t0:.1f}s)")
            return True
        except Exception as e:
            print(f"translation: FAILED - {e}")
            return False
        finally:
            await tr.aclose()

    ok &= asyncio.run(ollama())
    try:
        print(f"speech recognition: {stt.pick_backend(s.stt_backend)} (loads on first start)")
    except Exception as e:
        print(f"speech recognition: FAILED - {e}")
        ok = False
    return 0 if ok else 1


def cmd_translate(a: argparse.Namespace) -> int:
    from .translate import Translator

    s = _settings(a)
    text = " ".join(a.text) if a.text else sys.stdin.read()

    async def run() -> None:
        tr = Translator(s.ollama_hosts, s.model, s.style)
        try:
            async for piece in tr.stream(text.strip()):
                print(piece, end="", flush=True)
            print()
        finally:
            await tr.aclose()

    try:
        asyncio.run(run())
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="voice", description="Real-time Dutch speech to Farsi with local AI")
    ap.add_argument("--version", action="version", version=f"voice {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("serve", help="start the web app")
    _common(p)
    p.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--open", action="store_true", help="open the app in the browser")
    p.add_argument("--stt-backend", choices=["auto", "faster-whisper", "mlx"])
    p.add_argument("--stt-model", help="Whisper model (e.g. small, large-v3-turbo, mlx-community/...)")
    p.add_argument("--stt-device", choices=["auto", "cpu", "cuda"])
    p.add_argument("--silence-ms", type=int, help="pause that ends a sentence (default 650)")
    p.add_argument("--tts-voice", help="Piper .onnx voice for spoken Farsi output")
    p.add_argument("--ssl-certfile")
    p.add_argument("--ssl-keyfile")
    p.add_argument("--log-level", default="info")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("check", help="check Ollama, the model and speech recognition")
    _common(p)
    p.add_argument("--stt-backend", choices=["auto", "faster-whisper", "mlx"])
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("translate", help="translate Dutch text (argument or stdin)")
    _common(p)
    p.add_argument("text", nargs="*")
    p.set_defaults(func=cmd_translate)

    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
