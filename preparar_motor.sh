#!/bin/bash
# Descarga únicamente código fuente de llama.cpp, reutiliza pesos locales de Ollama.
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "Ejecuta como usuario normal"; exit 1; }
for cmd in git cmake c++ ollama sha256sum; do
  command -v "$cmd" >/dev/null || { echo "Falta $cmd. Instala cmake build-essential git si corresponde."; exit 1; }
done
BASE="$HOME/bb8-motores"
MODELO="qwen2.5:1.5b"
mkdir -p "$BASE/modelos"
FROM=$(ollama show --modelfile "$MODELO" | sed -n 's/^FROM //p' | head -n 1)
if [[ ! "$FROM" =~ ^/.*[/]sha256-([a-f0-9]{64})$ ]]; then
  echo "No se pudo identificar una ruta GGUF local de Ollama. Ejecuta ollama show --modelfile $MODELO."
  exit 1
fi
HASH=${BASH_REMATCH[1]}
DEST="$BASE/modelos/qwen2.5-1.5b.gguf"
verificar() { [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$HASH" ] && [ "$(head -c4 "$1")" = GGUF ]; }
if [ -e "$DEST" ]; then
  verificar "$DEST" || { echo "El archivo existente no coincide con los pesos de Ollama; no se sobrescribe."; exit 1; }
else
  echo "Se copiará el modelo local a $DEST (sin descargar pesos)."
  read -r -p "Escribe SI para copiar y compilar: " RESP
  [ "$RESP" = SI ] || exit 0
  TMP=$(mktemp "$BASE/modelos/.modelo.XXXXXX")
  trap 'rm -f "$TMP"' EXIT
  if [ -r "$FROM" ]; then cat "$FROM" > "$TMP"; else sudo cat -- "$FROM" > "$TMP"; fi
  verificar "$TMP" || { echo "No coincide SHA256 o no es GGUF"; exit 1; }
  [ ! -e "$DEST" ] || { echo "El destino apareció durante la copia"; exit 1; }
  mv "$TMP" "$DEST"
  trap - EXIT
fi
SRC="$BASE/llama.cpp"
if [ ! -d "$SRC/.git" ]; then
  [ ! -e "$SRC" ] || { echo "Carpeta fuente ocupada"; exit 1; }
  git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$SRC"
fi
echo "Compilando llama.cpp (CPU, dos trabajos simultáneos; puede tardar varios minutos o más)."
cmake -S "$SRC" -B "$SRC/build" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF
cmake --build "$SRC/build" --config Release --target llama-server -j 2
git -C "$SRC" rev-parse HEAD > "$BASE/llama_commit.txt"
test -x "$SRC/build/bin/llama-server"
echo "Listo. Modelo SHA256 $HASH"
echo "Desde ~/pato ejecuta: ~/monitor/venv/bin/python comparar_motores.py"
