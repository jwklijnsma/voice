# HTTP and WebSocket API

## `GET /api/status`

```json
{
  "version": "0.1.0",
  "stt": {"ready": true, "backend": "mlx", "model": "mlx-community/whisper-large-v3-turbo"},
  "ollama": [{"host": "http://192.168.1.20:11434", "up": true, "models": ["gemma4:12b"]}],
  "model": "gemma4:12b", "style": "spoken", "tts": true, "silence_ms": 650
}
```

## `POST /api/translate`

```console
$ curl -s localhost:8765/api/translate -H 'content-type: application/json' \
    -d '{"text": "Goedemorgen", "style": "formal"}'
{"nl":"Goedemorgen","fa":"صبح بخیر"}
```

`model` and `style` are optional.

## `WS /ws`

**Client → server**

| Message | |
|---|---|
| binary | 16-bit little-endian mono PCM at 16 kHz, any chunk size |
| `{"type":"config","model":"…","style":"spoken","silence_ms":650,"speak":true}` | change settings for this connection |
| `{"type":"flush"}` | end the current sentence now (microphone stopped) |
| `{"type":"text","text":"…"}` | translate typed Dutch |
| `{"type":"clear"}` | forget the translation context |

**Server → client** (JSON; `id` ties the messages of one sentence together)

| `type` | Fields |
|---|---|
| `hello` | `stt`, `model`, `tts` |
| `level` | `rms`, `speaking` - about 10 per second |
| `partial` | `id`, `nl` - guess while speaking |
| `final` | `id`, `nl`, `stt_ms`, `audio_s` |
| `fa_delta` | `id`, `text` - next piece of the translation |
| `fa_done` | `id`, `fa`, `model`, `ms`, `first_ms` |
| `tts` | `id`, `wav` - base64 WAV of the Farsi, when speech is on |
| `discard` | `id` - the sound was not speech |
| `error` | `id` (optional), `message` |
