#!/bin/bash
set -e
cd "$(dirname "$(readlink -f "$0")")"

sudo apt update
sudo apt install -y python3-venv python3-pip alsa-utils unzip curl git
command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:0.5b

[ -d "$HOME/monitor/venv" ] || python3 -m venv "$HOME/monitor/venv"
PY="$HOME/monitor/venv/bin/python"
"$PY" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
"$PY" -m pip install -r requirements.txt

URL=https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium
for F in es_ES-davefx-medium.onnx es_ES-davefx-medium.onnx.json; do
  [ -f "$F" ] || curl -fL -o "$F" "$URL/$F"
done
if [ ! -d vosk-model-small-es-0.42 ]; then
  curl -fLO https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip
  unzip -q vosk-model-small-es-0.42.zip
fi

sudo usermod -aG video,audio "$USER"
sudo tee /etc/systemd/system/pato.service > /dev/null << EOF
[Unit]
Description=Pato
After=network-online.target

[Service]
User=$USER
WorkingDirectory=$PWD
Environment=XDG_RUNTIME_DIR=/run/user/$(id -u)
ExecStart=$PY -u arranque.py
Restart=always

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable pato
sudo systemctl restart pato
echo "Listo. Abre http://$(hostname -I | awk '{print $1}'):5000"
