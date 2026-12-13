# voice server for a Linux box (CPU Whisper). Browse to it over https from your Mac,
# or run it on the Mac itself with Docker and open http://localhost:8765.
#
#   docker build -t voice .
#   docker run -p 8765:8765 -e VOICE_OLLAMA_URL=http://192.168.1.20:11434 -v voice-cache:/root/.cache voice
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[whisper,tts]" \
 && mkdir -p /voices && cd /voices \
 && (python -m piper_tts.download_voices fa_IR-gyro-medium nl_NL-mls-medium || true)

ENV VOICE_TTS_VOICE=/voices/fa_IR-gyro-medium.onnx \
    VOICE_TTS_VOICE_NL=/voices/nl_NL-mls-medium.onnx \
    VOICE_STT_MODEL=small
EXPOSE 8765
# Phones need https: add --https (certificates are kept in /root/.voice/tls; mount a volume there)
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/status')"
CMD ["voice", "serve", "--host", "0.0.0.0", "--port", "8765"]
