#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

expected_idf=880a203ae603d08a94d06aa01e0d6761958e5e9e
actual_idf="$(git -C "$IDF_PATH" rev-parse HEAD)"
if [[ "$actual_idf" != "$expected_idf" ]]; then
    echo "Expected ESP-IDF $expected_idf, found $actual_idf" >&2
    exit 2
fi

if [[ ! -f sdkconfig ]] || ! grep -Fqx 'CONFIG_IDF_TARGET="esp32s3"' sdkconfig; then
    idf.py set-target esp32s3
fi
idf.py reconfigure
python3 ../../../../tools/utl01/apply_uac_lifecycle_patch.py \
    --component-dir managed_components/espressif__usb_device_uac
idf.py build
