#!/usr/bin/env python3
"""Apply and verify the UTL-01 playback packet queue overlay to UAC 1.3.2 V5."""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path

from apply_uac_lifecycle_patch import (
    EXPECTED_COMPONENT_COMMIT,
    EXPECTED_COMPONENT_VERSION,
    PATCHED_HEADER_SHA256 as PLAYBACK_PREIMAGE_HEADER_SHA256,
    PATCHED_SOURCE_SHA256 as PLAYBACK_PREIMAGE_SOURCE_SHA256,
    digest,
    normalized,
    replace_once,
)

PLAYBACK_POSTIMAGE_SOURCE_SHA256 = "6363346bb31077a10151d83573f819297951e82d61920741a15de575a6a3b898"
PLAYBACK_POSTIMAGE_HEADER_SHA256 = "b82c19ee7992d3c96688823d35269cdd8f2d405b0cf9133961be72953d9caa16"
SPK_QUEUE_HELPER_SHA256 = "e9e6a592000df5a5f2083c3097431f3662774ab9bf43cb1c3b2a7b66fb4b4575"
MARKER_PLAYBACK = b"UTL01_SPK_PACKET_QUEUE_V1"

def transform_playback_queue(source: bytes, header: bytes) -> tuple[bytes, bytes]:
    """Replace V5's mutable speaker slot with a bounded generation-tagged ring."""
    header = replace_once(
        header,
        b"typedef void (*uac_set_interface_cb_t)(uint8_t interface_number, uint8_t alternate_setting, void *cb_ctx);\n",
        b"typedef void (*uac_set_interface_cb_t)(uint8_t interface_number, uint8_t alternate_setting, void *cb_ctx);\n"
        b"\n"
        b"// Bounded task-context snapshot of the UTL-01 playback handoff.\n"
        b"typedef struct {\n"
        b"    uint32_t queued_packets;\n"
        b"    uint32_t high_water_packets;\n"
        b"    uint32_t full_events;\n"
        b"    uint32_t stale_packets;\n"
        b"    uint32_t invalid_packets;\n"
        b"} uac_speaker_queue_stats_t;\n",
        "speaker queue stats type",
    )
    header = replace_once(
        header,
        b"esp_err_t uac_device_init(uac_device_config_t *config);\n",
        b"esp_err_t uac_device_init(uac_device_config_t *config);\n"
        b"\n"
        b"/** Return bounded playback queue counters from task context. */\n"
        b"esp_err_t uac_device_get_speaker_queue_stats(uac_speaker_queue_stats_t *stats);\n",
        "speaker queue stats getter declaration",
    )

    source = replace_once(
        source,
        b'#include "utl01_mic_pending.h"\n',
        b'#include "utl01_mic_pending.h"\n#include "utl01_spk_queue.h"\n',
        "speaker packet queue helper include",
    )
    source = replace_once(
        source,
        b"    int spk_data_size;                                           // Speaker data size received in the last frame\n",
        b"    utl01_spk_queue_t spk_queue;                               // Metadata for the existing spk_buf packet ring\n"
        b"    bool spk_new_play;\n"
        b"    bool spk_prefill_in_progress;\n"
        b"    int64_t spk_last_time_us;\n",
        "single mutable speaker size state",
    )
    source = replace_once(
        source,
        b"    // UTL01_MIC_PENDING_HANDOFF_V5\n",
        b"    // UTL01_MIC_PENDING_HANDOFF_V5\n    // UTL01_SPK_PACKET_QUEUE_V1\n",
        "speaker packet queue marker",
    )
    source = replace_once(
        source,
        b"#define UAC_EXIT_CRITICAL()     portEXIT_CRITICAL(&s_mux)\n",
        b"#define UAC_EXIT_CRITICAL()     portEXIT_CRITICAL(&s_mux)\n\n"
        b"_Static_assert(CFG_TUD_AUDIO_FUNC_1_EP_OUT_SW_BUF_SZ >=\n"
        b"               UTL01_SPK_QUEUE_SLOTS * UTL01_SPK_QUEUE_PACKET_BYTES,\n"
        b"               \"speaker ring must fit in the existing spk_buf allocation\");\n",
        "speaker packet ring storage assertion",
    )

    source = replace_once(
        source,
        b'''        UAC_ENTER_CRITICAL();
        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_active = false;
        UAC_EXIT_CRITICAL();
        TU_LOG2("Speaker interface closed");
''',
        b'''        UAC_ENTER_CRITICAL();
        s_uac_device->spk_new_play = true;
        s_uac_device->spk_prefill_in_progress = false;
        s_uac_device->spk_last_time_us = 0;
        s_uac_device->spk_active = false;
        UAC_EXIT_CRITICAL();
        xTaskNotifyGive(s_uac_device->spk_task_handle);
        TU_LOG2("Speaker interface closed");
''',
        "speaker close invalidation and wake",
    )
    source = replace_once(
        source,
        b'''        ++s_uac_device->spk_generation;
        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_active = false;
        UAC_EXIT_CRITICAL();
    }
#endif''',
        b'''        ++s_uac_device->spk_generation;
        s_uac_device->spk_new_play = true;
        s_uac_device->spk_prefill_in_progress = false;
        s_uac_device->spk_last_time_us = 0;
        s_uac_device->spk_active = false;
        UAC_EXIT_CRITICAL();
        xTaskNotifyGive(s_uac_device->spk_task_handle);
    }
#endif''',
        "speaker generation invalidation and wake",
    )
    source = replace_once(
        source,
        b'''        UAC_ENTER_CRITICAL();
        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_resolution = spk_resolutions_per_format[alt - 1];
        s_uac_device->spk_bytes_per_ms = s_uac_device->current_sample_rate / 1000 * SPEAK_CHANNEL_NUM * CFG_TUD_AUDIO_FUNC_1_FORMAT_1_N_BYTES_PER_SAMPLE_RX;
        s_uac_device->spk_active = true;
        UAC_EXIT_CRITICAL();
''',
        b'''        UAC_ENTER_CRITICAL();
        s_uac_device->spk_new_play = true;
        s_uac_device->spk_prefill_in_progress = false;
        s_uac_device->spk_last_time_us = 0;
        s_uac_device->spk_resolution = spk_resolutions_per_format[alt - 1];
        s_uac_device->spk_bytes_per_ms = s_uac_device->current_sample_rate / 1000 * SPEAK_CHANNEL_NUM * CFG_TUD_AUDIO_FUNC_1_FORMAT_1_N_BYTES_PER_SAMPLE_RX;
        s_uac_device->spk_active = true;
        UAC_EXIT_CRITICAL();
''',
        "speaker start prefill state",
    )

    rx_pattern = re.compile(rb"(?ms)^bool tud_audio_rx_done_isr\(.*?^bool tud_audio_tx_done_isr")
    rx_replacement = b'''static size_t spk_queue_read_fifo(uint8_t func_id,
                                 size_t bytes_required,
                                 size_t chunk_bytes,
                                 uint32_t generation)
{
    size_t bytes_queued = 0;
    const size_t frame_bytes = CFG_TUD_AUDIO_FUNC_1_FORMAT_1_FRAME_SZ_RX;
    while (bytes_queued < bytes_required) {
        size_t request = bytes_required - bytes_queued;
        if (request > chunk_bytes) request = chunk_bytes;
        if (request > UTL01_SPK_QUEUE_PACKET_BYTES) request = UTL01_SPK_QUEUE_PACKET_BYTES;

        uint8_t slot_index = 0;
        uint8_t *slot_data = NULL;
        bool reserved = false;
        portENTER_CRITICAL_ISR(&s_mux);
        if (s_uac_device->spk_active && s_uac_device->spk_generation == generation &&
            utl01_spk_queue_reserve(&s_uac_device->spk_queue, &slot_index)) {
            slot_data = s_uac_device->spk_buf +
                        (size_t)slot_index * UTL01_SPK_QUEUE_PACKET_BYTES;
            reserved = true;
        }
        portEXIT_CRITICAL_ISR(&s_mux);
        if (!reserved) break;

        uint16_t bytes_read = tud_audio_n_read(func_id, slot_data, (uint16_t)request);
        if (bytes_read == 0) break;

        bool current_generation;
        bool committed = false;
        portENTER_CRITICAL_ISR(&s_mux);
        current_generation = s_uac_device->spk_active &&
                             s_uac_device->spk_generation == generation;
        if (current_generation) {
            committed = utl01_spk_queue_commit(&s_uac_device->spk_queue, slot_index,
                                               bytes_read, frame_bytes, generation);
        } else {
            utl01_spk_queue_note_stale_read(&s_uac_device->spk_queue);
        }
        portEXIT_CRITICAL_ISR(&s_mux);
        if (!current_generation || !committed) break;

        bytes_queued += bytes_read;
        if (bytes_read < request) break;
    }
    return bytes_queued;
}

bool tud_audio_rx_done_isr(uint8_t rhport, uint16_t n_bytes_received, uint8_t func_id, uint8_t ep_out, uint8_t cur_alt_setting)
{
    (void)rhport;
    (void)n_bytes_received;
    (void)ep_out;
    (void)cur_alt_setting;

    const int64_t now = esp_timer_get_time();
    const int64_t new_play_interval_us = utl01_spk_new_play_interval_us(CONFIG_UAC_SPK_NEW_PLAY_INTERVAL);
    bool clear_fifo = false;
    bool active;
    bool new_play;
    bool prefill_started = false;
    uint32_t generation;
    size_t bytes_per_ms;

    portENTER_CRITICAL_ISR(&s_mux);
    if (now - s_uac_device->spk_last_time_us > new_play_interval_us) {
        s_uac_device->spk_new_play = true;
        clear_fifo = true;
    }
    s_uac_device->spk_last_time_us = now;
    active = s_uac_device->spk_active;
    new_play = s_uac_device->spk_new_play;
    generation = s_uac_device->spk_generation;
    bytes_per_ms = s_uac_device->spk_bytes_per_ms;
    portEXIT_CRITICAL_ISR(&s_mux);

    if (clear_fifo) {
        tud_audio_n_clear_ep_out_ff(func_id);
    }
    if (!active || bytes_per_ms == 0) {
        return true;
    }

    const uint16_t bytes_available = tud_audio_n_available(func_id);
    const size_t frame_bytes = CFG_TUD_AUDIO_FUNC_1_FORMAT_1_FRAME_SZ_RX;
    size_t bytes_required;
    size_t needed_slots = 1;
    if (new_play) {
        bytes_required = SPK_INTERVAL_MS * bytes_per_ms / 2;
        if (bytes_available < bytes_required) {
            return true;
        }
        needed_slots = (bytes_required + UTL01_SPK_QUEUE_PACKET_BYTES - 1) /
                       UTL01_SPK_QUEUE_PACKET_BYTES;
        portENTER_CRITICAL_ISR(&s_mux);
        const bool enough_slots = utl01_spk_queue_free(&s_uac_device->spk_queue) >= needed_slots;
        if (!enough_slots) {
            utl01_spk_queue_note_full(&s_uac_device->spk_queue);
        } else if (s_uac_device->spk_active && s_uac_device->spk_generation == generation) {
            // Keep the consumer behind this prefill transaction until all
            // frame-aligned chunks are committed or a short read aborts it.
            s_uac_device->spk_prefill_in_progress = true;
            prefill_started = true;
        }
        portEXIT_CRITICAL_ISR(&s_mux);
        if (!enough_slots) {
            return true;
        }
    } else {
        bytes_required = bytes_available;
        if (bytes_required > UTL01_SPK_QUEUE_PACKET_BYTES) {
            bytes_required = UTL01_SPK_QUEUE_PACKET_BYTES;
        }
        bytes_required -= bytes_required % frame_bytes;
        if (bytes_required == 0u) {
            return true;
        }
    }

    size_t bytes_queued = spk_queue_read_fifo(func_id, bytes_required,
                                             UTL01_SPK_QUEUE_PACKET_BYTES, generation);
    bool notify_task = bytes_queued > 0;
    if (new_play && prefill_started) {
        portENTER_CRITICAL_ISR(&s_mux);
        if (s_uac_device->spk_active && s_uac_device->spk_generation == generation &&
            bytes_queued == bytes_required) {
            s_uac_device->spk_new_play = false;
        }
        s_uac_device->spk_prefill_in_progress = false;
        portEXIT_CRITICAL_ISR(&s_mux);
        notify_task = true;
    }
    if (notify_task) {
        BaseType_t higher_priority_task_woken = pdFALSE;
        vTaskNotifyGiveFromISR(s_uac_device->spk_task_handle, &higher_priority_task_woken);
        portYIELD_FROM_ISR(higher_priority_task_woken);
    }
    return true;
}

bool tud_audio_tx_done_isr'''
    source, count = rx_pattern.subn(rx_replacement, source)
    if count != 1:
        raise ValueError(f"expected one speaker RX callback to replace, found {count}")

    speaker_task_pattern = re.compile(rb"(?ms)^static void usb_spk_task\(void \*pvParam\)\n\{.*?^\}\n#endif")
    speaker_task_replacement = b'''static void usb_spk_task(void *pvParam)
{
    (void)pvParam;
    while (1) {
        // Notifications only wake the consumer. The ring indices, not the
        // FreeRTOS notification count, determine how many packets are pending.
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        while (1) {
            uint8_t slot_index = 0;
            size_t bytes = 0;
            uint32_t generation = 0;
            uint32_t current_generation;
            bool active;
            bool available;
            bool stale;
            bool prefill_pending;
            uint8_t *slot_data = NULL;

            UAC_ENTER_CRITICAL();
            prefill_pending = s_uac_device->spk_prefill_in_progress;
            available = !prefill_pending && utl01_spk_queue_peek(&s_uac_device->spk_queue,
                                                                 &slot_index, &bytes, &generation);
            active = s_uac_device->spk_active;
            current_generation = s_uac_device->spk_generation;
            stale = available && (!active || generation != current_generation);
            if (stale) {
                utl01_spk_queue_release(&s_uac_device->spk_queue, slot_index, true);
            }
            UAC_EXIT_CRITICAL();
            if (prefill_pending) {
                break;
            }
            if (!available) {
                break;
            }
            if (stale) {
                continue;
            }

            // This locked generation check is the callback admission point. A
            // stop after admission cannot revoke an in-flight call; its slot
            // remains counted and cannot be reused until the callback returns.
            UAC_ENTER_CRITICAL();
            active = s_uac_device->spk_active;
            current_generation = s_uac_device->spk_generation;
            stale = !active || generation != current_generation;
            if (stale) {
                utl01_spk_queue_release(&s_uac_device->spk_queue, slot_index, true);
            } else {
                slot_data = s_uac_device->spk_buf +
                            (size_t)slot_index * UTL01_SPK_QUEUE_PACKET_BYTES;
            }
            UAC_EXIT_CRITICAL();
            if (stale) {
                continue;
            }

            if (s_uac_device->user_cfg.output_cb) {
                s_uac_device->user_cfg.output_cb(slot_data, bytes, s_uac_device->user_cfg.cb_ctx);
            }

            UAC_ENTER_CRITICAL();
            utl01_spk_queue_release(&s_uac_device->spk_queue, slot_index, false);
            UAC_EXIT_CRITICAL();
        }
    }
}
#endif'''
    source, count = speaker_task_pattern.subn(speaker_task_replacement, source)
    if count != 1:
        raise ValueError(f"expected one speaker consumer task to replace, found {count}")

    source = replace_once(
        source,
        b"esp_err_t uac_device_init(uac_device_config_t *config)\n{\n",
        b'''esp_err_t uac_device_get_speaker_queue_stats(uac_speaker_queue_stats_t *stats)
{
    if (stats == NULL) {
        return ESP_ERR_INVALID_ARG;
    }
    if (s_uac_device == NULL) {
        return ESP_ERR_INVALID_STATE;
    }
    UAC_ENTER_CRITICAL();
    utl01_spk_queue_stats_t snapshot;
    utl01_spk_queue_get_stats(&s_uac_device->spk_queue, &snapshot);
    stats->queued_packets = snapshot.queued_packets;
    stats->high_water_packets = snapshot.high_water_packets;
    stats->full_events = snapshot.full_events;
    stats->stale_packets = snapshot.stale_packets;
    stats->invalid_packets = snapshot.invalid_packets;
    UAC_EXIT_CRITICAL();
    return ESP_OK;
}

esp_err_t uac_device_init(uac_device_config_t *config)
{
''',
        "speaker queue stats getter",
    )
    return source, header

def apply(component: Path) -> dict[str, object]:
    manifest = (component / "idf_component.yml").read_text(encoding="utf-8")
    if not re.search(r"(?m)^version:\s*1\.3\.2\s*$", manifest):
        raise ValueError("managed UAC component is not version 1.3.2")
    if EXPECTED_COMPONENT_COMMIT not in manifest:
        raise ValueError("managed UAC component repository commit does not match the pinned source")
    source_path = component / "usb_device_uac.c"
    header_path = component / "include" / "usb_device_uac.h"
    source = normalized(source_path.read_bytes())
    header = normalized(header_path.read_bytes())
    source_hash = digest(source)
    header_hash = digest(header)
    already = source_hash == PLAYBACK_POSTIMAGE_SOURCE_SHA256 and header_hash == PLAYBACK_POSTIMAGE_HEADER_SHA256
    if already:
        pass
    elif source_hash == PLAYBACK_PREIMAGE_SOURCE_SHA256 and header_hash == PLAYBACK_PREIMAGE_HEADER_SHA256:
        source, header = transform_playback_queue(source, header)
    else:
        if MARKER_PLAYBACK in source or MARKER_PLAYBACK in header:
            raise ValueError("partial or unexpected playback overlay detected; restore the V5 lifecycle component before rebuilding")
        raise ValueError("UAC source/header hashes do not match the verified V5 preimage or playback postimage")

    if digest(source) != PLAYBACK_POSTIMAGE_SOURCE_SHA256:
        raise ValueError(f"transformed UAC source hash changed: {digest(source)}")
    if digest(header) != PLAYBACK_POSTIMAGE_HEADER_SHA256:
        raise ValueError(f"transformed UAC header hash changed: {digest(header)}")
    helper_source_path = Path(__file__).resolve().parents[2] / "specimens/utilities/UTL-01-sequence-signal/firmware/main/utl01_spk_queue.h"
    helper_source = normalized(helper_source_path.read_bytes())
    if digest(helper_source) != SPK_QUEUE_HELPER_SHA256:
        raise ValueError(f"checked-in speaker queue helper hash changed: {digest(helper_source)}")
    if not already:
        source_path.write_bytes(source)
        header_path.write_bytes(header)
    helper_path = component / "utl01_spk_queue.h"
    helper_path.write_bytes(helper_source)
    if digest(normalized(helper_path.read_bytes())) != SPK_QUEUE_HELPER_SHA256:
        raise ValueError("generated speaker queue helper does not match the checked-in source")
    return {
        "schema": "utl01-uac-playback-queue-overlay-1",
        "verdict": "PASS",
        "component_version": EXPECTED_COMPONENT_VERSION,
        "component_repository_commit": EXPECTED_COMPONENT_COMMIT,
        "already_applied": already,
        "preimage_source_sha256": PLAYBACK_PREIMAGE_SOURCE_SHA256,
        "preimage_header_sha256": PLAYBACK_PREIMAGE_HEADER_SHA256,
        "postimage_source_sha256": digest(source),
        "postimage_header_sha256": digest(header),
        "speaker_queue_helper_sha256": digest(helper_source),
        "speaker_queue_slots": 11,
        "speaker_queue_packet_bytes": 196,
        "speaker_queue_payload_bytes": 2156,
        "speaker_queue_metadata_bytes": 88,
        "overlay": "11-entry SPSC packet ring reuses existing spk_buf; frame-aligns prefill chunks, preserves ISR FIFO reads and feedback, drains all queued packets per worker wake, holds callback-owned slots until return, and corrects interval units to microseconds; bus reset/suspend recovery is not qualified",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component-dir", required=True, type=Path,
                        help="isolated UAC component copy for the playback-queue profile")
    args = parser.parse_args()
    print(json.dumps(apply(args.component_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
