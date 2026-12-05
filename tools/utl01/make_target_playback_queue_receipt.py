#!/usr/bin/env python3
"""Hash the exact UTL-01 target build products into a machine-readable receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from apply_uac_lifecycle_patch import PENDING_HELPER_SHA256
from apply_uac_playback_queue_patch import (
    PLAYBACK_POSTIMAGE_HEADER_SHA256,
    PLAYBACK_POSTIMAGE_SOURCE_SHA256,
    PLAYBACK_PREIMAGE_HEADER_SHA256,
    PLAYBACK_PREIMAGE_SOURCE_SHA256,
    SPK_QUEUE_HELPER_SHA256,
)

EXPECTED_IDF = "880a203ae603d08a94d06aa01e0d6761958e5e9e"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _sdkconfig_value(path: Path, key: str) -> int | None:
    prefix = key + "="
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith(prefix):
            try:
                return int(line[len(prefix):], 10)
            except ValueError:
                return None
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-dir", required=True, type=Path)
    parser.add_argument("--build-dir", required=True, type=Path)
    parser.add_argument("--source-revision", required=True)
    parser.add_argument("--idf-revision", required=True)
    parser.add_argument("--repository-root", type=Path,
                        help="repository containing the two UTL-01 overlay scripts")
    parser.add_argument("--sdkconfig", type=Path,
                        help="exact generated sdkconfig used for this build; defaults to project-dir/sdkconfig")
    parser.add_argument("--descriptor-audit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.idf_revision != EXPECTED_IDF:
        raise SystemExit(f"wrong IDF source: expected {EXPECTED_IDF}; got {args.idf_revision}")
    application_candidates = [path for path in args.build_dir.glob("*.bin") if path.is_file()]
    if len(application_candidates) != 1:
        raise SystemExit(f"expected one root application image, found {[p.name for p in application_candidates]}")

    sdkconfig_path = args.sdkconfig or (args.project_dir / "sdkconfig")
    artifacts = {
        "application": application_candidates[0],
        "bootloader": args.build_dir / "bootloader" / "bootloader.bin",
        "partition_table": args.build_dir / "partition_table" / "partition-table.bin",
        "sdkconfig": sdkconfig_path,
        "dependencies_lock": args.project_dir / "dependencies.lock",
        "descriptor_audit": args.descriptor_audit,
    }
    missing = [str(path) for path in artifacts.values() if not path.is_file()]
    if missing:
        raise SystemExit(f"required artifact is missing: {missing}")
    repository_root = args.repository_root.resolve() if args.repository_root else args.project_dir.resolve().parents[3]
    uac_component = args.project_dir / "managed_components" / "espressif__usb_device_uac"
    uac_source = uac_component / "usb_device_uac.c"
    uac_header = uac_component / "include" / "usb_device_uac.h"
    uac_pending_helper = uac_component / "utl01_mic_pending.h"
    pending_helper_source = args.project_dir / "main" / "utl01_mic_pending.h"
    uac_queue_helper = uac_component / "utl01_spk_queue.h"
    queue_helper_source = args.project_dir / "main" / "utl01_spk_queue.h"
    overlay_script = repository_root / "tools" / "utl01" / "apply_uac_lifecycle_patch.py"
    queue_overlay_script = repository_root / "tools" / "utl01" / "apply_uac_playback_queue_patch.py"
    if not all(path.is_file() for path in (uac_source, uac_header, uac_pending_helper,
                                           pending_helper_source, uac_queue_helper,
                                           queue_helper_source, overlay_script, queue_overlay_script)):
        raise SystemExit("the patched UAC sources/helpers and both overlay scripts must be present for provenance")
    source_overlay = uac_source.read_bytes().replace(b"\r\n", b"\n")
    header_overlay = uac_header.read_bytes().replace(b"\r\n", b"\n")
    pending_helper = uac_pending_helper.read_bytes().replace(b"\r\n", b"\n")
    pending_helper_source_bytes = pending_helper_source.read_bytes().replace(b"\r\n", b"\n")
    queue_helper = uac_queue_helper.read_bytes().replace(b"\r\n", b"\n")
    queue_helper_source_bytes = queue_helper_source.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(source_overlay).hexdigest() != PLAYBACK_POSTIMAGE_SOURCE_SHA256:
        raise SystemExit("the patched UAC source does not match the verified playback queue postimage")
    if hashlib.sha256(header_overlay).hexdigest() != PLAYBACK_POSTIMAGE_HEADER_SHA256:
        raise SystemExit("the patched UAC header does not match the verified playback queue postimage")
    if hashlib.sha256(pending_helper).hexdigest() != PENDING_HELPER_SHA256:
        raise SystemExit("the generated microphone helper does not match its verified postimage")
    if hashlib.sha256(pending_helper_source_bytes).hexdigest() != PENDING_HELPER_SHA256:
        raise SystemExit("the checked-in microphone helper does not match its verified source hash")
    if hashlib.sha256(queue_helper).hexdigest() != SPK_QUEUE_HELPER_SHA256:
        raise SystemExit("the generated speaker queue helper does not match its verified postimage")
    if hashlib.sha256(queue_helper_source_bytes).hexdigest() != SPK_QUEUE_HELPER_SHA256:
        raise SystemExit("the checked-in speaker queue helper does not match its verified source hash")
    artifact_records = {
        key: {"file": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)}
        for key, path in artifacts.items()
    }
    receipt = {
        "schema": "utl01-target-playback-queue-build-receipt-1",
        "verdict": "BUILD-PASS",
        "source_revision": args.source_revision,
        "idf_revision": args.idf_revision,
        "target": "esp32s3",
        "profile": {"uac": "2.0", "sample_rate_hz": 48000, "channels": 2, "sample_format": "PCM16",
                    "playback_queue": {"slots": 11, "maximum_packet_bytes": 196,
                                        "existing_payload_bytes": 2156, "metadata_bytes": 88,
                                        "prefill_ms": 5, "new_play_interval_us_multiplier": 1000}},
        "task_scheduling": {
            "speaker_task_core": _sdkconfig_value(sdkconfig_path, "CONFIG_UAC_SPK_TASK_CORE"),
            "speaker_task_priority": _sdkconfig_value(sdkconfig_path, "CONFIG_UAC_SPK_TASK_PRIORITY"),
            "tinyusb_task_core": _sdkconfig_value(sdkconfig_path, "CONFIG_UAC_TINYUSB_TASK_CORE"),
            "tinyusb_task_priority": _sdkconfig_value(sdkconfig_path, "CONFIG_UAC_TINYUSB_TASK_PRIORITY"),
            "evidence_scope": "configured FreeRTOS affinity and priority; physical scheduling still requires measurement",
        },
        "dependencies": {
            "espressif/usb_device_uac": "1.3.2",
            "espressif/tinyusb": "0.19.0~3",
        },
        "component_overlays": {
            "usb_device_uac_mic_pending_handoff": {
                "pinned_upstream_commit": "58c2f852125cb1606c2137fc9b697efc3ce1c3d0",
                "patcher_sha256": sha256(overlay_script),
                "patched_source_sha256": hashlib.sha256(source_overlay).hexdigest(),
                "patched_public_header_sha256": hashlib.sha256(header_overlay).hexdigest(),
                "pending_helper_sha256": hashlib.sha256(pending_helper).hexdigest(),
                "scope": "preserves one pending capture block during TinyUSB FIFO backpressure, tracks aligned partial FIFO writes, uses ISR-safe capture and playback task notifications, resumes the producer only after exact block commit, wakes it across SET_INTERFACE changes, and rejects stale stream generations",
            },
            "usb_device_uac_playback_queue": {
                "pinned_upstream_commit": "58c2f852125cb1606c2137fc9b697efc3ce1c3d0",
                "lifecycle_patcher_sha256": sha256(overlay_script),
                "queue_patcher_sha256": sha256(queue_overlay_script),
                "upstream_preimage_source_sha256": PLAYBACK_PREIMAGE_SOURCE_SHA256,
                "upstream_preimage_public_header_sha256": PLAYBACK_PREIMAGE_HEADER_SHA256,
                "patched_source_sha256": hashlib.sha256(source_overlay).hexdigest(),
                "patched_public_header_sha256": hashlib.sha256(header_overlay).hexdigest(),
                "queue_helper_sha256": hashlib.sha256(queue_helper).hexdigest(),
                "diagnostics_getter": ["queued_packets", "high_water_packets", "full_events", "stale_packets", "invalid_packets"],
                "scope": "bounded SPSC handoff; SET_INTERFACE queued-generation behavior only; bus reset, unmount, suspend and resume recovery are NOT-QUALIFIED",
            }
        },
        "artifacts": artifact_records,
        "physical_qualification": "NOT-RUN",
        "warning": "A target build and compiled descriptor audit do not establish physical enumeration or transport continuity.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    sums = [f"{record['sha256']}  {record['file']}" for record in artifact_records.values()]
    args.output.with_name("SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="ascii")
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
