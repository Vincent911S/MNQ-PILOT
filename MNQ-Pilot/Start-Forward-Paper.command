#!/bin/bash
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv-macos/bin/python ]; then
  echo 'Run bash Setup-macOS.sh first.'
  exit 1
fi
exec .venv-macos/bin/python -B -m pilot.forward_live --session all
