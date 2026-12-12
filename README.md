# Voice

**Speak Dutch, read Farsi - live, with local AI.**

Voice listens to your microphone, transcribes Dutch with Whisper and translates
each sentence into Persian (Farsi) with a model on your own Ollama server. The
translation streams in while you talk. Runs as a **macOS app** or as a **web app**
in any browser; nothing goes to a cloud service.

![Voice](docs/assets/screenshot-light.png)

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

## Features

- Live Dutch transcript while you speak; Farsi streamed per sentence as soon as you pause
- Whisper via **MLX** (Apple GPU) or **faster-whisper** (CUDA / CPU)
- Any Ollama model; several Ollama servers with automatic failover
- **Spoken** (محاوره‌ای) or **formal** (کتابی) Farsi, with conversation context
- Optional Farsi speech output with a local Piper voice
- Large Farsi-only view to show the listener; type instead of speak; copy / download

## Development

```bash
pip install -e ".[dev]" && pytest -q && ruff check .
```

See [Development](https://jwklijnsma.github.io/voice/reference/development/).

## Licence

MIT
