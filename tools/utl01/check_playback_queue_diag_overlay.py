#!/usr/bin/env python3
"""Verify the isolated queue-diagnostics overlay and reject partial state."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from apply_uac_playback_queue_diag_patch import (
    DIAG_POSTIMAGE_HEADER_SHA256,
    DIAG_POSTIMAGE_SOURCE_SHA256,
    MARKER_DIAGNOSTICS,
    QUEUE_DIAG_HELPER_SHA256,
    apply,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component-dir", required=True, type=Path)
    args = parser.parse_args()
    result = apply(args.component_dir)
    if not result["already_applied"]:
        raise SystemExit("queue diagnostics overlay was not already applied by the diagnostic build")

    source_path = args.component_dir / "usb_device_uac.c"
    header_path = args.component_dir / "include" / "usb_device_uac.h"
    helper_path = args.component_dir / "utl01_spk_queue_diag.h"
    source = source_path.read_bytes().replace(b"\r\n", b"\n")
    header = header_path.read_bytes().replace(b"\r\n", b"\n")
    helper = helper_path.read_bytes().replace(b"\r\n", b"\n")
    source_text = source.decode("utf-8")
    invariants = {
        "verified_diagnostic_source_and_header_postimages":
            hashlib.sha256(source).hexdigest() == DIAG_POSTIMAGE_SOURCE_SHA256
            and hashlib.sha256(header).hexdigest() == DIAG_POSTIMAGE_HEADER_SHA256,
        "helper_matches_checked_in_source": hashlib.sha256(helper).hexdigest() == QUEUE_DIAG_HELPER_SHA256,
        "counter_increments_only_after_successful_enqueue":
            "if (committed) {\n                utl01_spk_queue_diag_note_enqueue" in source_text,
        "TinyUSB_fifo_overflow_and_highwater_are_observed":
            "tu_fifo_overflowed(speaker_fifo)" in source_text
            and "tu_fifo_depth(speaker_fifo)" in source_text
            and "utl01_spk_queue_diag_observe_fifo" in source_text,
        "dequeue_counts_after_output_callback":
            source_text.index("output_cb(slot_data") < source_text.index(
                "utl01_spk_queue_diag_note_dequeue"),
        "feature_report_getter_is_bounded": "uac_device_get_speaker_queue_stats" in header.decode("utf-8")
            and "fifo_overflow_observations" in header.decode("utf-8"),
    }
    if not all(invariants.values()):
        raise SystemExit(f"queue diagnostics invariants failed: {invariants}")

    with tempfile.TemporaryDirectory(prefix="utl01-playback-queue-diag-tamper-") as temporary:
        copy = Path(temporary) / "component"
        shutil.copytree(args.component_dir, copy)
        tampered = copy / "usb_device_uac.c"
        content = tampered.read_bytes()
        if content.count(MARKER_DIAGNOSTICS) != 1:
            raise SystemExit("expected one queue diagnostics marker in generated source")
        tampered.write_bytes(content.replace(MARKER_DIAGNOSTICS, b"UTL01_SPK_PACKET_QUEUE_DIAG_X1", 1))
        try:
            apply(copy)
        except ValueError as error:
            rejection = str(error)
        else:
            raise SystemExit("marker-only queue diagnostics tampering was incorrectly accepted")

    print(json.dumps({
        "schema": "utl01-playback-queue-diagnostics-overlay-check-1",
        "verdict": "PASS",
        "idempotent_postimage": True,
        "offline_capability": "component overlay, not target build or physical FIFO observation",
        "invariants": invariants,
        "marker_only_tamper_rejected": True,
        "rejection": rejection,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
