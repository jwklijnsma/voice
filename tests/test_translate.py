import json

import httpx
import pytest

from voice.config import guess_lang, other
from voice.stt import clean, pick_language
from voice.translate import ThinkFilter, Translator, build_messages


def test_messages_carry_context():
    msgs = build_messages("Hoe gaat het?", "gemma4:12b", "spoken", [("Hallo", "سلام")])
    assert msgs[0]["role"] == "system" and "spoken Persian" in msgs[0]["content"]
    assert [m["role"] for m in msgs[1:]] == ["user", "assistant", "user"]
    assert msgs[-1]["content"] == "Hoe gaat het?"


def test_formal_style():
    assert "written Persian" in build_messages("x", "qwen3", "formal")[0]["content"]


def test_farsi_to_dutch():
    msgs = build_messages("سلام", "gemma4:12b", "spoken", [("خوبی؟", "Gaat het?")], source="fa", target="nl")
    assert "spoken Dutch" in msgs[0]["content"]
    assert msgs[1]["content"] == "خوبی؟" and msgs[2]["content"] == "Gaat het?"
    assert "u-vorm" in build_messages("x", "m", "formal", source="fa", target="nl")[0]["content"]
    tg = build_messages("سلام", "translategemma:12b", source="fa", target="nl")[0]["content"]
    assert "Persian (fa) to Dutch (nl)" in tg


def test_translategemma_uses_its_own_prompt():
    msgs = build_messages("Goedemorgen", "translategemma:12b", "spoken", [("a", "b")])
    assert len(msgs) == 1 and msgs[0]["role"] == "user"
    assert msgs[0]["content"].endswith("Goedemorgen")
    assert "Dutch (nl) to Persian (fa)" in msgs[0]["content"]


@pytest.mark.parametrize(
    "chunks",
    [
        ["<think>hmm</think>سلام"],
        ["<thi", "nk>reason", "ing</thi", "nk>سل", "ام"],
        ["سلام"],
    ],
)
def test_think_filter(chunks):
    f = ThinkFilter()
    out = "".join(f.feed(c) for c in chunks) + f.end()
    assert out == "سلام"


def test_clean_drops_whisper_hallucinations():
    assert clean("Ondertiteling door de Amara.org gemeenschap") == ""
    assert clean("  ...  ") == ""
    assert clean("[MUZIEK]") == ""
    assert clean("Ik luister graag naar muziek.") == "Ik luister graag naar muziek."
    assert clean(" Hallo   daar ") == "Hallo daar"


def fake_ollama(reply: str, models=("gemma4:12b",), reject_think=False):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            if "down" in request.url.host:
                raise httpx.ConnectError("down")
            return httpx.Response(200, json={"models": [{"name": m} for m in models]})
        body = json.loads(request.content)
        calls.append(body)
        if reject_think and "think" in body:
            return httpx.Response(400, json={"error": "model does not support thinking"})
        lines = [json.dumps({"message": {"content": ch}, "done": False}) for ch in reply]
        lines.append(json.dumps({"message": {"content": ""}, "done": True}))
        return httpx.Response(200, text="\n".join(lines))

    return httpx.MockTransport(handler), calls


async def test_stream_picks_first_host_with_model():
    transport, calls = fake_ollama("سلام دنیا")
    tr = Translator(
        ["http://down:1", "http://gpu:11434"], "gemma4:12b", client=httpx.AsyncClient(transport=transport)
    )
    assert await tr.translate("Hallo wereld") == "سلام دنیا"
    assert calls[0]["think"] is False and calls[0]["stream"] is True
    await tr.aclose()


async def test_retries_without_think_option():
    transport, calls = fake_ollama("باشه", reject_think=True)
    tr = Translator(["http://gpu:11434"], "gemma4:12b", client=httpx.AsyncClient(transport=transport))
    assert await tr.translate("Oké") == "باشه"
    assert "think" not in calls[-1]
    await tr.aclose()


async def test_missing_model_is_reported():
    transport, _ = fake_ollama("x", models=("llama3:8b",))
    tr = Translator(["http://gpu:11434"], "gemma4:12b", client=httpx.AsyncClient(transport=transport))
    with pytest.raises(RuntimeError, match="ollama pull gemma4:12b"):
        await tr.translate("Hallo")
    await tr.aclose()


def test_clean_drops_farsi_subtitle_lines():
    assert clean("زیرنویس توسط ...") == ""
    assert clean("سلام، خوبی؟") == "سلام، خوبی؟"


def test_pick_language_only_dutch_or_farsi():
    assert pick_language([("fa", 0.6), ("ar", 0.3)]) == "fa"
    assert pick_language([("ar", 0.7), ("nl", 0.2)]) == "fa"  # Farsi heard as Arabic
    assert pick_language([("de", 0.5), ("fa", 0.1)]) == "nl"  # short Dutch heard as German
    assert pick_language([("nl", 0.9), ("fa", 0.05)]) == "nl"
    assert pick_language([("ja", 0.9)], fallback="fa") == "fa"


def test_guess_lang_by_script():
    assert guess_lang("Hoe gaat het?") == "nl"
    assert guess_lang("حالت چطوره؟") == "fa"
    assert other("nl") == "fa" and other("fa") == "nl"


async def test_stream_passes_direction():
    transport, calls = fake_ollama("Hallo")
    tr = Translator(["http://gpu:11434"], "gemma4:12b", client=httpx.AsyncClient(transport=transport))
    assert await tr.translate("سلام", source="fa", target="nl") == "Hallo"
    assert "spoken Dutch" in calls[-1]["messages"][0]["content"]
    await tr.aclose()
