#!/bin/bash
cd "$(dirname "$0")" || exit 1
echo "Read-only 20-minute connection and warmup check. No broker orders."
./.venv-macos/bin/python -B -m pilot.practice_candidate --preview-seconds 1200
read -r -p "Press Return to close..."
