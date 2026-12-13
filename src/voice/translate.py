"""Dutch <-> Farsi translation through one or more Ollama servers, streamed token by token."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator, Sequence

import httpx

log = logging.getLogger("voice.translate")

# System prompts per (target language, style). The input is always a live speech
# transcript, so it may lack punctuation or contain small recognition errors.
_TRANSCRIPT = (
    "The input is a speech transcript and may lack punctuation or contain small recognition "
    "errors: translate the intended meaning. "
)
STYLES = {
    ("fa", "spoken"): (
        "You are a live interpreter. Translate what the Dutch speaker says into natural, everyday "
        "spoken Persian (Farsi, as spoken in Iran, محاوره‌ای), the way a Persian speaker would say it. "
        "Keep names, numbers and the tone. "
        + _TRANSCRIPT
        + "Output only the Persian translation in Persian script, nothing else."
    ),
    ("fa", "formal"): (
        "You are a professional translator. Translate the Dutch text into correct, standard written "
        "Persian (Farsi, کتابی). Keep names, numbers and meaning exact. "
        + _TRANSCRIPT
        + "Output only the Persian translation in Persian script, nothing else."
    ),
    ("nl", "spoken"): (
        "You are a live interpreter. Translate what the Persian (Farsi) speaker says into natural, "
        "everyday spoken Dutch, the way a Dutch person would say it on the phone (je/jij unless the "
        "speaker is clearly formal). Keep names, numbers and the tone. "
        + _TRANSCRIPT
        + "Output only the Dutch translation, nothing else."
    ),
    ("nl", "formal"): (
        "You are a professional translator. Translate the Persian (Farsi) text into correct, polite "
        "Dutch (u-vorm). Keep names, numbers and meaning exact. "
        + _TRANSCRIPT
        + "Output only the Dutch translation, nothing else."
    ),
}

_TRANSLATEGEMMA = (
    "You are a professional {S} ({s}) to {T} ({t}) translator. Your goal is to accurately convey "
    "the meaning and nuances of the original {S} text while adhering to {T} grammar, vocabulary, "
    "and cultural sensitivities.\nProduce only the {T} translation, without any additional "
    "explanations or commentary. Please translate the following {S} text into {T}:\n\n\n{text}"
)
_NAMES = {"nl": "Dutch", "fa": "Persian"}


def build_messages(
    text: str,
    model: str,
    style: str = "spoken",
    context: Sequence[tuple[str, str]] = (),
    source: str = "nl",
    target: str = "fa",
) -> list[dict]:
    """Chat messages for one translation; earlier sentence pairs (source, target) keep it consistent."""
    if "translategemma" in model:
        # TranslateGemma is trained on one fixed prompt and no system message.
        prompt = _TRANSLATEGEMMA.format(S=_NAMES[source], s=source, T=_NAMES[target], t=target, text=text)
        return [{"role": "user", "content": prompt}]
    system = STYLES.get((target, style)) or STYLES[(target, "spoken")]
    msgs = [{"role": "system", "content": system}]
    for src, tgt in context:
        msgs.append({"role": "user", "content": src})
        msgs.append({"role": "assistant", "content": tgt})
    msgs.append({"role": "user", "content": text})
    return msgs


class ThinkFilter:
    """Drops <think>...</think> blocks from a token stream (thinking models)."""

    def __init__(self) -> None:
        self._buf = ""
        self._in = False

    def feed(self, chunk: str) -> str:
        self._buf += chunk
        out = []
        while self._buf:
            if self._in:
                end = self._buf.find("</think>")
                if end < 0:
                    self._buf = self._buf[-8:]
                    break
                self._buf = self._buf[end + 8 :]
                self._in = False
            else:
                start = self._buf.find("<think>")
                if start < 0:
                    # keep a possible partial "<think" at the end
                    keep = next(
                        (
                            k
                            for k in range(min(7, len(self._buf)), 0, -1)
                            if "<think>".startswith(self._buf[-k:])
                        ),
                        0,
                    )
                    out.append(self._buf[: len(self._buf) - keep])
                    self._buf = self._buf[len(self._buf) - keep :]
                    break
                out.append(self._buf[:start])
                self._buf = self._buf[start + 7 :]
                self._in = True
        return "".join(out)

    def end(self) -> str:
        rest, self._buf = ("" if self._in else self._buf), ""
        return rest


class Translator:
    def __init__(
        self, hosts: Sequence[str], model: str, style: str = "spoken", client: httpx.AsyncClient | None = None
    ) -> None:
        self.hosts = list(hosts)
        self.model = model
        self.style = style
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(120, connect=3))
        self._host: str | None = None
        self._host_checked = 0.0
        self._no_think: set[str] = set()  # models that reject the "think" option

    async def status(self) -> list[dict]:
        out = []
        for h in self.hosts:
            try:
                r = await self.client.get(f"{h}/api/tags", timeout=3)
                r.raise_for_status()
                models = sorted(m["name"] for m in r.json().get("models", []))
                out.append({"host": h, "up": True, "models": models})
            except Exception as e:
                out.append({"host": h, "up": False, "error": type(e).__name__, "models": []})
        return out

    async def host_for(self, model: str) -> str:
        if self._host and time.monotonic() - self._host_checked < 30 and model == self.model:
            return self._host
        up = []
        for s in await self.status():
            if not s["up"]:
                continue
            names = set(s["models"])
            if model in names or f"{model}:latest" in names:
                self._host, self._host_checked = s["host"], time.monotonic()
                return s["host"]
            up.append(s["host"])
        if up:
            raise RuntimeError(f"model {model} not found on {', '.join(up)} (ollama pull {model})")
        raise RuntimeError(f"no Ollama server reachable ({', '.join(self.hosts)})")

    async def stream(
        self,
        text: str,
        context: Sequence[tuple[str, str]] = (),
        model: str | None = None,
        style: str | None = None,
        source: str = "nl",
        target: str = "fa",
    ) -> AsyncIterator[str]:
        model = model or self.model
        host = await self.host_for(model)
        body: dict = {
            "model": model,
            "messages": build_messages(text, model, style or self.style, context, source, target),
            "stream": True,
            "keep_alive": "30m",
            "options": {"temperature": 0.2, "num_ctx": 2048},
        }
        if model not in self._no_think:
            body["think"] = False
        filt = ThinkFilter()
        for attempt in range(2):
            try:
                async with self.client.stream("POST", f"{host}/api/chat", json=body) as r:
                    if r.status_code == 400 and "think" in body and attempt == 0:
                        await r.aread()
                        self._no_think.add(model)
                        body.pop("think")
                        continue
                    if r.status_code >= 400:
                        raise RuntimeError(f"Ollama {r.status_code}: {(await r.aread()).decode()[:200]}")
                    async for line in r.aiter_lines():
                        if not line.strip():
                            continue
                        data = json.loads(line)
                        if "error" in data:
                            raise RuntimeError(f"Ollama: {data['error']}")
                        piece = filt.feed(data.get("message", {}).get("content", ""))
                        if piece:
                            yield piece
                        if data.get("done"):
                            break
                    tail = filt.end()
                    if tail:
                        yield tail
                    return
            except httpx.TransportError:
                self._host = None  # pick a host again next time
                raise

    async def translate(self, text: str, **kw) -> str:
        return "".join([p async for p in self.stream(text, **kw)]).strip()

    async def aclose(self) -> None:
        await self.client.aclose()
