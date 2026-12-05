#!/usr/bin/env bash
# Independent hosted rebuild; no device access or physical qualification.
set -euo pipefail
profile="${1:?queue profile required}"
output="${2:?artifact directory required}"
case "$profile" in
    speaker-playback-queue|speaker-playback-queue-diag) ;;
    *) echo "Unknown queue profile" >&2; exit 2 ;;
esac
repo="$(cd "$(dirname "$0")/../.." && pwd)"
expected_idf=880a203ae603d08a94d06aa01e0d6761958e5e9e
test "$(git -C "$IDF_PATH" rev-parse HEAD)" = "$expected_idf"
mkdir -p "$output"
output="$(cd "$output" && pwd)"
stage="$(mktemp -d "${TMPDIR:-/tmp}/utl01-queue.XXXXXXXX")"
project="$stage/firmware"
spec="$repo/specimens/utilities/UTL-01-sequence-signal"
mkdir -p "$project"
cp "$spec"/*.hpp "$stage/"
cp -r "$spec/firmware/main" "$project/main"
cp "$spec/firmware/CMakeLists.txt" "$spec/firmware/dependencies.lock" "$project/"
cp "$spec/firmware/"sdkconfig*.defaults "$project/"
defaults="sdkconfig.defaults;sdkconfig.utl01-speaker-core1.defaults"
if [[ "$profile" == speaker-playback-queue-diag ]]; then
    defaults="$defaults;sdkconfig.utl01-queue-diag.defaults"
fi
cd "$project"
idf.py -B build -D "SDKCONFIG=$project/sdkconfig" -D "SDKCONFIG_DEFAULTS=$defaults" set-target esp32s3
idf.py -B build reconfigure
component="$project/managed_components/espressif__usb_device_uac"
for overlay in lifecycle playback_queue; do
    python3 "$repo/tools/utl01/apply_uac_${overlay}_patch.py" --component-dir "$component"
    python3 "$repo/tools/utl01/check_${overlay}_overlay.py" --component-dir "$component"
done
receipt_script=make_target_playback_queue_receipt.py
if [[ "$profile" == speaker-playback-queue-diag ]]; then
    python3 "$repo/tools/utl01/apply_uac_playback_queue_diag_patch.py" --component-dir "$component"
    python3 "$repo/tools/utl01/check_playback_queue_diag_overlay.py" --component-dir "$component"
    receipt_script=make_target_playback_queue_diag_receipt.py
fi
idf.py -B build build
python3 "$repo/tools/utl01/audit_compiled_descriptors.py" --elf build/utl01_sequence.elf --output "$output/compiled-descriptors.json"
python3 "$repo/tools/utl01/$receipt_script" \
    --project-dir "$project" --build-dir "$project/build" \
    --repository-root "$repo" --sdkconfig "$project/sdkconfig" \
    --source-revision "$(git -C "$repo" rev-parse HEAD)" --idf-revision "$expected_idf" \
    --descriptor-audit "$output/compiled-descriptors.json" --output "$output/build-receipt.json"
cp build/utl01_sequence.bin build/utl01_sequence.elf build/utl01_sequence.map "$output/"
cp build/bootloader/bootloader.bin build/partition_table/partition-table.bin "$output/"
cp sdkconfig dependencies.lock "$output/"
git -C "$repo" diff --exit-code HEAD --
