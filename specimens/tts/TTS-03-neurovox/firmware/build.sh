#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here"
rm -rf build sdkconfig
idf.py -D SDKCONFIG_DEFAULTS=sdkconfig.defaults build
