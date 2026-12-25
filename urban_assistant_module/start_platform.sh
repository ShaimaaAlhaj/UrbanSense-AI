#!/usr/bin/env sh
# Starts the platform on macOS or Linux:   sh start_platform.sh [--no-key]
# The ArcGIS key is typed into a hidden prompt, handed only to the server, and never written to a file.
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then PY="$PWD/.venv/bin/python"; else PY="$PWD/.venv/Scripts/python.exe"; fi
[ -x "$PY" ] || { echo "Run  sh setup.sh  first."; exit 1; }
[ -f web_app/frontend/dist/index.html ] || { echo "The website is not built. Run  sh setup.sh  first."; exit 1; }
URBANSENSE_IMAGERY_PROVIDER=none; URBANSENSE_IMAGERY_KEY=
if [ "$1" != "--no-key" ]; then
  printf 'ArcGIS key for detailed aerial imagery (optional, hidden). Enter to skip: '
  trap 'stty echo 2>/dev/null; exit 1' INT
  stty -echo 2>/dev/null; read -r URBANSENSE_IMAGERY_KEY; stty echo 2>/dev/null; echo
  trap - INT
  if [ ${#URBANSENSE_IMAGERY_KEY} -ge 20 ]; then URBANSENSE_IMAGERY_PROVIDER=esri_world_imagery; else URBANSENSE_IMAGERY_KEY=; fi
fi
export URBANSENSE_IMAGERY_PROVIDER URBANSENSE_IMAGERY_KEY URBAN_ASSISTANT_PORT=8715
echo "Open http://localhost:8715/platform/#assistant   (Ctrl+C stops the server)"
cd assistant && exec "$PY" -X utf8 api.py
