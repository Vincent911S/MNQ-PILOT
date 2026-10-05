#!/bin/bash
cd "$(dirname "$0")" || exit 1
open "http://127.0.0.1:18769/"
./.venv-macos/bin/python -B -m pilot.practice_desk
