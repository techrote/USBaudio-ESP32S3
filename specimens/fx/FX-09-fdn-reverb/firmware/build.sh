#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(git -C "$IDF_PATH" rev-parse HEAD)" = 880a203ae603d08a94d06aa01e0d6761958e5e9e
idf.py set-target esp32s3
idf.py -DFX_DEFAULT_PRESET="${FX_PRESET:-0}" build
