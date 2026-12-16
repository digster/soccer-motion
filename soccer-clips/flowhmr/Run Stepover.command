#!/bin/zsh
set -eu
# Finder does not load the user's interactive shell configuration.
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
app="../../tools/RGBMoCap"
exec "$app/.setup/bootstrap-git/uv" run --offline --no-config \
    --cache-dir "$app/.setup/uv-cache" --python "$app/runtime/bin/python3.10" \
    python -IB run_stepover.py
