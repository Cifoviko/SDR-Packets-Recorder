#!/usr/bin/env bash
# Build a single-file desktop executable with PyInstaller.
# Output: dist/SDRPacketsRecorder
set -euo pipefail
cd "$(dirname "$0")/.."

venv/bin/pyinstaller \
    --onefile \
    --name SDRPacketsRecorder \
    --add-data "web/static:web/static" \
    --add-data "samples:samples" \
    --hidden-import uhd \
    --hidden-import uhd.types \
    --hidden-import uhd.usrp \
    --collect-submodules uvicorn \
    --collect-submodules webview \
    --clean --noconfirm \
    main.py

echo "Built: dist/SDRPacketsRecorder"
