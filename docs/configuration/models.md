# Models

## Translation (Ollama)

Any chat model on Ollama that knows Persian works. The first two were compared on the same sentence,
Spoken style example - *"Hoi schat, ik ben over twintig minuten thuis. Zullen we
vanavond pizza bestellen?"*:

| Model | Size | Result | Notes |
|---|---|---|---|
| **`gemma4:12b`** (default) | ~8 GB | سلام عزیزم، تا بیست دقیقه دیگه می‌رسم خونه. امشب پیتزا سفارش بدیم؟ | natural spoken Farsi, fast (≈120 tokens/s on a desktop RTX GPU) |
| `translategemma:12b` | ~8 GB | سلام عزیزم، من طی بیست دقیقه به خانه می‌رسم. آیا امشب پیتزا سفارش دهیم؟ | Google's dedicated translation model; always formal, ignores the style and context |
| `gemma4:26b` / `gemma4:31b` | larger | | not compared; try them if you have the VRAM |

Voice sends `think: false`, so thinking models answer straight away; any
`<think>` text that still comes back is removed.

Switch models in the app (⚙) or with `VOICE_MODEL`. The model is kept loaded for
30 minutes after the last sentence (`keep_alive`), so the first sentence after a
break can take a few seconds longer.

## Speech recognition (Whisper)

| Backend | Model | When |
|---|---|---|
| `mlx` | `mlx-community/whisper-large-v3-turbo` (default) | Apple Silicon |
| `faster-whisper` | `large-v3-turbo` (default on CUDA) | NVIDIA GPU |
| `faster-whisper` | `small` (default on CPU) | CPU; try `medium` on a fast CPU for better Dutch |
| `faster-whisper` | `distil-large-v3` | English-only - **don't** use it for Dutch |

Any model name faster-whisper or mlx-whisper accepts works, for example a
Dutch fine-tune converted to CTranslate2.

## Farsi voices (Piper)

`fa_IR-gyro-medium` (default in the installer), `fa_IR-amir-medium`,
`fa_IR-reza_ibrahim-medium`, `fa_IR-ganji-medium`. Download one with:

```bash
python -m piper_tts.download_voices fa_IR-amir-medium --download-dir ~/.voice/voices
```
