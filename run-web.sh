#!/bin/sh
# Vector Drift - build and serve the browser version locally.
# For the public URL, see .github/workflows/deploy-web.yml and README.md.
set -u
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
PY=python3
command -v "$PY" >/dev/null 2>&1 || PY=python
"$PY" -c "import pygbag" 2>/dev/null || "$PY" -m pip install pygbag || exit 1
exec "$PY" tools/build_web.py --serve
