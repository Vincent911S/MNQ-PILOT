#!/bin/bash
set -euo pipefail
cd -- "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo 'Install Python 3.11 or newer from https://www.python.org/downloads/macos/, then run again.'
  exit 1
fi
python3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11 or newer is required"'
if [ ! -x .venv-macos/bin/python ]; then
  python3 -m venv .venv-macos
fi
if [ ! -f .venv-macos/pilot-ready ]; then
  .venv-macos/bin/python -m pip install -r requirements.txt
  .venv-macos/bin/python -c 'from pathlib import Path; Path(".venv-macos/pilot-ready").touch()'
fi
