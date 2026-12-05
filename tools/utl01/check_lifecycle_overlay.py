#!/usr/bin/env python3
"""Check UTL-01 overlay idempotence, generation parity and marker-only tampering."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from apply_uac_lifecycle_patch import PENDING_HELPER_SHA256, apply


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component-dir", required=True, type=Path)
    args = parser.parse_args()
    result = apply(args.component_dir)
    if not result["already_applied"]:
        raise SystemExit("overlay was not already applied by the target build")

    source_text = (args.component_dir / "usb_device_uac.c").read_text(encoding="utf-8")
    header_text = (args.component_dir / "include/usb_device_uac.h").read_text(encoding="utf-8")
    repo_root = Path(__file__).resolve().parents[2]
    app_source = repo_root / "specimens/utilities/UTL-01-sequence-signal/firmware/main/main.cpp"
    helper_source = repo_root / "specimens/utilities/UTL-01-sequence-signal/firmware/main/utl01_mic_pending.h"
    helper_generated = args.component_dir / "utl01_mic_pending.h"
    app_text = app_source.read_text(encoding="utf-8")
    set_interface_start = source_text.index("bool tud_audio_set_itf_cb(")
    set_interface_end = source_text.index("\nbool tud_audio_rx_done_isr(", set_interface_start)
    set_interface_text = source_text[set_interface_start:set_interface_end]
    mic_task_start = source_text.index("static void usb_mic_task(")
    mic_task_end = source_text.index("\n#endif", mic_task_start)
    mic_task_text = source_text[mic_task_start:mic_task_end]
    tx_start = source_text.index("bool tud_audio_tx_done_isr(")
    tx_end = source_text.index("\n#if SPEAK_CHANNEL_NUM", tx_start)
    tx_text = source_text[tx_start:tx_end]
    rx_start = source_text.index("bool tud_audio_rx_done_isr(")
    rx_end = source_text.index("\nbool tud_audio_tx_done_isr(", rx_start)
    rx_text = source_text[rx_start:rx_end]
    helper_digest_matches = helper_source.read_bytes() == helper_generated.read_bytes()
    helper_digest_matches = helper_digest_matches and hashlib.sha256(
        helper_source.read_bytes().replace(b"\r\n", b"\n")
    ).hexdigest() == PENDING_HELPER_SHA256
    invariants = {
        "one_speaker_generation_increment": source_text.count("++s_uac_device->spk_generation;") == 1,
        "one_microphone_generation_increment": source_text.count("++s_uac_device->mic_generation;") == 1,
        "one_app_playback_generation_increment": app_text.count("++playback_stream_generation;") == 1,
        "one_app_capture_generation_increment": app_text.count("++capture_stream_generation;") == 1,
        "lease_generation_passed_to_app": source_text.count("&bytes_read, bytes_require") == 0
            and source_text.count("&bytes_read, generation, s_uac_device->user_cfg.cb_ctx") == 1,
        "public_input_callback_carries_generation": "size_t *bytes_read, uint32_t stream_generation, void *cb_ctx" in header_text,
        "component_mic_increment_precedes_app_callback": set_interface_text.index("++s_uac_device->mic_generation;") < set_interface_text.index(
            "s_uac_device->user_cfg.set_interface_cb(itf, alt, s_uac_device->user_cfg.cb_ctx)"
        ) < set_interface_text.index("s_uac_device->mic_active = true;"),
        "producer_gates_callback_on_empty_slot": mic_task_text.index("if (!can_produce)") < mic_task_text.index("s_uac_device->user_cfg.input_cb("),
        "producer_waits_on_notification": "ulTaskNotifyTake(pdTRUE, portMAX_DELAY)" in mic_task_text,
        "producer_callback_outside_critical_section": mic_task_text.index("UAC_EXIT_CRITICAL();") < mic_task_text.index(
            "s_uac_device->user_cfg.input_cb(") < mic_task_text.index("UAC_ENTER_CRITICAL();", mic_task_text.index("s_uac_device->user_cfg.input_cb(")),
        "publish_is_bounded_by_callback_request": "&s_uac_device->mic_pending, bytes_read,\n                    bytes_require," in mic_task_text
            and "size_bytes > capacity_bytes" in helper_source.read_text(encoding="utf-8"),
        "fifo_block_write_precedes_commit": tx_text.index("tud_audio_n_write(") < tx_text.index("utl01_mic_pending_commit("),
        "fifo_wait_keeps_pending_suffix": "fifo_remained >= bytes_pending" in tx_text and "mic_pending.offset_bytes" in tx_text,
        "fifo_commit_uses_isr_critical_section": "portENTER_CRITICAL_ISR(&s_mux)" in tx_text and "portEXIT_CRITICAL_ISR(&s_mux)" in tx_text,
        "fifo_commit_wakes_producer_after_isr_unlock": tx_text.index("portEXIT_CRITICAL_ISR(&s_mux)") < tx_text.index("vTaskNotifyGiveFromISR("),
        "fifo_commit_yields_only_through_isr_api": "portYIELD_FROM_ISR(higher_priority_task_woken)" in tx_text,
        "fifo_callback_has_no_task_logging_or_blocking": "ESP_LOG" not in tx_text and "ulTaskNotifyTake" not in tx_text,
        "speaker_callback_uses_isr_notification": "vTaskNotifyGiveFromISR(s_uac_device->spk_task_handle" in rx_text and "xTaskNotifyGive(" not in rx_text,
        "speaker_callback_yields_through_isr_api": "portYIELD_FROM_ISR(higher_priority_task_woken)" in rx_text,
        "interface_change_clears_and_wakes_waiter": set_interface_text.index("utl01_mic_pending_clear(") < set_interface_text.index("xTaskNotifyGive(s_uac_device->mic_task_handle)"),
        "generated_pending_helper_matches_source": helper_digest_matches,
    }
    if not all(invariants.values()):
        raise SystemExit(f"lifecycle generation invariants failed: {invariants}")

    with tempfile.TemporaryDirectory(prefix="utl01-overlay-check-") as temporary:
        copy = Path(temporary) / "component"
        shutil.copytree(args.component_dir, copy)
        source = copy / "usb_device_uac.c"
        content = source.read_bytes()
        invocation = b"        s_uac_device->user_cfg.set_interface_cb(itf, alt, s_uac_device->user_cfg.cb_ctx);\n"
        if content.count(invocation) != 1:
            raise SystemExit("expected exactly one lifecycle callback invocation to mutate")
        source.write_bytes(content.replace(invocation, b"", 1))
        try:
            apply(copy)
        except ValueError as error:
            rejection = str(error)
        else:
            raise SystemExit("marker-only altered component was incorrectly accepted")

    print(json.dumps({
        "schema": "utl01-mic-pending-overlay-check-3",
        "verdict": "PASS",
        "idempotent_postimage": True,
        "generation_invariants": invariants,
        "marker_only_tamper_rejected": True,
        "rejection": rejection,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
