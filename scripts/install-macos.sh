#!/usr/bin/env bash
# Install voice on macOS and add "Voice" to ~/Applications (Launchpad / Dock).
#
#   curl -fsSL https://raw.githubusercontent.com/jwklijnsma/voice/main/scripts/install-macos.sh | bash -s -- --ollama http://192.168.1.20:11434
#
# Options:
#   --ollama URL[,URL]   Ollama server(s) to translate with (default http://localhost:11434)
#   --model NAME         Ollama model (default gemma4:12b)
#   --voice NAME         Piper Farsi voice for spoken output (default fa_IR-gyro-medium, "none" to skip)
#   --source PATH|URL    install from a local checkout or another git URL
set -euo pipefail

OLLAMA="${VOICE_OLLAMA_URL:-http://localhost:11434}"
MODEL="${VOICE_MODEL:-gemma4:12b}"
VOICE="fa_IR-gyro-medium"
SOURCE="git+https://github.com/jwklijnsma/voice.git"
HOME_DIR="$HOME/.voice"

while [ $# -gt 0 ]; do
  case "$1" in
    --ollama) OLLAMA="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --voice) VOICE="$2"; shift 2 ;;
    --source) SOURCE="$2"; shift 2 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 1 ;;
  esac
done

[ "$(uname -s)" = Darwin ] || { echo "This installer is for macOS; on Linux use pip or Docker (see the docs)." >&2; exit 1; }

# A Python with wheels for the speech libraries (3.10 - 3.13).
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(not ((3,10) <= sys.version_info[:2] <= (3,13)))'; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then
  command -v brew >/dev/null 2>&1 || { echo "Install Python 3.12 first (https://www.python.org or Homebrew)." >&2; exit 1; }
  echo "Installing Python 3.12 with Homebrew…"
  brew install python@3.12
  PY="$(brew --prefix)/bin/python3.12"
fi

if [ "$(uname -m)" = arm64 ]; then
  EXTRAS="mlx,tts"      # Whisper on the Apple GPU through MLX
else
  EXTRAS="whisper,tts"  # Intel Mac: faster-whisper on the CPU
fi
[ "$VOICE" = none ] && EXTRAS="${EXTRAS%,tts}"

echo "Creating $HOME_DIR/venv with $PY…"
mkdir -p "$HOME_DIR/voices"
"$PY" -m venv "$HOME_DIR/venv"
"$HOME_DIR/venv/bin/pip" install -q --upgrade pip
if [ -d "$SOURCE" ]; then
  "$HOME_DIR/venv/bin/pip" install -q "$(cd "$SOURCE" && pwd)[$EXTRAS]"
else
  "$HOME_DIR/venv/bin/pip" install -q "voice[$EXTRAS] @ $SOURCE"
fi

TTS_LINE=""
if [ "$VOICE" != none ]; then
  echo "Downloading the Farsi voice $VOICE…"
  ( cd "$HOME_DIR/voices" && "$HOME_DIR/venv/bin/python" -m piper_tts.download_voices "$VOICE" ) \
    && TTS_LINE="export VOICE_TTS_VOICE=\"$HOME_DIR/voices/$VOICE.onnx\""
fi

cat > "$HOME_DIR/env" <<EOF
# Settings for the Voice app; edit and restart Voice to apply.
export VOICE_OLLAMA_URL="$OLLAMA"
export VOICE_MODEL="$MODEL"
export VOICE_STYLE="spoken"
$TTS_LINE
EOF

# Launcher: starts the server if it isn't running, then opens the page.
cat > "$HOME_DIR/start.sh" <<'EOF'
#!/bin/bash
. "$HOME/.voice/env"
if ! curl -fs -o /dev/null http://127.0.0.1:8765/api/status; then
  nohup "$HOME/.voice/venv/bin/voice" serve --port 8765 >"$HOME/.voice/voice.log" 2>&1 &
  for _ in $(seq 1 40); do
    curl -fs -o /dev/null http://127.0.0.1:8765/api/status && break
    sleep 0.25
  done
fi
open "http://127.0.0.1:8765/"
EOF
cat > "$HOME_DIR/stop.sh" <<'EOF'
#!/bin/bash
pkill -f "$HOME/.voice/venv/bin/voice serve" && echo "Voice stopped." || echo "Voice was not running."
EOF
chmod +x "$HOME_DIR/start.sh" "$HOME_DIR/stop.sh"

mkdir -p "$HOME/Applications"
osacompile -o "$HOME/Applications/Voice.app" -e "do shell script \"$HOME_DIR/start.sh\""
mkdir -p "$HOME/.local/bin"
ln -sf "$HOME_DIR/venv/bin/voice" "$HOME/.local/bin/voice"

echo
echo "Installed. Open \"Voice\" from ~/Applications or Launchpad, or run: $HOME_DIR/start.sh"
echo "Settings: $HOME_DIR/env   Log: $HOME_DIR/voice.log   Stop: $HOME_DIR/stop.sh"
echo "The first start downloads the Whisper model (about 1.6 GB)."
"$HOME_DIR/venv/bin/voice" check --ollama "$OLLAMA" --model "$MODEL" || true
