# Voice

**Speak Dutch, read Farsi - live, and entirely on your own machines.**

Voice listens to your microphone, writes down what you say in Dutch with
[Whisper](https://github.com/openai/whisper) and translates every sentence into
Persian (Farsi) with a model on your own [Ollama](https://ollama.com) server.
The translation streams in while you are still talking. Nothing goes to a cloud
service.

![Voice in the browser](assets/screenshot-light.png)

<div class="grid cards" markdown>

-   :material-apple: **[macOS app](getting-started/macos.md)**

    One install script, then *Voice* in Launchpad. Whisper runs on the Apple GPU.

-   :material-web: **[Web version](getting-started/web.md)**

    Run the server on a Linux box with a GPU and use it from any browser.

-   :material-tune: **[Models](configuration/models.md)**

    Which Ollama model translates best, and which Whisper model to use.

-   :material-lifebuoy: **[Troubleshooting](troubleshooting.md)**

    Microphone permission, slow translations, Whisper inventing text.

</div>

## Features

| Feature | What you get |
|---|---|
| **Live** | Dutch appears while you speak; each sentence is translated the moment you pause, token by token |
| **Local AI** | Whisper (faster-whisper or MLX) for speech, any Ollama model for translation |
| **Spoken or formal Farsi** | Everyday محاوره‌ای Persian, or standard written کتابی Persian |
| **Context-aware** | The last few sentences go along with each translation, so names and tone stay consistent |
| **Several Ollama servers** | Give a list; the first one that is up and has the model is used |
| **Farsi speech** | Optional: the translation read aloud by a local [Piper](https://github.com/OHF-Voice/piper1-gpl) voice |
| **Large view** | Farsi only, in big type, to turn the screen towards the listener |
| **Type too** | Type Dutch instead of speaking; copy or download the conversation |
| **macOS and web** | A Mac app (Apple Silicon or Intel), or a server with a web UI for any browser |

## The big picture

```mermaid
flowchart LR
    mic["🎙 Microphone<br/>(browser)"] -- "16 kHz audio<br/>WebSocket" --> vad["Sentence<br/>detection"]
    vad --> stt["Whisper<br/>(Dutch)"]
    stt -- "Dutch text" --> llm["Ollama<br/>(gemma4:12b)"]
    llm -- "Farsi, streamed" --> ui["Browser"]
    llm -.-> tts["Piper voice<br/>(optional)"] -.-> ui
```

See [How it works](reference/how-it-works.md) for the details.

## Quick start

=== "macOS"

    ```bash
    curl -fsSL https://raw.githubusercontent.com/jwklijnsma/voice/main/scripts/install-macos.sh \
      | bash -s -- --ollama http://192.168.1.20:11434
    ```

    Then open **Voice** from Launchpad.

=== "Any OS with Python"

    ```bash
    pip install "voice[whisper,tts] @ git+https://github.com/jwklijnsma/voice.git"
    voice serve --ollama http://192.168.1.20:11434 --open
    ```

=== "Docker"

    ```bash
    docker build -t voice https://github.com/jwklijnsma/voice.git
    docker run -p 8765:8765 -e VOICE_OLLAMA_URL=http://192.168.1.20:11434 voice
    ```

Make sure the translation model is on your Ollama server: `ollama pull gemma4:12b`.
