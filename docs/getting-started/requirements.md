# Requirements

## Ollama with a translation model

Voice translates with a model on an [Ollama](https://ollama.com) server: on the
same Mac, or on another machine on your network. Pull the default model there:

```bash
ollama pull gemma4:12b
```

It needs about 8 GB of (V)RAM. [Models](../configuration/models.md) lists smaller and
bigger alternatives. Ollama listens on `localhost` only by default; to use it from
another machine, start it with `OLLAMA_HOST=0.0.0.0`.

## A machine for Whisper

Speech recognition runs where the Voice server runs:

| Where | Backend | Default model | Speed |
|---|---|---|---|
| Mac with Apple Silicon (M1 or later) | `mlx` | whisper-large-v3-turbo | well ahead of live speech |
| Linux / Windows with an NVIDIA GPU | `faster-whisper` (CUDA) | large-v3-turbo | well ahead of live speech |
| Intel Mac, or any CPU | `faster-whisper` (CPU, int8) | small | keeps up on 4+ cores |

The model is downloaded from Hugging Face on the first start (0.5 - 1.6 GB) and
cached in `~/.cache/huggingface`.

## A browser

Any current Chrome, Edge, Firefox or Safari. Browsers only give a page the
microphone on `http://localhost` or over `https://` - see
[Web version](web.md#https-for-other-devices) when the server is on another machine.

## Python

Python 3.10 - 3.13 (the macOS installer takes care of this).
