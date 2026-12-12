# macOS app

The installer puts Voice in its own Python environment under `~/.voice`, downloads
a Farsi voice, and adds **Voice** to `~/Applications` (so it shows up in Launchpad
and Spotlight, and you can keep it in the Dock).

```bash
curl -fsSL https://raw.githubusercontent.com/jwklijnsma/voice/main/scripts/install-macos.sh \
  | bash -s -- --ollama http://192.168.1.20:11434
```

| Option | Default | |
|---|---|---|
| `--ollama URL[,URL]` | `http://localhost:11434` | Ollama server(s), tried in order |
| `--model NAME` | `gemma4:12b` | translation model |
| `--voice NAME` | `fa_IR-gyro-medium` | Piper voice for spoken Farsi; `none` to skip |
| `--source PATH` | GitHub `main` | install from a local checkout |

On Apple Silicon it installs the **MLX** Whisper backend, which runs on the GPU;
on an Intel Mac it installs **faster-whisper** on the CPU.

## Start and stop

- Open **Voice** from Launchpad: it starts the server in the background (if it isn't
  running yet) and opens `http://127.0.0.1:8765` in your default browser.
- The first time, the browser asks for the microphone: allow it.
- The first start downloads the Whisper model; the *STT loading…* pill turns green
  when it is ready.
- Stop the server with `~/.voice/stop.sh`.

## Change settings

Edit `~/.voice/env`, then stop and start Voice:

```bash
export VOICE_OLLAMA_URL="http://192.168.1.20:11434,http://localhost:11434"
export VOICE_MODEL="gemma4:12b"
export VOICE_STYLE="spoken"
export VOICE_TTS_VOICE="$HOME/.voice/voices/fa_IR-gyro-medium.onnx"
```

The model, the Farsi style and the pause length can also be changed in the app
(⚙), per browser. All settings: [Settings](../configuration/settings.md).

## Update

Run the installer again; it keeps `~/.voice/env` only if you pass the same options,
so note your settings first.

## Uninstall

```bash
~/.voice/stop.sh; rm -rf ~/.voice ~/Applications/Voice.app ~/.local/bin/voice
```
