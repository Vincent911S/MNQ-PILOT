#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
.venv-learned/bin/python -B -m pilot.learned_workbench
