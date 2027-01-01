#!/bin/bash
# Instalación LOCAL, sin descargar paquetes ni tocar modelos o memoria.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
if [ "$(id -u)" -eq 0 ]; then
  echo "Ejecuta este script como tu usuario habitual, NO con sudo."
  exit 1
fi
USUARIO=$(id -un)
UID_REAL=$(id -u)
BASE=$PWD
PY="$HOME/monitor/venv/bin/python"
# systemd interpretará estas rutas como literales sin espacios ni expansiones.
if [[ ! "$BASE" =~ ^/[a-zA-Z0-9_./-]+$ || ! "$PY" =~ ^/[a-zA-Z0-9_./-]+$ || ! "$USUARIO" =~ ^[a-zA-Z0-9_-]+$ ]]; then
  echo "Ruta o usuario no compatible; configura el servicio manualmente."
  exit 1
fi
[ -x "$PY" ] && [ -f "$BASE/app.py" ] || { echo "No encuentro el venv o app.py"; exit 1; }
command -v systemctl >/dev/null && command -v ss >/dev/null || { echo "Se requiere systemd y ss"; exit 1; }
"$PY" verificar_version.py
cat <<EOF
Se instalará el servicio pato (usuario $USUARIO, SIMULACIÓN),
con inicio automático y panel accesible solo por túnel SSH.
Si hay un servicio anterior, se guardará su unidad local.
Detén cualquier app.py manual con Ctrl+C antes de continuar.
EOF
read -r -p "Escribe SI para continuar: " RESP
[ "$RESP" = SI ] || { echo "Cancelado"; exit 0; }
# No reemplazar opciones de administrador sin revisar.
if [ -n "$(systemctl show -p DropInPaths --value pato.service 2>/dev/null || true)" ]; then
  echo "El servicio tiene drop-ins; revísalos antes de instalar (no se modifican)."
  exit 1
fi
# No matar procesos ajenos ni duplicar servidores.
if systemctl is-active --quiet pato.service; then sudo systemctl stop pato.service; fi
if ss -H -ltn 'sport = :5000' | grep -q .; then
  echo "El puerto 5000 está ocupado. Detén la instancia manual y vuelve a ejecutar."
  exit 1
fi
UNIT=$(mktemp)
trap 'rm -f "$UNIT"' EXIT
cat > "$UNIT" <<EOF
[Unit]
Description=BB-8 local (simulacion)
After=network.target ollama.service

[Service]
Type=simple
User=$USUARIO
WorkingDirectory=$BASE
Environment=HOME=$HOME
Environment=XDG_RUNTIME_DIR=/run/user/$UID_REAL
Environment=BB8_MOTORES=sim
Environment=BB8_WATCHDOG_VERIFICADO=0
Environment=BB8_AUTOUPDATE=0
Environment=BB8_WEB_HOST=127.0.0.1
Environment=BB8_TELEMETRIA=1
ExecStart=$PY -u $BASE/app.py
Restart=on-failure
RestartSec=5
TimeoutStopSec=15
KillMode=control-group

[Install]
WantedBy=multi-user.target
EOF
# Conserva la unidad previa; los drop-ins existentes requieren revisión explícita.
if [ -d /etc/systemd/system/pato.service.d ] && [ -n "$(ls -A /etc/systemd/system/pato.service.d)" ]; then
  echo "Hay opciones locales de pato.service.d; revísalas antes de instalar (no se modifican)."
  exit 1
fi
if [ -e /etc/systemd/system/pato.service ]; then
  sudo cp -a /etc/systemd/system/pato.service "/etc/systemd/system/pato.service.bak.$(date +%Y%m%d_%H%M%S)"
fi
sudo install -m 0644 "$UNIT" /etc/systemd/system/pato.service
sudo systemctl daemon-reload
sudo systemctl enable --now pato.service
systemctl --no-pager status pato.service || true
echo "Consulta los registros con: journalctl -u pato -n 50 --no-pager"
echo "Panel (con túnel SSH abierto): http://localhost:5000"
