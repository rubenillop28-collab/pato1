#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/pato"
n=${1:-8}
[[ "$n" =~ ^(1|2|4|6|8)$ ]] || { echo "Elige 1, 2, 4, 6 u 8 bloques"; exit 1; }
py="$HOME/monitor/venv/bin/python"
"$py" laboratorio.py comprobar
systemctl is-active --quiet pato || { echo "Se esperaba pato activo"; exit 1; }
export usuario_bb8="$(id -un)"
sudo systemd-run --unit=bb8-estudio --collect --working-directory=/ --property=RuntimeMaxSec=20h --property='ExecStopPost=/usr/bin/systemctl --no-block start pato.service' /bin/bash -ec '
  /usr/bin/systemctl stop pato.service
  exec /usr/sbin/runuser -u "$1" -- "$2" -u "$3" "$4"
' bash "$usuario_bb8" "$py" "$PWD/laboratorio.py" "$n"
echo "Seguimiento con journalctl -u bb8-estudio -f"
