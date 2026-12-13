# Voice

**Dutch ⇄ Farsi, live, with local AI - also for phone calls.**

Voice listens to your microphone, hears whether someone speaks Dutch or Farsi
(Whisper) and translates each sentence into the other language with a model on your
own Ollama server. The translation streams in while people talk and can be spoken
aloud. Runs as a **phone app** (iPhone / Android), a **macOS app** or a **web app**;
nothing goes to a cloud service.

<img src="docs/assets/screenshot-phone.png" alt="Voice on a phone" width="300">

📖 **Docs: https://jwklijnsma.github.io/voice/**

## Quick start

**macOS** (Apple Silicon or Intel):

```bash
curl -fsSL https://raw.githubusercontent.com/jwklijnsma/voice/main/scripts/install-macos.sh \
  | bash -s -- --ollama http://192.168.1.20:11434
```

Then open **Voice** from Launchpad.

**Any OS with Python 3.10 - 3.13:**

```bash
pip install "voice[whisper,tts] @ git+https://github.com/jwklijnsma/voice.git"
voice serve --ollama http://192.168.1.20:11434 --open
```

**Docker:**

```bash
docker build -t voice https://github.com/jwklijnsma/voice.git
docker run -p 8765:8765 -e VOICE_OLLAMA_URL=http://192.168.1.20:11434 voice
```

On the Ollama server: `ollama pull gemma4:12b`.

**Phone / phone calls:** run the server with `voice serve --https` (or install the Mac
app with `--phones`), trust its certificate on the phone once, then *Add to Home
Screen*. For a call, put it on speaker next to the Voice phone: the caller's Dutch
appears in Farsi, and your Farsi is spoken in Dutch.
See [Phone app and calls](https://jwklijnsma.github.io/voice/getting-started/phone/).

## Features

- Two-way: Dutch → Farsi and Farsi → Dutch, language detected per sentence
- Phone calls on speaker: Farsi on screen, Dutch spoken aloud for the caller
- Live transcript while someone speaks; translation streamed per sentence as soon as they pause
- Whisper via **MLX** (Apple GPU) or **faster-whisper** (CUDA / CPU)
- Any Ollama model; several Ollama servers with automatic failover
- **Spoken** (محاوره‌ای, je/jij) or **formal** (کتابی, u), with conversation context
- Speech output with local Piper voices or the phone's own voice
- Installable phone app (PWA), large Farsi view, type instead of speak, copy / download

## Development

```bash
pip install -e ".[dev]" && pytest -q && ruff check .
```

See [Development](https://jwklijnsma.github.io/voice/reference/development/).

## Licence

MIT
