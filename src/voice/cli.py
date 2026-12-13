"""voice - real-time Dutch <-> Farsi speech translation with local AI.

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
from pathlib import Path

from . import __version__
from .config import Settings


def _settings(a: argparse.Namespace) -> Settings:
    s = Settings()
    if getattr(a, "ollama", None):
        s.ollama_hosts = [h.strip().rstrip("/") for h in a.ollama.split(",") if h.strip()]
    for name in (
        "model",
        "style",
        "source",
        "stt_backend",
        "stt_model",
        "stt_device",
        "tts_voice",
        "tts_voice_nl",
    ):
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
    certfile, keyfile, ca = a.ssl_certfile, a.ssl_keyfile, None
    host = a.host
    if a.https:
        from . import tls

        certfile, keyfile, ca = (str(p) for p in tls.ensure(Path(a.tls_dir).expanduser(), a.tls_host))
        if host == "127.0.0.1":
            host = "0.0.0.0"  # --https is for phones on the network
    app = create_app(s, ca_cert=Path(ca) if ca else None)
    scheme = "https" if certfile else "http"
    host_shown = "localhost" if host in ("127.0.0.1", "0.0.0.0", "::") else host
    url = f"{scheme}://{host_shown}:{a.port}/"
    print(f"voice {__version__}: {url}  (Ollama {', '.join(s.ollama_hosts)}, model {s.model})")
    if a.https:
        from . import tls

        for u in tls.lan_urls(a.port):
            print(f"  on your phone: {u}   (first install the certificate: {u}ca.crt)")
    elif host not in ("127.0.0.1", "localhost", "::1") and not certfile:
        print(
            "note: browsers and phones only allow the microphone on https:// or localhost; "
            "use --https (or --ssl-certfile/--ssl-keyfile) for other devices."
        )
    if a.open:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    uvicorn.run(
        app,
        host=host,
        port=a.port,
        log_level=a.log_level,
        ssl_certfile=certfile,
        ssl_keyfile=keyfile,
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
            nl = await tr.translate("صبح بخیر، حالت چطوره؟", source="fa", target="nl")
            print(f"  and back: {nl}")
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
    from .config import guess_lang, other
    from .translate import Translator

    s = _settings(a)
    text = (" ".join(a.text) if a.text else sys.stdin.read()).strip()
    src = guess_lang(text)

    async def run() -> None:
        tr = Translator(s.ollama_hosts, s.model, s.style)
        try:
            async for piece in tr.stream(text, source=src, target=other(src)):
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
    p.add_argument(
        "--source",
        choices=["auto", "nl", "fa"],
        help="who speaks: auto = Dutch and Farsi, detected per sentence (default)",
    )
    p.add_argument("--tts-voice", help="Piper .onnx voice for spoken Farsi")
    p.add_argument("--tts-voice-nl", help="Piper .onnx voice for spoken Dutch")
    p.add_argument(
        "--https",
        action="store_true",
        help="serve over https with a local certificate, for phones on your network",
    )
    p.add_argument("--tls-dir", default="~/.voice/tls", help="where --https keeps its certificates")
    p.add_argument(
        "--tls-host",
        action="append",
        default=[],
        help="extra name or IP for the --https certificate (repeatable)",
    )
    p.add_argument("--ssl-certfile")
    p.add_argument("--ssl-keyfile")
    p.add_argument("--log-level", default="info")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("check", help="check Ollama, the model and speech recognition")
    _common(p)
    p.add_argument("--stt-backend", choices=["auto", "faster-whisper", "mlx"])
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("translate", help="translate Dutch or Farsi text (argument or stdin)")
    _common(p)
    p.add_argument("text", nargs="*")
    p.set_defaults(func=cmd_translate)

    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
