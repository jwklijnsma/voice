# HTTP and WebSocket API

## `GET /api/status`

```json
{
  "version": "0.2.0",
  "stt": {"ready": true, "backend": "mlx", "model": "mlx-community/whisper-large-v3-turbo"},
  "ollama": [{"host": "http://192.168.1.20:11434", "up": true, "models": ["gemma4:12b"]}],
  "model": "gemma4:12b", "style": "spoken", "source": "auto",
  "voices": ["fa", "nl"], "silence_ms": 650, "ca": true
}
```

`voices`: languages the server can speak; `ca`: running with `--https` (the
certificate authority is at `/ca.crt`).

## `POST /api/translate`

```console
$ curl -s localhost:8765/api/translate -H 'content-type: application/json' \
    -d '{"text": "Goedemorgen", "style": "formal"}'
{"nl":"Goedemorgen","fa":"صبح بخیر","source":"nl","target":"fa"}
```

`source` (`nl` or `fa`) is guessed from the script when left out; `model` and
`style` are optional.

## Phone app

`/manifest.webmanifest` and `/sw.js` make the page installable; `/ca.crt` serves the
public certificate of the local authority when running with `--https`.

## `WS /ws`

**Client → server**

| Message | |
|---|---|
| binary | 16-bit little-endian mono PCM at 16 kHz, any chunk size |
| `{"type":"config","model":"…","style":"spoken","source":"auto","silence_ms":650,"speak":["nl"]}` | change settings for this connection; `speak` = languages the server should send speech for |
| `{"type":"flush"}` | end the current sentence now (microphone stopped) |
| `{"type":"drop"}` | forget the sentence in progress (the device is about to speak) |
| `{"type":"text","text":"…","lang":"nl"}` | translate typed text; `lang` optional |
| `{"type":"clear"}` | forget the translation context |

**Server → client** (JSON; `id` ties the messages of one sentence together)

| `type` | Fields |
|---|---|
| `hello` | `stt`, `model`, `voices`, `source` |
| `level` | `rms`, `speaking` - about 10 per second |
| `partial` | `id`, `lang`, `text` - guess while speaking |
| `final` | `id`, `lang`, `text`, `stt_ms`, `audio_s` - `lang` is what was spoken |
| `tr_delta` | `id`, `lang`, `text` - next piece of the translation; `lang` is the target |
| `tr_done` | `id`, `lang`, `text`, `model`, `ms`, `first_ms` |
| `tts` | `id`, `lang`, `wav` - base64 WAV of the translation |
| `discard` | `id` - the sound was not speech |
| `error` | `id` (optional), `message` |
