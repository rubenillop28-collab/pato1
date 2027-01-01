#!/bin/bash
set -e
cd "$(dirname "$(readlink -f "$0")")"

sudo apt update
sudo apt install -y python3-venv python3-pip alsa-utils unzip curl git
command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
for modelo in qwen2.5:1.5b qwen2.5:3b qwen3-vl:2b-instruct; do ollama pull "$modelo"; done

[ -d "$HOME/monitor/venv" ] || python3 -m venv "$HOME/monitor/venv"
PY="$HOME/monitor/venv/bin/python"
if [ "$(uname -m)" = x86_64 ]; then
  "$PY" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
else
  echo "ARM64: instala previamente PyTorch compatible con tu JetPack en $PY."
  "$PY" -c "import torch, torchvision"
fi
"$PY" -m pip install -r requirements.txt

URL=https://huggingface.co/rhasspy/piper-voices/resolve/main/es/es_ES/davefx/medium
for F in es_ES-davefx-medium.onnx es_ES-davefx-medium.onnx.json; do
  [ -f "$F" ] || curl -fL -o "$F" "$URL/$F"
done
if [ ! -d vosk-model-small-es-0.42 ]; then
  curl -fLO https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip
  unzip -q vosk-model-small-es-0.42.zip
fi

sudo usermod -aG video,audio,dialout "$USER"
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
echo "Listo. Panel local: http://127.0.0.1:5000 (o túnel SSH). Motores en simulación."
