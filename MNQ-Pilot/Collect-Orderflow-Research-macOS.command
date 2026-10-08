#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1
echo 'Market-data-only capture. Close competing Topstep sessions first.'
./.venv-macos/bin/python -B -m pilot.orderflow_collect --connect
