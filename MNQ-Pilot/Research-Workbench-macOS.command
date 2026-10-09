#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1
./.venv-macos/bin/python -B -m pilot.research_workbench
