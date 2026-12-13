"""End-to-end through the WebSocket with a fake Whisper and a fake Ollama."""

import threading

import numpy as np
from fastapi.testclient import TestClient

from voice.config import Settings
from voice.server import create_app
from voice.session import Session


class FakeSTT:
    name, model_name = "fake", "fake-whisper"

    ready = True

    def info(self):
        return {"ready": True, "backend": self.name, "model": self.model_name}

    def __init__(self):
        self.lock = threading.Lock()
        self.calls = 0
        self.languages = []

    def transcribe(self, audio, *, final, prompt="", language=None):
        self.calls += 1
        self.languages.append(language)
        if language == "fa" or (language is None and self.speak_farsi):
            return ("صبح بخیر" if final else "صبح"), "fa"
        return ("Goedemorgen allemaal" if final else "Goedemorgen"), "nl"

    speak_farsi = False


class FakeTranslator:
    def __init__(self):
        self.seen = []

    async def status(self):
        return [{"host": "http://gpu:11434", "up": True, "models": ["gemma4:12b"]}]

    async def stream(self, text, context=(), model=None, style=None, source="nl", target="fa"):
        self.seen.append((text, list(context), model, style, source, target))
        pieces = ["صبح ", "بخیر ", "همگی"] if target == "fa" else ["Goede", "morgen"]
        for piece in pieces:
            yield piece

    async def translate(self, text, **kw):
        return "".join([p async for p in self.stream(text, **kw)])

    async def aclose(self):
        pass


class FakeVoice:
    def synthesize(self, text):
        return b"RIFF" + text.encode()


def make_client(stt=None, voices=None, ca_cert=None):
    tr = FakeTranslator()
    app = create_app(
        Settings(ollama_hosts=["http://gpu:11434"]),
        transcriber=stt or FakeSTT(),
        translator=tr,
        voices=voices if voices is not None else {},
        ca_cert=ca_cert,
    )
    return TestClient(app), tr


def pcm(seconds, amp):
    t = np.arange(int(16000 * seconds)) / 16000
    return (amp * np.sin(2 * np.pi * 200 * t) * 32767).astype("<i2").tobytes()


def test_index_and_status():
    client, _ = make_client()
    with client:
        assert "Voice" in client.get("/").text
        assert client.get("/static/app.js").status_code == 200
        s = client.get("/api/status").json()
        assert s["stt"]["ready"] and s["ollama"][0]["up"]


def test_text_translate_endpoint():
    client, _ = make_client()
    with client:
        r = client.post("/api/translate", json={"text": "Goedemorgen"})
        assert r.json()["fa"] == "صبح بخیر همگی" and r.json()["source"] == "nl"
        r = client.post("/api/translate", json={"text": "صبح بخیر"})
        assert r.json()["nl"] == "Goedemorgen" and r.json()["target"] == "nl"
        assert client.post("/api/translate", json={"text": "  "}).status_code == 400


def collect(ws, until="tr_done"):
    msgs = []
    while True:
        m = ws.receive_json()
        msgs.append(m)
        if m["type"] in (until, "error"):
            return msgs


def test_speech_over_websocket():
    client, tr = make_client()
    with client, client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "hello"
        ws.send_json({"type": "config", "model": "translategemma:12b", "style": "formal"})
        audio = pcm(1.0, 0.0005) + pcm(1.2, 0.3) + pcm(1.2, 0.0005)
        for i in range(0, len(audio), 3200):
            ws.send_bytes(audio[i : i + 3200])
        msgs = collect(ws)
        kinds = [m["type"] for m in msgs]
        assert "final" in kinds and kinds[-1] == "tr_done"
        final = next(m for m in msgs if m["type"] == "final")
        assert (final["text"], final["lang"]) == ("Goedemorgen allemaal", "nl")
        assert (msgs[-1]["text"], msgs[-1]["lang"]) == ("صبح بخیر همگی", "fa")
        assert "".join(m["text"] for m in msgs if m["type"] == "tr_delta") == "صبح بخیر همگی"
        assert tr.seen[0][2:] == ("translategemma:12b", "formal", "nl", "fa")


def test_typed_text_and_context():
    client, tr = make_client()
    with client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "text", "text": "Hallo"})
        collect(ws)
        ws.send_json({"type": "text", "text": "Hoe gaat het?"})
        collect(ws)
        assert tr.seen[1][1] == [("Hallo", "صبح بخیر همگی")]
        # the other way round, the same history is used reversed
        ws.send_json({"type": "text", "text": "خوبم ممنون"})
        msgs = collect(ws)
        assert msgs[0] == {"type": "final", "id": msgs[0]["id"], "lang": "fa", "text": "خوبم ممنون"}
        assert tr.seen[2][4:] == ("fa", "nl")
        assert tr.seen[2][1][0] == ("صبح بخیر همگی", "Hallo")
        ws.send_json({"type": "clear"})
        ws.send_json({"type": "text", "text": "Doei"})
        collect(ws)
        assert tr.seen[3][1] == []


def test_flush_on_stop():
    client, _ = make_client()
    with client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_bytes(pcm(0.5, 0.0005) + pcm(1.0, 0.3))  # still speaking
        ws.send_json({"type": "flush"})
        msgs = collect(ws)
        assert msgs[-1]["type"] == "tr_done"


def test_session_ids_increase():
    s = Session(Settings(), FakeSTT(), FakeTranslator(), None, send=None)
    assert s._new_id() < s._new_id()


def speak(ws, seconds=1.2):
    audio = pcm(0.8, 0.0005) + pcm(seconds, 0.3) + pcm(1.2, 0.0005)
    for i in range(0, len(audio), 3200):
        ws.send_bytes(audio[i : i + 3200])


def test_farsi_speech_is_translated_to_dutch_and_spoken():
    stt = FakeSTT()
    stt.speak_farsi = True
    client, tr = make_client(stt=stt, voices={"nl": FakeVoice()})
    with client, client.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        assert hello["voices"] == ["nl"]
        ws.send_json({"type": "config", "speak": ["nl", "fa"]})
        speak(ws)
        msgs = collect(ws, until="tts")
        final = next(m for m in msgs if m["type"] == "final")
        assert final["lang"] == "fa"
        done = next(m for m in msgs if m["type"] == "tr_done")
        assert (done["lang"], done["text"]) == ("nl", "Goedemorgen")
        assert msgs[-1]["type"] == "tts" and msgs[-1]["lang"] == "nl"
        assert stt.languages[-1] is None  # detected, not forced
        assert tr.seen[-1][4:] == ("fa", "nl")


def test_fixed_source_skips_detection():
    stt = FakeSTT()
    client, _ = make_client(stt=stt)
    with client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "config", "source": "fa"})
        speak(ws)
        msgs = collect(ws)
        assert next(m for m in msgs if m["type"] == "final")["lang"] == "fa"
        assert stt.languages[-1] == "fa"


def test_no_tts_without_voice_or_when_not_asked():
    client, _ = make_client(voices={"nl": FakeVoice()})
    with client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "text", "text": "Hallo"})  # -> Farsi, no Farsi voice
        collect(ws)
        ws.send_json({"type": "text", "text": "سلام"})  # -> Dutch, but speak not asked
        collect(ws)
        ws.send_json({"type": "text", "text": "Doei"})
        assert collect(ws)[-1]["type"] == "tr_done"


def test_drop_forgets_the_sentence_in_progress():
    client, tr = make_client()
    with client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_bytes(pcm(0.8, 0.0005) + pcm(1.0, 0.3))  # someone is talking...
        ws.send_json({"type": "drop"})  # ...and the phone starts speaking
        ws.send_json({"type": "text", "text": "Hallo"})
        msgs = collect(ws)
        assert not any(m["type"] == "final" and m["text"] == "Goedemorgen allemaal" for m in msgs)
        assert [s[0] for s in tr.seen] == ["Hallo"]


def test_pwa_files():
    client, _ = make_client()
    with client:
        m = client.get("/manifest.webmanifest")
        assert m.status_code == 200 and m.json()["display"] == "standalone"
        sw = client.get("/sw.js")
        assert sw.status_code == 200 and sw.headers["service-worker-allowed"] == "/"
        for icon in m.json()["icons"]:
            assert client.get(icon["src"]).status_code == 200
        assert client.get("/static/apple-touch-icon.png").status_code == 200
        assert client.get("/ca.crt").status_code == 404  # not running with --https


def test_ca_download(tmp_path):
    ca = tmp_path / "ca.crt"
    ca.write_text("-----BEGIN CERTIFICATE-----\n")
    client, _ = make_client(ca_cert=ca)
    with client:
        r = client.get("/ca.crt")
        assert r.status_code == 200 and r.headers["content-type"] == "application/x-x509-ca-cert"
        assert client.get("/api/status").json()["ca"] is True
