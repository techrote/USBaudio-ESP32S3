#!/usr/bin/env python3
"""Verify the isolated UTL-01 playback queue overlay and reject marker tampering."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from apply_uac_playback_queue_patch import (
    PLAYBACK_POSTIMAGE_HEADER_SHA256,
    PLAYBACK_POSTIMAGE_SOURCE_SHA256,
    SPK_QUEUE_HELPER_SHA256,
    apply,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component-dir", required=True, type=Path)
    args = parser.parse_args()
    result = apply(args.component_dir)
    if not result["already_applied"]:
        raise SystemExit("playback queue overlay was not already applied by the queue-profile build")

    source = (args.component_dir / "usb_device_uac.c").read_bytes().replace(b"\r\n", b"\n")
    header_text = (args.component_dir / "include/usb_device_uac.h").read_text(encoding="utf-8")
    source_text = source.decode("utf-8")
    helper_source = Path(__file__).resolve().parents[2] / "specimens/utilities/UTL-01-sequence-signal/firmware/main/utl01_spk_queue.h"
    helper_generated = args.component_dir / "utl01_spk_queue.h"
    helper_source_bytes = helper_source.read_bytes().replace(b"\r\n", b"\n")
    helper_generated_bytes = helper_generated.read_bytes().replace(b"\r\n", b"\n")
    helper_matches = helper_source_bytes == helper_generated_bytes
    helper_matches = helper_matches and hashlib.sha256(helper_source_bytes).hexdigest() == SPK_QUEUE_HELPER_SHA256

    rx_start = source_text.index("static size_t spk_queue_read_fifo(")
    rx_end = source_text.index("\nbool tud_audio_tx_done_isr(", rx_start)
    rx_text = source_text[rx_start:rx_end]
    task_start = source_text.index("static void usb_spk_task(")
    task_end = source_text.index("\n#endif", task_start)
    task_text = source_text[task_start:task_end]
    interface_start = source_text.index("bool tud_audio_set_itf_cb(")
    interface_end = source_text.index("\nstatic size_t spk_queue_read_fifo(", interface_start)
    interface_text = source_text[interface_start:interface_end]

    invariants = {
        "pinned_preimage_and_postimage_hashes": result["postimage_source_sha256"] == PLAYBACK_POSTIMAGE_SOURCE_SHA256
            and result["postimage_header_sha256"] == PLAYBACK_POSTIMAGE_HEADER_SHA256,
        "bounded_audio_storage_fits_existing_spk_buffer": "_Static_assert(CFG_TUD_AUDIO_FUNC_1_EP_OUT_SW_BUF_SZ >=" in source_text
            and "UTL01_SPK_QUEUE_SLOTS * UTL01_SPK_QUEUE_PACKET_BYTES" in source_text,
        "tinyusb_fifo_read_remains_in_rx_isr_path": "tud_audio_n_read(func_id, slot_data" in rx_text,
        "prefill_uses_frame_aligned_multislot_chunks": "bytes_required = SPK_INTERVAL_MS * bytes_per_ms / 2" in rx_text
            and "UTL01_SPK_QUEUE_PACKET_BYTES - 1" in rx_text
            and "CFG_TUD_AUDIO_FUNC_1_FORMAT_1_FRAME_SZ_RX" in rx_text
            and "spk_prefill_in_progress = true" in rx_text,
        "idle_interval_uses_microseconds": "utl01_spk_new_play_interval_us(CONFIG_UAC_SPK_NEW_PLAY_INTERVAL)" in rx_text,
        "worker_drains_queue_after_coalesced_wake": "ulTaskNotifyTake(pdTRUE, portMAX_DELAY)" in task_text
            and "while (1)" in task_text and "if (!available)" in task_text and "break;" in task_text
            and "prefill_pending" in task_text,
        "callback_owned_slot_released_only_after_return": task_text.index("output_cb(slot_data") < task_text.index(
            "utl01_spk_queue_release(&s_uac_device->spk_queue, slot_index, false)"),
        "queued_stale_generations_are_dropped": "generation != current_generation" in task_text
            and "utl01_spk_queue_release(&s_uac_device->spk_queue, slot_index, true)" in task_text,
        "callback_admission_semantics_are_explicit": "callback admission point" in task_text
            and "cannot revoke an in-flight call" in task_text,
        "set_interface_transition_preserves_inflight_slot_ownership": "utl01_spk_queue_reset" not in interface_text,
        "queue_overflow_and_highwater_getter_is_bounded": "uac_device_get_speaker_queue_stats" in header_text
            and "full_events" in header_text and "high_water_packets" in header_text,
        "checked_in_helper_matches_generated_copy": helper_matches,
    }
    if not all(invariants.values()):
        raise SystemExit(f"playback queue invariants failed: {invariants}")

    with tempfile.TemporaryDirectory(prefix="utl01-playback-queue-tamper-") as temporary:
        copy = Path(temporary) / "component"
        shutil.copytree(args.component_dir, copy)
        source_path = copy / "usb_device_uac.c"
        content = source_path.read_bytes()
        marker = b"UTL01_SPK_PACKET_QUEUE_V1"
        if content.count(marker) != 1:
            raise SystemExit("expected one queue marker in generated source")
        source_path.write_bytes(content.replace(marker, b"UTL01_SPK_PACKET_QUEUE_X1", 1))
        try:
            apply(copy)
        except ValueError as error:
            rejection = str(error)
        else:
            raise SystemExit("marker-only playback source tampering was incorrectly accepted")

    print(json.dumps({
        "schema": "utl01-playback-queue-overlay-check-1",
        "verdict": "PASS",
        "idempotent_postimage": True,
        "generation_scope": "SET_INTERFACE queued-packet rejection; bus reset, unmount, suspend and resume recovery are NOT-QUALIFIED",
        "invariants": invariants,
        "marker_only_tamper_rejected": True,
        "rejection": rejection,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
