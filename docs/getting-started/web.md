# Web version (server + browser)

Run the Voice server on any machine - ideally one with an NVIDIA GPU next to your
Ollama server - and open it in a browser on your Mac, laptop or tablet.

## With pip

```bash
python3 -m venv ~/voice && . ~/voice/bin/activate
pip install "voice[whisper,tts] @ git+https://github.com/jwklijnsma/voice.git"
voice check --ollama http://192.168.1.20:11434      # Ollama, model and Whisper OK?
voice serve --ollama http://192.168.1.20:11434 --host 0.0.0.0 \
  --ssl-certfile voice.pem --ssl-keyfile voice-key.pem
```

With an NVIDIA GPU, faster-whisper uses CUDA automatically and picks
`large-v3-turbo`. It needs the CUDA 12 cuBLAS and cuDNN 9 libraries; the easiest
way is `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12` in the same venv.

## With Docker

```bash
docker build -t voice https://github.com/jwklijnsma/voice.git
docker run -d --name voice -p 8765:8765 \
  -e VOICE_OLLAMA_URL=http://192.168.1.20:11434 \
  -v voice-cache:/root/.cache voice
```

The image runs Whisper `small` on the CPU and includes the Farsi Piper voice.

## HTTPS for other devices

Browsers only allow the microphone on `https://` or `http://localhost`. For any
other address, give the server a certificate. With [mkcert](https://github.com/FiloSottile/mkcert):

```bash
mkcert -install                      # on the machine with the browser
mkcert -cert-file voice.pem -key-file voice-key.pem voice.lan 192.168.1.30
voice serve --host 0.0.0.0 --ssl-certfile voice.pem --ssl-keyfile voice-key.pem
```

…or put Voice behind a reverse proxy that already has a certificate (it needs
WebSocket support for `/ws`).

!!! warning "No login"
    Voice has no authentication. Run it on a trusted network or behind a reverse
    proxy with authentication.

## As a service (systemd)

```ini title="/etc/systemd/system/voice.service"
[Unit]
Description=Voice - Dutch to Farsi
After=network-online.target

[Service]
User=voice
Environment=VOICE_OLLAMA_URL=http://192.168.1.20:11434
ExecStart=/opt/voice/bin/voice serve --host 0.0.0.0 --ssl-certfile /etc/voice/voice.pem --ssl-keyfile /etc/voice/voice-key.pem
Restart=on-failure

[Install]
WantedBy=multi-user.target
```
