#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
profile="${1:-uac}"
case "$profile" in
 uac) defaults=sdkconfig.defaults ;;
 midi) defaults="sdkconfig.defaults;sdkconfig.midi.defaults" ;;
 *) echo "usage: build.sh [uac|midi]" >&2; exit 2 ;;
esac
idf.py -B "build/$profile" -D "SDKCONFIG=$PWD/build/$profile/sdkconfig" -D "SDKCONFIG_DEFAULTS=$defaults" set-target esp32s3
idf.py -B "build/$profile" -D "SDKCONFIG=$PWD/build/$profile/sdkconfig" -D "SDKCONFIG_DEFAULTS=$defaults" build
