#!/usr/bin/env bash
set -euo pipefail

repo_root="$(git rev-parse --show-toplevel)"
transport="$repo_root/integrations/trn01-transport"
transport_pin="$(tr -d '\r\n' < "$repo_root/integrations/trn01-transport.commit")"
transport_head="$(git -C "$transport" rev-parse HEAD)"
test "$transport_head" = "$transport_pin"

source "$IDF_PATH/export.sh"
idf_commit="$(git -C "$IDF_PATH" rev-parse HEAD)"
test "$idf_commit" = "880a203ae603d08a94d06aa01e0d6761958e5e9e"
idf_version="$(idf.py --version)"
test "$idf_version" = "ESP-IDF v5.5.6"
xtensa_version="$(xtensa-esp-elf-g++ --version | head -n 1)"

specimen="$transport/specimens/usb-transport/TRN-01-espressif-uac"
firmware="$specimen/firmware"
hosted_receipt="$specimen/evidence/syn-ports-hosted-builds-20261128.json"
out="${TRN01_EVIDENCE_DIR:-$repo_root/integration-evidence/trn01-consumer}"
mkdir -p "$out"
python -m pip install --require-hashes -r "$specimen/evidence/requirements.lock.txt"

for profile in syn-r1 syn-r2 syn-r3; do
    case "$profile" in
        syn-r1)
            sdkconfig="$firmware/sdkconfig.syn-r1"
            defaults="$firmware/sdkconfig.defaults;$firmware/sdkconfig.syn-r1.defaults"
            expected_renderer="CONFIG_TRN01_RENDER_SYN_R1=y"
            ;;
        syn-r2)
            sdkconfig="$firmware/sdkconfig.syn-r2"
            defaults="$firmware/sdkconfig.defaults;$firmware/sdkconfig.syn-r2.defaults"
            expected_renderer="CONFIG_TRN01_RENDER_SYN_R2=y"
            ;;
        syn-r3)
            sdkconfig="$firmware/sdkconfig.syn-r3"
            defaults="$firmware/sdkconfig.defaults;$firmware/sdkconfig.syn-r3.defaults"
            expected_renderer="CONFIG_TRN01_RENDER_SYN_R3=y"
            ;;
    esac

    build="$firmware/build-consumer-$profile"
    idf.py -C "$firmware" -B "$build" \
        -D "SDKCONFIG=$sdkconfig" \
        -D "SDKCONFIG_DEFAULTS=$defaults" set-target esp32s3
    idf.py -C "$firmware" -B "$build" \
        -D "SDKCONFIG=$sdkconfig" \
        -D "SDKCONFIG_DEFAULTS=$defaults" reconfigure
    grep -Fx 'CONFIG_UAC_MIC_INTERVAL_MS=10' "$sdkconfig"
    grep -Fx 'CONFIG_APP_REPRODUCIBLE_BUILD=y' "$sdkconfig"
    grep -Fx "$expected_renderer" "$sdkconfig"

    component="$firmware/managed_components/espressif__usb_device_uac"
    for patch in \
        apply_uac_lifecycle_patch.py \
        apply_uac_bus_lifecycle_patch.py \
        apply_uac_buffer_safety_patch.py \
        apply_uac_capture_pacing_patch.py \
        apply_uac_usb_phy_result_patch.py; do
        python "$firmware/patches/$patch" "$component"
    done

    idf.py -C "$firmware" -B "$build" \
        -D "SDKCONFIG=$sdkconfig" \
        -D "SDKCONFIG_DEFAULTS=$defaults" build
    profile_out="$out/$profile"
    mkdir -p "$profile_out"
    python "$specimen/evidence/extract-descriptors.py" \
        --elf "$build/trn01_uac.elf" \
        --firmware-image "$build/trn01_uac.bin" \
        --out "$profile_out/descriptor-evidence.json" \
        --source-commit "$transport_head" \
        --profile "$profile" \
        --mic-interval-ms 10 \
        --sdkconfig "$sdkconfig"
    cp "$build/trn01_uac.bin" "$profile_out/trn01_uac-$profile.bin"
    cp "$build/bootloader/bootloader.bin" "$profile_out/bootloader-$profile.bin"
    cp "$build/partition_table/partition-table.bin" "$profile_out/partition-table-$profile.bin"
    cp "$sdkconfig" "$profile_out/sdkconfig"
    (cd "$profile_out" && sha256sum *.bin > SHA256SUMS)
    python - "$hosted_receipt" "$profile" "$profile_out" <<'PY'
import hashlib
import json
import pathlib
import sys

receipt_path = pathlib.Path(sys.argv[1])
profile = sys.argv[2]
folder = pathlib.Path(sys.argv[3])
receipt = json.loads(receipt_path.read_text())
reproducibility = receipt.get("reproducibilityComparison", {})
if reproducibility.get("outcome") != "PASS" or not reproducibility.get("byteIdentical"):
    raise SystemExit("TRN-01 hosted receipt has no passing reproducibility comparison")
expected = receipt["profiles"][profile]
checks = (
    (f"trn01_uac-{profile}.bin", expected["app"]),
    (f"bootloader-{profile}.bin", expected["bootloader"]),
    (f"partition-table-{profile}.bin", expected["partitionTable"]),
)
for filename, image in checks:
    path = folder / filename
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != image["sha256"] or path.stat().st_size != image["sizeBytes"]:
        raise SystemExit(f"{profile}: {filename} does not match the pinned PR #23 hosted artifact")
print(f"{profile}: app, bootloader and partition table match the pinned PR #23 hosted receipt")
PY
done

cmake -S "$firmware/tests" -B "$out/native-tests" -DCMAKE_BUILD_TYPE=Debug
cmake --build "$out/native-tests" --parallel
ctest --test-dir "$out/native-tests" --output-on-failure

python - "$repo_root" "$transport_head" "$idf_commit" "$idf_version" "$xtensa_version" "$out" "$hosted_receipt" <<'PY'
import hashlib
import json
import pathlib
import subprocess
import sys

root = pathlib.Path(sys.argv[1])
transport_commit, idf_commit, idf_version, xtensa_version = sys.argv[2:6]
out = pathlib.Path(sys.argv[6])
hosted_receipt = json.loads(pathlib.Path(sys.argv[7]).read_text())
profiles = {}
for profile in ("syn-r1", "syn-r2", "syn-r3"):
    folder = out / profile
    files = sorted(path for path in folder.iterdir() if path.suffix == ".bin")
    profiles[profile] = {
        "descriptorEvidence": json.loads((folder / "descriptor-evidence.json").read_text()),
        "images": {
            path.name: {
                "sizeBytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            for path in files
        },
    }
receipt = {
    "schema": "pr28-trn01-submodule-consumer-build-v1",
    "outcome": "PASS",
    "physicalQualification": "NOT_RUN",
    "pr28SourceCommit": subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip(),
    "transportSourceCommit": transport_commit,
    "expectedHostedArtifactSourceCommit": hosted_receipt["sourceCommit"],
    "hostedArtifactIdentity": "PASS",
    "idfVersion": idf_version,
    "idfCommit": idf_commit,
    "xtensaCompiler": xtensa_version,
    "profiles": profiles,
}
(out / "consumer-build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
PY
