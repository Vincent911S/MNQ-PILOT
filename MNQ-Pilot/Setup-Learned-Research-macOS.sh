#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo 'Setting up a separate offline research environment; no broker access.'
if [ ! -x .venv-learned/bin/python ]; then
  python3.12 -m venv .venv-learned
fi
.venv-learned/bin/python -c "import sys; assert sys.version_info[:2] == (3,12), 'Python 3.12 required'"
.venv-learned/bin/python -m pip install torch==2.8.0
.venv-learned/bin/python -m pip install -r requirements-learned.txt
.venv-learned/bin/python -m pip check
if [ -d .venv-learned/kronos-assets ]; then
  .venv-learned/bin/python -B -c "from pilot.kronos_research import verify_assets; verify_assets('.venv-learned/kronos-assets')"
else
  .venv-learned/bin/python -B -m pilot.kronos_setup --output .venv-learned/kronos-assets
fi
echo 'Setup complete. Use bash Learned-Research-macOS.command. macOS execution is not yet tested.'
