# Troubleshooting

Start with `voice check`: it shows which Ollama servers are up, translates one
test sentence and tells you which Whisper backend will be used.

## "The microphone needs https:// or http://localhost"

The browser blocks the microphone on plain `http://` to anything other than
`localhost`. Use HTTPS - see [Web version](getting-started/web.md#https-for-other-devices).

## The browser never asks for the microphone

macOS: *System Settings › Privacy & Security › Microphone* - allow your browser.
In the browser, check the site permissions of `127.0.0.1:8765`.

## Pill says "STT error"

Hover over it for the message. Usually no backend is installed
(`pip install 'voice[mlx]'` or `'voice[whisper]'`), or the Whisper model could not
be downloaded (no internet the first time).

## "gemma4:12b not pulled" / "Ollama offline"

Run `ollama pull gemma4:12b` on the Ollama server, or pick another model in ⚙. If
the server is on another machine, Ollama must listen there on the network
(`OLLAMA_HOST=0.0.0.0`) and port 11434 must be reachable.

## Sentences are cut in half

Speak with shorter pauses or set the pause to **1 s** in ⚙ (`VOICE_SILENCE_MS=1000`).

## The translation lags behind

- The first sentence after a break loads the model into (V)RAM - a few seconds.
- On a CPU, use a smaller Whisper model (`--stt-model base`) or move the server to
  a GPU machine.
- Use a faster translation model, or the Ollama server with the faster GPU first
  in `VOICE_OLLAMA_URL`.
- The meta line under each sentence shows how long the translation took.

## Whisper writes things nobody said

Typical "Ondertiteling door…" and similar lines from TV subtitles are filtered
out. If it still happens, the room is noisy: use a headset, or a microphone
closer to the speaker.

## Logs

`voice serve` logs to the terminal; the macOS app logs to `~/.voice/voice.log`.
