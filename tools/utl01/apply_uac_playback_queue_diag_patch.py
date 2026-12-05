#!/usr/bin/env python3
"""Apply a diagnostic-only telemetry extension to the isolated UTL-01 queue profile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from apply_uac_playback_queue_patch import (
    PLAYBACK_POSTIMAGE_HEADER_SHA256,
    PLAYBACK_POSTIMAGE_SOURCE_SHA256,
    digest,
    normalized,
    replace_once,
)

DIAG_POSTIMAGE_SOURCE_SHA256 = "8c80c6b6630bbd4f173f39fe08a1f0dbc1c3a6cef51803a4549c9168cc19a14e"
DIAG_POSTIMAGE_HEADER_SHA256 = "2faa57b4cf933918e116467b61438e732a73c4150f7a90c89cf6b4460b315ae4"
QUEUE_DIAG_HELPER_SHA256 = "c5b7faf8d14c205ed0599dc80c025b6b6eaee3559a873689b9fad7e08327e286"
MARKER_DIAGNOSTICS = b"UTL01_SPK_PACKET_QUEUE_DIAG_V1"


def transform_diagnostics(source: bytes, header: bytes) -> tuple[bytes, bytes]:
    """Extend the already-reviewed queue overlay without changing its base profile."""
    header = replace_once(
        header,
        b"    uint32_t invalid_packets;\n} uac_speaker_queue_stats_t;\n",
        b"    uint32_t invalid_packets;\n"
        b"    uint32_t fifo_overflow_observations;\n"
        b"    uint32_t fifo_high_water_bytes;\n"
        b"    uint32_t fifo_capacity_bytes;\n"
        b"    uint32_t enqueued_packets;\n"
        b"    uint32_t dequeued_packets;\n"
        b"    uint32_t enqueued_bytes;\n"
        b"    uint32_t dequeued_bytes;\n"
        b"} uac_speaker_queue_stats_t;\n",
        "diagnostic queue stats fields",
    )
    source = replace_once(
        source,
        b'#include "utl01_spk_queue.h"\n',
        b'#include "utl01_spk_queue.h"\n#include "utl01_spk_queue_diag.h"\n',
        "diagnostic queue helper include",
    )
    source = replace_once(
        source,
        b"    utl01_spk_queue_t spk_queue;                               // Metadata for the existing spk_buf packet ring\n",
        b"    utl01_spk_queue_t spk_queue;                               // Metadata for the existing spk_buf packet ring\n"
        b"    utl01_spk_queue_diag_t spk_queue_diag;\n",
        "diagnostic queue counters state",
    )
    source = replace_once(
        source,
        b"UTL01_SPK_PACKET_QUEUE_V1",
        b"UTL01_SPK_PACKET_QUEUE_V1\n    // UTL01_SPK_PACKET_QUEUE_DIAG_V1",
        "diagnostic queue marker",
    )
    source = replace_once(
        source,
        b"            committed = utl01_spk_queue_commit(&s_uac_device->spk_queue, slot_index,\n"
        b"                                               bytes_read, frame_bytes, generation);\n",
        b"            committed = utl01_spk_queue_commit(&s_uac_device->spk_queue, slot_index,\n"
        b"                                               bytes_read, frame_bytes, generation);\n"
        b"            if (committed) {\n"
        b"                utl01_spk_queue_diag_note_enqueue(&s_uac_device->spk_queue_diag,\n"
        b"                                                  (uint32_t)bytes_read);\n"
        b"            }\n",
        "successful queue enqueue accounting",
    )
    source = replace_once(
        source,
        b"    const uint16_t bytes_available = tud_audio_n_available(func_id);\n",
        b"    const uint16_t bytes_available = tud_audio_n_available(func_id);\n"
        b"    tu_fifo_t *speaker_fifo = tud_audio_n_get_ep_out_ff(func_id);\n"
        b"    if (speaker_fifo != NULL) {\n"
        b"        const bool fifo_overflowed = tu_fifo_overflowed(speaker_fifo);\n"
        b"        const uint16_t fifo_capacity = tu_fifo_depth(speaker_fifo);\n"
        b"        portENTER_CRITICAL_ISR(&s_mux);\n"
        b"        utl01_spk_queue_diag_observe_fifo(&s_uac_device->spk_queue_diag,\n"
        b"                                          bytes_available,\n"
        b"                                          fifo_capacity,\n"
        b"                                          fifo_overflowed);\n"
        b"        portEXIT_CRITICAL_ISR(&s_mux);\n"
        b"    }\n",
        "TinyUSB speaker FIFO overflow and high-water observation",
    )
    source = replace_once(
        source,
        b"            UAC_ENTER_CRITICAL();\n"
        b"            utl01_spk_queue_release(&s_uac_device->spk_queue, slot_index, false);\n"
        b"            UAC_EXIT_CRITICAL();\n",
        b"            UAC_ENTER_CRITICAL();\n"
        b"            if (utl01_spk_queue_release(&s_uac_device->spk_queue, slot_index, false)) {\n"
        b"                utl01_spk_queue_diag_note_dequeue(&s_uac_device->spk_queue_diag,\n"
        b"                                                  (uint32_t)bytes);\n"
        b"            }\n"
        b"            UAC_EXIT_CRITICAL();\n",
        "callback dequeue accounting",
    )
    source = replace_once(
        source,
        b"    stats->invalid_packets = snapshot.invalid_packets;\n    UAC_EXIT_CRITICAL();\n",
        b"    stats->invalid_packets = snapshot.invalid_packets;\n"
        b"    stats->fifo_overflow_observations = s_uac_device->spk_queue_diag.fifo_overflow_observations;\n"
        b"    stats->fifo_high_water_bytes = s_uac_device->spk_queue_diag.fifo_high_water_bytes;\n"
        b"    stats->fifo_capacity_bytes = s_uac_device->spk_queue_diag.fifo_capacity_bytes;\n"
        b"    stats->enqueued_packets = s_uac_device->spk_queue_diag.enqueued_packets;\n"
        b"    stats->dequeued_packets = s_uac_device->spk_queue_diag.dequeued_packets;\n"
        b"    stats->enqueued_bytes = s_uac_device->spk_queue_diag.enqueued_bytes;\n"
        b"    stats->dequeued_bytes = s_uac_device->spk_queue_diag.dequeued_bytes;\n"
        b"    UAC_EXIT_CRITICAL();\n",
        "bounded diagnostic queue getter snapshot",
    )
    return source, header


def apply(component: Path) -> dict[str, object]:
    source_path = component / "usb_device_uac.c"
    header_path = component / "include" / "usb_device_uac.h"
    source = normalized(source_path.read_bytes())
    header = normalized(header_path.read_bytes())
    source_hash = digest(source)
    header_hash = digest(header)
    already = (source_hash == DIAG_POSTIMAGE_SOURCE_SHA256 and
               header_hash == DIAG_POSTIMAGE_HEADER_SHA256)
    if already:
        pass
    elif (source_hash == PLAYBACK_POSTIMAGE_SOURCE_SHA256 and
          header_hash == PLAYBACK_POSTIMAGE_HEADER_SHA256):
        source, header = transform_diagnostics(source, header)
    else:
        if MARKER_DIAGNOSTICS in source or MARKER_DIAGNOSTICS in header:
            raise ValueError("partial or unexpected queue diagnostics overlay detected")
        raise ValueError("UAC source/header hashes do not match the verified queue postimage or diagnostics postimage")

    if digest(source) != DIAG_POSTIMAGE_SOURCE_SHA256:
        raise ValueError(f"transformed diagnostics source hash changed: {digest(source)}")
    if digest(header) != DIAG_POSTIMAGE_HEADER_SHA256:
        raise ValueError(f"transformed diagnostics header hash changed: {digest(header)}")

    helper_source_path = Path(__file__).resolve().parents[2] / (
        "specimens/utilities/UTL-01-sequence-signal/firmware/main/utl01_spk_queue_diag.h"
    )
    helper_source = normalized(helper_source_path.read_bytes())
    if digest(helper_source) != QUEUE_DIAG_HELPER_SHA256:
        raise ValueError(f"checked-in queue diagnostics helper hash changed: {digest(helper_source)}")
    if not already:
        source_path.write_bytes(source)
        header_path.write_bytes(header)
    helper_path = component / "utl01_spk_queue_diag.h"
    helper_path.write_bytes(helper_source)
    if digest(normalized(helper_path.read_bytes())) != QUEUE_DIAG_HELPER_SHA256:
        raise ValueError("generated queue diagnostics helper does not match checked-in source")
    return {
        "schema": "utl01-uac-playback-queue-diagnostics-overlay-1",
        "verdict": "PASS",
        "already_applied": already,
        "base_queue_source_sha256": PLAYBACK_POSTIMAGE_SOURCE_SHA256,
        "base_queue_header_sha256": PLAYBACK_POSTIMAGE_HEADER_SHA256,
        "postimage_source_sha256": digest(source),
        "postimage_header_sha256": digest(header),
        "diagnostics_helper_sha256": digest(helper_source),
        "observations": [
            "queue depth, high-water, full, stale and invalid counts",
            "TinyUSB OUT FIFO overflow flag observations and byte high-water/capacity",
            "queue enqueue/dequeue packet and byte totals",
            "bounded optional HID Feature report ID 3 on control GET_REPORT",
        ],
        "scope": "diagnostic counters only; does not change USB audio callback flow, HID Input report ID 2, or playback qualification verdict policy",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component-dir", required=True, type=Path,
                        help="isolated UAC component copy already patched with playback queue overlay")
    args = parser.parse_args()
    print(json.dumps(apply(args.component_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
