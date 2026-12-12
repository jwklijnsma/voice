"""End-to-end through the WebSocket with a fake Whisper and a fake Ollama."""

import threading

import numpy as np
from fastapi.testclient import TestClient

from voice.config import Settings
from voice.server import create_app
from voice.session import Session


class FakeSTT:
    name, model_name = "fake", "fake-whisper"

    def __init__(self):
        self.lock = threading.Lock()
        self.calls = 0

    ready = True

    def info(self):
        return {"ready": True, "backend": self.name, "model": self.model_name}

    def transcribe(self, audio, *, final, prompt=""):
        self.calls += 1
        return "Goedemorgen allemaal" if final else "Goedemorgen"


class FakeTranslator:
    def __init__(self):
        self.seen = []

    async def status(self):
        return [{"host": "http://gpu:11434", "up": True, "models": ["gemma4:12b"]}]

    async def stream(self, text, context=(), model=None, style=None):
        self.seen.append((text, list(context), model, style))
        for piece in ["صبح ", "بخیر ", "همگی"]:
            yield piece

    async def translate(self, text, **kw):
        return "".join([p async for p in self.stream(text, **kw)])

    async def aclose(self):
        pass


def make_client():
    tr = FakeTranslator()
    app = create_app(Settings(ollama_hosts=["http://gpu:11434"]), transcriber=FakeSTT(), translator=tr)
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
        assert r.json()["fa"] == "صبح بخیر همگی"
        assert client.post("/api/translate", json={"text": "  "}).status_code == 400


def collect(ws, until="fa_done"):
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
        assert "final" in kinds and kinds[-1] == "fa_done"
        final = next(m for m in msgs if m["type"] == "final")
        assert final["nl"] == "Goedemorgen allemaal"
        assert msgs[-1]["fa"] == "صبح بخیر همگی"
        assert "".join(m["text"] for m in msgs if m["type"] == "fa_delta") == "صبح بخیر همگی"
        assert tr.seen[0][2:] == ("translategemma:12b", "formal")


def test_typed_text_and_context():
    client, tr = make_client()
    with client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "text", "text": "Hallo"})
        collect(ws)
        ws.send_json({"type": "text", "text": "Hoe gaat het?"})
        collect(ws)
        assert tr.seen[1][1] == [("Hallo", "صبح بخیر همگی")]
        ws.send_json({"type": "clear"})
        ws.send_json({"type": "text", "text": "Doei"})
        collect(ws)
        assert tr.seen[2][1] == []


def test_flush_on_stop():
    client, _ = make_client()
    with client, client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_bytes(pcm(0.5, 0.0005) + pcm(1.0, 0.3))  # still speaking
        ws.send_json({"type": "flush"})
        msgs = collect(ws)
        assert msgs[-1]["type"] == "fa_done"


def test_session_ids_increase():
    s = Session(Settings(), FakeSTT(), FakeTranslator(), None, send=None)
    assert s._new_id() < s._new_id()
