#!/usr/bin/env bash
# Ejecutar desde un archivo temporal fuera del repositorio.
set -euo pipefail
cd "$HOME/pato"
py="$HOME/monitor/venv/bin/python"
rama=v1.3-alphaOP
original=$(git branch --show-current)
if [[ "$original" != v1.2-alphaOP ]]; then
    echo "Estás en $original. Este asistente parte de v1.2-alphaOP. No se ha detenido pato."
    exit 1
fi
git diff --quiet && git diff --cached --quiet || { git status --short; exit 1; }
rev=$(git rev-parse --verify "origin/$rama^{commit}")
if git show-ref --verify --quiet "refs/heads/$rama"; then
    [[ $(git rev-parse "refs/heads/$rama") == "$rev" ]] || { echo "La rama local difiere. Revisa antes de continuar."; exit 1; }
fi
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
git archive "$rev" | tar -xf - -C "$temp"
(cd "$temp" && "$py" verificar_version.py)
if [[ $(systemctl show -p ExecStart --value pato) != *"$HOME/pato/app.py"* ]]; then
    echo "Comprueba la ruta ExecStart de pato.service. No se ha detenido."
    exit 1
fi
sudo -v
volver(){
    trap - ERR INT TERM
    echo "Arranque interrumpido. Intentando recuperar $original."
    sudo systemctl stop pato && git switch "$original" && "$py" verificar_version.py && sudo systemctl start pato || echo "Revisa git status y systemctl status pato."
    exit 1
}
trap volver ERR INT TERM
sudo systemctl stop pato
git switch "$rama"
test "$(git rev-parse HEAD)" = "$rev"
"$py" verificar_version.py
sudo systemctl start pato
"$py" - <<'PY'
import time, json, urllib.request, urllib.error
for i in range(45):
    try:
        with urllib.request.urlopen("http://127.0.0.1:5000/estado",timeout=2) as r:
            d=json.load(r)
        if d["version"]=="1.3-alphaOP" and d["simulacion"] is True:
            print("Panel de v1.3-alphaOP en simulación disponible.")
            break
    except urllib.error.HTTPError as e:
        if e.code==401:
            raise SystemExit("Panel protegido. Usa la instalación manual.")
    except (OSError,ValueError,KeyError):
        pass
    time.sleep(1)
else:
    raise SystemExit("No se pudo validar el panel.")
PY
trap - ERR INT TERM
