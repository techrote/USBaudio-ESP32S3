#!/usr/bin/env python3
"""Hash the isolated UTL-01 queue-diagnostics target build products."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from apply_uac_lifecycle_patch import PENDING_HELPER_SHA256
from apply_uac_playback_queue_patch import (
    PLAYBACK_POSTIMAGE_HEADER_SHA256,
    PLAYBACK_POSTIMAGE_SOURCE_SHA256,
    SPK_QUEUE_HELPER_SHA256,
)
from apply_uac_playback_queue_diag_patch import (
    DIAG_POSTIMAGE_HEADER_SHA256,
    DIAG_POSTIMAGE_SOURCE_SHA256,
    QUEUE_DIAG_HELPER_SHA256,
)

EXPECTED_IDF = "880a203ae603d08a94d06aa01e0d6761958e5e9e"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _sdkconfig_value(path: Path, key: str) -> str | None:
    prefix = key + "="
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return None


def _normalized_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _cache_value(cache: Path, key: str) -> str | None:
    prefix = key + ":"
    for line in cache.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(prefix) and "=" in line:
            return line.split("=", 1)[1].strip()
    return None


def _tool_record(path: str | None) -> dict[str, str]:
    if not path:
        raise SystemExit("the configured build toolchain path is not available")
    executable = Path(path)
    if not executable.is_file():
        raise SystemExit(f"configured build tool does not exist: {executable.name}")
    try:
        version = subprocess.check_output(
            [str(executable), "--version"], stderr=subprocess.STDOUT, text=True,
            errors="replace", timeout=20,
        ).splitlines()[0].strip()
    except (OSError, subprocess.SubprocessError, IndexError) as error:
        raise SystemExit(f"cannot identify configured tool {executable.name}: {error}") from error
    return {
        "executable": executable.name,
        "version": version,
        "sha256": sha256(executable),
    }


def _toolchain(build_dir: Path) -> dict[str, dict[str, str]]:
    cache = build_dir / "CMakeCache.txt"
    if not cache.is_file():
        raise SystemExit("CMakeCache.txt is required for exact toolchain provenance")
    python_executable = _cache_value(cache, "PYTHON") or sys.executable
    ninja_executable = _cache_value(cache, "CMAKE_MAKE_PROGRAM")
    return {
        "c_compiler": _tool_record(shutil.which("xtensa-esp32s3-elf-gcc")),
        "cxx_compiler": _tool_record(shutil.which("xtensa-esp32s3-elf-g++")),
        "cmake": _tool_record(shutil.which("cmake")),
        "ninja": _tool_record(ninja_executable),
        "python": _tool_record(python_executable),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", required=True, type=Path)
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--idf-revision", required=True)
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--sdkconfig", required=True, type=Path)
    parser.add_argument("--descriptor-audit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.idf_revision != EXPECTED_IDF:
        raise SystemExit(f"wrong IDF source: expected {EXPECTED_IDF}; got {args.idf_revision}")
    application_candidates = [path for path in args.build_dir.glob("*.bin") if path.is_file()]
    if len(application_candidates) != 1:
        raise SystemExit(f"expected one root application image, found {[p.name for p in application_candidates]}")
    if _sdkconfig_value(args.sdkconfig, "CONFIG_UTL01_QUEUE_DIAGNOSTICS") != "y":
        raise SystemExit("diagnostics profile must enable CONFIG_UTL01_QUEUE_DIAGNOSTICS")

    component = args.project_dir / "managed_components" / "espressif__usb_device_uac"
    artifacts = {
        "application": application_candidates[0],
        "bootloader": args.build_dir / "bootloader" / "bootloader.bin",
        "partition_table": args.build_dir / "partition_table" / "partition-table.bin",
        "sdkconfig": args.sdkconfig,
        "dependencies_lock": args.project_dir / "dependencies.lock",
        "descriptor_audit": args.descriptor_audit,
    }
    required = (
        component / "usb_device_uac.c",
        component / "include" / "usb_device_uac.h",
        component / "utl01_mic_pending.h",
        args.project_dir / "main" / "utl01_mic_pending.h",
        component / "utl01_spk_queue.h",
        args.project_dir / "main" / "utl01_spk_queue.h",
        component / "utl01_spk_queue_diag.h",
        args.project_dir / "main" / "utl01_spk_queue_diag.h",
    )
    missing = [str(path) for path in (*artifacts.values(), *required) if not path.is_file()]
    if missing:
        raise SystemExit(f"required profile artifact/source is missing: {missing}")

    if _normalized_sha256(component / "usb_device_uac.c") != DIAG_POSTIMAGE_SOURCE_SHA256:
        raise SystemExit("patched UAC source does not match the diagnostic overlay postimage")
    if _normalized_sha256(component / "include" / "usb_device_uac.h") != DIAG_POSTIMAGE_HEADER_SHA256:
        raise SystemExit("patched UAC public header does not match the diagnostic overlay postimage")
    if _normalized_sha256(component / "utl01_mic_pending.h") != PENDING_HELPER_SHA256:
        raise SystemExit("generated microphone helper differs from its verified lifecycle postimage")
    if _normalized_sha256(args.project_dir / "main" / "utl01_mic_pending.h") != PENDING_HELPER_SHA256:
        raise SystemExit("checked-in microphone helper differs from its verified lifecycle source")
    if _normalized_sha256(component / "utl01_spk_queue.h") != SPK_QUEUE_HELPER_SHA256:
        raise SystemExit("generated speaker queue helper differs from the verified base helper")
    if _normalized_sha256(args.project_dir / "main" / "utl01_spk_queue.h") != SPK_QUEUE_HELPER_SHA256:
        raise SystemExit("checked-in speaker queue helper differs from the verified base helper")
    if _normalized_sha256(component / "utl01_spk_queue_diag.h") != QUEUE_DIAG_HELPER_SHA256:
        raise SystemExit("generated queue diagnostics helper differs from the verified helper")
    if _normalized_sha256(args.project_dir / "main" / "utl01_spk_queue_diag.h") != QUEUE_DIAG_HELPER_SHA256:
        raise SystemExit("checked-in queue diagnostics helper differs from the verified helper")

    descriptor = json.loads(args.descriptor_audit.read_text(encoding="utf-8"))
    hid = descriptor.get("configuration", {}).get("hid") or {}
    if hid.get("report_id") != 2 or hid.get("feature_report_id") != 3 or hid.get("feature_payload_bytes") != 63:
        raise SystemExit("compiled descriptor audit does not confirm unchanged ID 2 plus ID 3 Feature report")

    records = {
        key: {"file": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)}
        for key, path in artifacts.items()
    }
    toolchain = _toolchain(args.build_dir)
    repository_root = args.repository_root.resolve()
    patchers = {
        name: repository_root / "tools" / "utl01" / filename
        for name, filename in {
            "lifecycle": "apply_uac_lifecycle_patch.py",
            "playback_queue": "apply_uac_playback_queue_patch.py",
            "queue_diagnostics": "apply_uac_playback_queue_diag_patch.py",
        }.items()
    }
    receipt = {
        "schema": "utl01-target-playback-queue-diag-build-receipt-2",
        "verdict": "BUILD-PASS",
        "source_revision": args.source_revision,
        "idf_revision": args.idf_revision,
        "target": "esp32s3",
        "profile": {
            "name": "speaker-playback-queue-diag",
            "base_profile": "speaker-playback-queue",
            "uac": "2.0",
            "sample_rate_hz": 48000,
            "channels": 2,
            "sample_format": "PCM16",
            "queue_slots": 11,
            "queue_packet_bytes": 196,
        },
        "dependencies": {
            "espressif/usb_device_uac": "1.3.2",
            "espressif/tinyusb": "0.19.0~3",
        },
        "toolchain": toolchain,
        "diagnostics": {
            "hid_input_report_id_2": "byte-for-byte unchanged descriptor and serializer; periodic interrupt only",
            "hid_feature_report_id_3": {
                "payload_bytes": 63,
                "retrieval": "on-demand HID control GET_REPORT; no periodic interrupt traffic",
                "fields": [
                    "queue_depth_high_water_full_stale_invalid",
                    "TinyUSB_OUT_FIFO_overflow_observations_high_water_capacity",
                    "enqueue_dequeue_packet_and_byte_totals",
                    "playback_callback_count_total_bytes_and_last_callback_byte_length",
                "first_callback_sequence_discontinuity_expected_received_callback_and_frame_offset",
                ],
            },
            "qualification_policy": "diagnostic fields never alter the existing playback FAIL criteria; missing report is NOT-AVAILABLE/INCONCLUSIVE",
            "generation_association": "report ID 3 omits a duplicate generation word; associate per-generation callback counters with the final report ID 2 snapshot_generation, which identifies the latest callback snapshot, and record current_generation separately",
        },
        "component_overlays": {
            "usb_device_uac_lifecycle": {
                "patcher_sha256": sha256(patchers["lifecycle"]),
                "pending_helper_sha256": PENDING_HELPER_SHA256,
                "scope": "same pinned lifecycle behavior as the base queue image",
            },
            "usb_device_uac_playback_queue": {
                "patcher_sha256": sha256(patchers["playback_queue"]),
                "base_queue_source_sha256": PLAYBACK_POSTIMAGE_SOURCE_SHA256,
                "base_queue_header_sha256": PLAYBACK_POSTIMAGE_HEADER_SHA256,
                "queue_helper_sha256": SPK_QUEUE_HELPER_SHA256,
                "scope": "same independently reviewed bounded queue implementation as the base queue image",
            },
            "usb_device_uac_queue_diagnostics": {
                "patcher_sha256": sha256(patchers["queue_diagnostics"]),
                "patched_source_sha256": DIAG_POSTIMAGE_SOURCE_SHA256,
                "patched_header_sha256": DIAG_POSTIMAGE_HEADER_SHA256,
                "helper_sha256": QUEUE_DIAG_HELPER_SHA256,
                "base_queue_profile_preserved_as_parent": True,
                "scope": "FIFO overflow is a flag observation sampled at the audio RX callback; queue packet totals count ring chunks, not USB bus transactions; no field proves on-wire delivery",
            }
        },
        "artifacts": records,
        "physical_qualification": "NOT-RUN",
        "warning": "This build receipt does not establish physical enumeration, Feature GET_REPORT support, or playback/FIFO behavior.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    sums = [f"{record['sha256']}  {record['file']}" for record in records.values()]
    args.output.with_name("SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="ascii")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
