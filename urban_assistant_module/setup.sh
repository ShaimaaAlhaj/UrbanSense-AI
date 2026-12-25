#!/usr/bin/env sh
# One-time setup on macOS or Linux:   sh setup.sh [--skip-cnn] [--skip-tests]
set -e
cd "$(dirname "$0")"
cnn=1; dev=1
for a in "$@"; do case "$a" in --skip-cnn) cnn=0;; --skip-tests) dev=0;; esac; done
command -v npm >/dev/null || { echo "Node.js was not found. Install version 22 or newer."; exit 1; }
if [ ! -d .venv ]; then
  # the tested package versions exist for Python 3.12 and 3.13 only
  found=
  for c in python3.13 python3.12 python3 python; do
    if "$c" -c 'import sys; sys.exit(sys.version_info[:2] not in ((3, 12), (3, 13)))' >/dev/null 2>&1; then found=$c; break; fi
  done
  [ -n "$found" ] || { echo "Python 3.12 or 3.13 was not found."; exit 1; }
  "$found" -m venv .venv
fi
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=.venv/Scripts/python.exe; fi
"$PY" -m pip install --disable-pip-version-check -q -r requirements.txt
if [ $cnn = 1 ]; then
  if [ "$(uname)" = Linux ]; then "$PY" -m pip install -q -r requirements-cnn.txt --index-url https://download.pytorch.org/whl/cpu
  else "$PY" -m pip install -q -r requirements-cnn.txt; fi
fi
if [ $dev = 1 ]; then "$PY" -m pip install -q -r requirements-dev.txt; fi
(cd web_app/frontend && npm ci --no-audit --no-fund && npm run build)
"$PY" -X utf8 scripts/check_setup.py
