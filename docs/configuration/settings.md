# Settings

Every setting is an environment variable; most also have a flag on `voice serve`.
Flags win over environment variables.

| Variable | Flag | Default | |
|---|---|---|---|
| `VOICE_OLLAMA_URL` | `--ollama` | `http://localhost:11434` | Ollama URL(s), comma separated. The first that is up and has the model is used; the choice is checked again every 30 s, so a server going down fails over |
| `VOICE_MODEL` | `--model` | `gemma4:12b` | Ollama model for translation |
| `VOICE_STYLE` | `--style` | `spoken` | `spoken` or `formal` |
| `VOICE_SOURCE` | `--source` | `auto` | who speaks: `auto` (Dutch and Farsi, detected per sentence), `nl` or `fa` |
| `VOICE_STT_BACKEND` | `--stt-backend` | `auto` | `mlx` (Apple Silicon), `faster-whisper`, or `auto` |
| `VOICE_STT_MODEL` | `--stt-model` | per backend | Whisper model, see [Models](models.md) |
| `VOICE_STT_DEVICE` | `--stt-device` | `auto` | `cuda` or `cpu` for faster-whisper |
| `VOICE_SILENCE_MS` | `--silence-ms` | `650` | pause that ends a sentence |
| `VOICE_MAX_SEGMENT_S` | | `12` | longest piece of speech before it is cut at the quietest moment |
| `VOICE_CONTEXT_TURNS` | | `3` | earlier sentence pairs sent along with each translation |
| `VOICE_TTS_VOICE` | `--tts-voice` | *(device voice)* | path to a Piper `.onnx` voice for spoken Farsi |
| `VOICE_TTS_VOICE_NL` | `--tts-voice-nl` | *(device voice)* | path to a Piper `.onnx` voice for spoken Dutch |
| | `--host` / `--port` | `127.0.0.1` / `8765` | where the server listens |
| | `--https` | | HTTPS with a local certificate, for phones; binds to all addresses |
| | `--tls-dir` / `--tls-host` | `~/.voice/tls` | where `--https` keeps its certificates; extra names for it |
| | `--ssl-certfile` / `--ssl-keyfile` | | HTTPS with your own certificate |
| | `--open` | | open the browser after start |

`OLLAMA_HOST` is used when `VOICE_OLLAMA_URL` is not set.

## Commands

```text
voice serve              start the web app
voice check              check Ollama, the model and speech recognition
voice translate "tekst"  translate Dutch or Farsi text once (also reads stdin)
```

```console
$ voice translate --ollama http://192.168.1.20:11434 "Zullen we vanavond pizza bestellen?"
امشب پیتزا سفارش بدیم؟
$ voice translate "ساعت چند است؟"
Hoe laat is het?
```
