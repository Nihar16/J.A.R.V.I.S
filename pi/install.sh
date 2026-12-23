#!/usr/bin/env bash
# Sets Jarvis up to run all the time on a Raspberry Pi (or any Debian / Ubuntu machine):
# installs everything, downloads the speech models, and starts Jarvis at every boot.
#
# Run it from the jarvis folder, as your normal user (not with sudo):
#     bash pi/install.sh
# It's safe to run again, e.g. after a `git pull`.
set -euo pipefail

cd "$(dirname "$0")/.."
DIR="$(pwd)"
step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------- checks
[ "$(id -u)" -ne 0 ] || fail "Run this as your normal user, without sudo (it asks for your password when needed)."
case "$(uname -m)" in
    aarch64|arm64|x86_64) ;;
    *) fail "Jarvis needs a 64-bit system (this one is $(uname -m)). On a Raspberry Pi, install 'Raspberry Pi OS (64-bit)'." ;;
esac
case "$DIR" in *" "*) fail "Move the jarvis folder to a path without spaces (now: $DIR)." ;; esac
command -v apt-get >/dev/null || fail "This installer needs apt (Raspberry Pi OS, Debian or Ubuntu)."
command -v systemctl >/dev/null || fail "This installer needs systemd."

# ---------------------------------------------------------------- system packages
step "Installing system packages (asks for your password)"
sudo apt-get update
# python3-venv: Python environments, libportaudio2: microphone and speakers,
# espeak-ng: the backup voice, alsa-utils: arecord / aplay / alsamixer for testing
sudo apt-get install -y python3-venv python3-pip libportaudio2 espeak-ng alsa-utils

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
    || fail "Jarvis needs Python 3.10 or newer (found $(python3 --version)). Use Raspberry Pi OS Bookworm or newer."

# ---------------------------------------------------------------- Python packages
step "Installing Python packages (takes a few minutes on a Pi)"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt -r requirements-voice.txt
# installed on its own: on Linux it asks for tflite-runtime, which isn't needed (see the README)
.venv/bin/pip install --no-deps openwakeword==0.6.0

# ---------------------------------------------------------------- settings
new_settings=0
if [ ! -f jarvis.env ]; then
    step "Creating jarvis.env (your settings)"
    cp pi/jarvis.env.example jarvis.env
    new_settings=1
fi
chmod 600 jarvis.env  # it holds your API key: only you can read it

# ---------------------------------------------------------------- models
step "Downloading the speech models (first time only, ~220 MB)"
.venv/bin/python - <<'PY'
import os

# use the same settings the service will use
for line in open("jarvis.env", encoding="utf-8"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))

import openwakeword.utils
openwakeword.utils.download_models(model_names=["hey_jarvis"])
print("Wake word model: ready")

from faster_whisper import WhisperModel
model = os.getenv("JARVIS_WHISPER_MODEL") or "base.en"
WhisperModel(model, device="cpu", compute_type="int8")
print(f"Speech recognition ({model}): ready")

import tts
print(tts.prepare())
PY

# ---------------------------------------------------------------- background service
step "Setting Jarvis up to start at boot"
mkdir -p "$HOME/.config/systemd/user"
sed "s|@JARVIS_DIR@|$DIR|g" pi/jarvis.service > "$HOME/.config/systemd/user/jarvis.service"
systemctl --user daemon-reload
# "linger" starts your user services at boot, without anyone logging in
sudo loginctl enable-linger "$USER"
systemctl --user enable jarvis.service

# ---------------------------------------------------------------- start (if it has a brain)
if grep -qE '^JARVIS_BRAIN=ollama' jarvis.env || grep -qE '^ANTHROPIC_API_KEY=.+' jarvis.env; then
    systemctl --user restart jarvis.service
    step "Jarvis is running. Say \"Hey Jarvis\"!"
    cat <<EOF
  See what it's doing:   journalctl --user -u jarvis -f
  After editing settings (nano jarvis.env):  systemctl --user restart jarvis
  Stop it:               systemctl --user stop jarvis
  Don't start at boot:   systemctl --user disable jarvis
EOF
else
    step "Almost done: Jarvis needs a brain"
    [ "$new_settings" -eq 1 ] && echo "  Your settings file was created: $DIR/jarvis.env"
    cat <<EOF
  1. Open it:     nano jarvis.env
  2. Paste your Claude API key after ANTHROPIC_API_KEY= (or set up Ollama; see the file)
  3. Save (Ctrl+O, Enter, Ctrl+X), then run:  systemctl --user start jarvis

  Test your microphone and speaker first with:  .venv/bin/python pi/check_audio.py
EOF
fi
