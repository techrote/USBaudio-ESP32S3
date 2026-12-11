#!/usr/bin/env python3
import argparse
import hashlib
import json
import pathlib
import re

EXPECTED_PIDS = {
    "TTS-01-microvox": 0x80C1,
    "TTS-02-lpc-speak": 0x80C2,
    "TTS-03-neurovox": 0x80C3,
    "TTS-04-polyglot": 0x80C4,
}
DEVICE_PREFIX = bytes.fromhex("12010002ef0201403a30")
DEVICE_SUFFIX = bytes.fromhex("000101020301")
CONFIG_SIGNATURE = bytes.fromhex("0902d3000401008032")
CONFIG_LENGTH = 211
CONFIG_SHA256 = "918b4a7d89575c4a1673396d743c60487177a1209163377ff772e4ab17695ec0"


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def find_device_descriptor(image, specimen):
    if specimen not in EXPECTED_PIDS:
        raise ValueError(f"unknown TTS specimen {specimen!r}")
    expected_pid = EXPECTED_PIDS[specimen]
    pattern = re.compile(re.escape(DEVICE_PREFIX) + b".." + re.escape(DEVICE_SUFFIX), re.S)
    matches = list(pattern.finditer(image))
    require(len(matches) == 1, f"expected one USB device descriptor, found {len(matches)}")
    match = matches[0]
    descriptor = match.group(0)
    require(len(descriptor) == 18 and descriptor[0] == 18 and descriptor[1] == 1,
            "invalid USB device descriptor")
    vid = int.from_bytes(descriptor[8:10], "little")
    pid = int.from_bytes(descriptor[10:12], "little")
    require(vid == 0x303A, f"unexpected VID 0x{vid:04X}")
    require(pid == expected_pid, f"unexpected PID 0x{pid:04X}; expected 0x{expected_pid:04X}")
    return {
        "vid": f"{vid:04X}",
        "pid": f"{pid:04X}",
        "device_descriptor_offset": match.start(),
        "device_descriptor_bytes": len(descriptor),
        "device_descriptor_sha256": sha_bytes(descriptor),
    }


def find_configuration_descriptor(image, expected_sha256=CONFIG_SHA256):
    matches = []
    start = 0
    while True:
        offset = image.find(CONFIG_SIGNATURE, start)
        if offset < 0:
            break
        descriptor = image[offset:offset + CONFIG_LENGTH]
        if len(descriptor) == CONFIG_LENGTH and sha_bytes(descriptor) == expected_sha256:
            matches.append((offset, descriptor))
        start = offset + 1
    require(len(matches) == 1, f"expected one authenticated UAC2+CDC configuration, found {len(matches)}")
    offset, descriptor = matches[0]
    return {
        "configuration_offset": offset,
        "configuration_bytes": len(descriptor),
        "configuration_sha256": sha_bytes(descriptor),
    }


def inspect_usb_descriptors(image, specimen, configuration_sha256=CONFIG_SHA256):
    result = find_device_descriptor(image, specimen)
    result.update(find_configuration_descriptor(image, configuration_sha256))
    return result


def no_psram_enabled(sdkconfig_text):
    return not any(line.split("#", 1)[0].strip() == "CONFIG_SPIRAM=y"
                   for line in sdkconfig_text.splitlines())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--specimen", required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.specimen not in EXPECTED_PIDS:
        raise SystemExit(f"unknown TTS specimen {a.specimen!r}")

    root = pathlib.Path(__file__).resolve().parents[2]
    fw = root / "specimens" / "tts" / a.specimen / "firmware"
    build = fw / "build"
    sdkconfig_path = fw / "sdkconfig"
    if not sdkconfig_path.is_file():
        raise SystemExit("missing generated sdkconfig")
    sdkconfig_text = sdkconfig_path.read_text(errors="replace")
    if not no_psram_enabled(sdkconfig_text):
        raise SystemExit("PSRAM enabled: no-PSRAM target qualification required")

    out = pathlib.Path(a.out)
    flasher = build / "flasher_args.json"
    if not flasher.exists():
        raise SystemExit("missing ESP-IDF build/flasher_args.json")
    fj = json.loads(flasher.read_text())
    flash_files = fj.get("flash_files")
    if not isinstance(flash_files, dict) or not flash_files:
        raise SystemExit("flasher_args.json has no flash_files mapping")

    # Validate the complete numeric flash map before publishing any files.
    plan = []
    previous_start = previous_end = None
    for offset, relative in sorted(flash_files.items(), key=lambda kv: int(kv[0], 0)):
        start = int(offset, 0)
        if start < 0:
            raise SystemExit(f"negative flash offset {offset}")
        if start == previous_start:
            raise SystemExit(f"duplicate flash offset {offset}")
        path = build / pathlib.PurePosixPath(relative)
        if not path.is_file():
            raise SystemExit(f"missing flash file {relative!r} at offset {offset}")
        data = path.read_bytes()
        if previous_end is not None and start < previous_end:
            raise SystemExit(f"overlapping flash ranges at offset {offset}")
        previous_start, previous_end = start, start + len(data)
        plan.append((offset, path, data))

    flash = []
    flash_out = out / "flash"
    app_identity = None
    for offset, path, data in plan:
        clean_offset = f"{int(offset, 0):08x}"
        destination = flash_out / f"{clean_offset}-{path.name}"
        flash.append({
            "offset": offset,
            "path": str(path.relative_to(fw)),
            "artifact_path": str(destination.relative_to(out)),
            "bytes": len(data),
            "sha256": sha_bytes(data),
        })
        if int(offset, 0) == 0x10000:
            app_identity = inspect_usb_descriptors(data, a.specimen)

    if app_identity is None:
        raise SystemExit("missing ESP32-S3 application image at offset 0x10000")

    receipt = {
        "schema": 2,
        "specimen": a.specimen,
        "source_sha": a.source,
        "no_psram": no_psram_enabled(sdkconfig_text),
        "usb_identity": app_identity,
        "flash_tuple": flash,
        "write_flash_args": fj.get("write_flash_args", []),
        "flash_settings": fj.get("flash_settings", {}),
        "extra_esptool_args": fj.get("extra_esptool_args", {}),
    }
    project_description = build / "project_description.json"
    if project_description.exists():
        description = json.loads(project_description.read_text())
        receipt["project_name"] = description.get("project_name")
        receipt["idf_ver"] = description.get("idf_ver")
        receipt["target"] = description.get("target")
    # A successful preflight must precede any published firmware or receipt bytes.
    # CI places build logs in out before this helper runs; retain those files.
    receipt_path = out / f"{a.specimen}-target-receipt.json"
    if flash_out.exists() or flash_out.is_symlink() or any(out.glob("*-target-receipt.json")):
        raise SystemExit("existing target output: use a fresh receipt directory")
    receipt_text = json.dumps(receipt, indent=2) + "\n"
    flash_out.mkdir(parents=True, exist_ok=False)
    for row, (_, _, data) in zip(flash, plan):
        (out / row["artifact_path"]).write_bytes(data)
    receipt_path.write_text(receipt_text)


if __name__ == "__main__":
    main()