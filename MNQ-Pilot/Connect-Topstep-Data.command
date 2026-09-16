#!/bin/bash
set -euo pipefail
cd -- "$(dirname "$0")"
bash ./Setup-macOS.sh
exec /usr/bin/caffeinate -i ./.venv-macos/bin/python -m pilot.launch data
