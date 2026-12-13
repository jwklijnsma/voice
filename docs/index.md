# Voice

**Dutch ⇄ Farsi, live, and entirely on your own machines.**

Voice listens to your microphone, hears whether someone speaks Dutch or Farsi
with [Whisper](https://github.com/openai/whisper), and translates every sentence
into the other language with a model on your own [Ollama](https://ollama.com)
server. The translation streams in while people are still talking, and can be
spoken aloud. It also works for **phone calls** on speaker. Nothing goes to a
cloud service.

![Voice in the browser](assets/screenshot-light.png)

<div class="grid cards" markdown>

-   :material-apple: **[macOS app](getting-started/macos.md)**

    One install script, then *Voice* in Launchpad. Whisper runs on the Apple GPU.

-   :material-cellphone: **[Phone app and calls](getting-started/phone.md)**

    iPhone and Android. Translate a phone call on speaker, both ways.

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
| **Two-way** | Dutch → Farsi and Farsi → Dutch; the language is detected per sentence |
| **Live** | Text appears while someone speaks; each sentence is translated the moment they pause, token by token |
| **Phone calls** | Put the call on speaker: Voice shows the Farsi and says the Dutch aloud for the caller |
| **Phone app** | Install it on iPhone or Android from the browser; no app store |
| **Local AI** | Whisper (faster-whisper or MLX) for speech, any Ollama model for translation |
| **Spoken or formal** | Everyday Persian (محاوره‌ای) and *je/jij* Dutch, or written Persian (کتابی) and *u* Dutch |
| **Context-aware** | The last few sentences go along with each translation, so names and tone stay consistent |
| **Several Ollama servers** | Give a list; the first one that is up and has the model is used |
| **Speech** | Translations read aloud by local [Piper](https://github.com/OHF-Voice/piper1-gpl) voices or the phone's own voice |
| **Large view** | Farsi in big type, to turn the screen towards the reader |
| **Type too** | Type Dutch or Farsi instead of speaking; copy or download the conversation |
| **macOS, web, phone** | A Mac app (Apple Silicon or Intel), a server with a web UI, and a phone app |

## The big picture

```mermaid
flowchart LR
    mic["🎙 Microphone<br/>(phone / browser)"] -- "16 kHz audio<br/>WebSocket" --> vad["Sentence<br/>detection"]
    vad --> stt["Whisper<br/>Dutch or Farsi?"]
    stt -- "text" --> llm["Ollama<br/>(gemma4:12b)"]
    llm -- "other language,<br/>streamed" --> ui["Phone / browser"]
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
