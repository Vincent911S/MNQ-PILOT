#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1
echo 'Offline research only. No credentials or broker orders.'
echo 'Newest market capture must be complete. Prior evidence is preserved.'
echo 'Research assumptions: $0.75 commission and $0.50 slippage per side per MNQ.'
./.venv-macos/bin/python -B -m pilot.confluence_pipeline --latest-capture --max-trials 500 --commission-per-side-usd 0.75 --slippage-per-side-usd 0.50
