#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here"
python3 ../compile_profile.py "${PG_PROFILE:-../profiles/base.json}" --header main/pg_default.h
rm -rf build sdkconfig
idf.py -D SDKCONFIG_DEFAULTS=sdkconfig.defaults build
