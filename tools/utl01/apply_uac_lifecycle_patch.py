#!/usr/bin/env python3
"""Apply and verify the pinned UTL-01 stream-lifecycle overlay to UAC 1.3.2."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path

EXPECTED_COMPONENT_VERSION = "1.3.2"
EXPECTED_COMPONENT_COMMIT = "58c2f852125cb1606c2137fc9b697efc3ce1c3d0"
PRISTINE_SHA256 = {
    "usb_device_uac.c": "a74ec3ce51c92e668d4f24a22cce7d8e11446cc83554a79078c0f0b05c00ac52",
    "include/usb_device_uac.h": "823e7004083bbeda2605dd35d82f5093fdd59181f3b317b9c1e2c86b967171c4",
}
V4_SOURCE_SHA256 = "50e0b4e251278916667ffb071b718ea7e020a6b7f51da3ca197106b833fd94f3"
V4_HEADER_SHA256 = "2a0d6322a3da8f9ea36dfef8a53a4972b9b652f28f858d3f180e77e6c49e90eb"
PATCHED_SOURCE_SHA256 = "6babfbef957acce67c930502d43accda20c3f2df3e87c2851aa29275da622ab6"
PATCHED_HEADER_SHA256 = V4_HEADER_SHA256
PENDING_HELPER_SHA256 = "cc72ac5aca4670fc8292107ad118fd7a9e929b8e58aeaa64f576eb20e1c6ec89"
MARKER_V4 = b"UTL01_LIFECYCLE_HOOK_V4"
MARKER_V5 = b"UTL01_MIC_PENDING_HANDOFF_V5"


def normalized(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(data: bytes, old: bytes, new: bytes, name: str) -> bytes:
    count = data.count(old)
    if count != 1:
        raise ValueError(f"expected one {name} insertion point, found {count}")
    return data.replace(old, new, 1)


def append_after_prefix(data: bytes, prefix: bytes, appended: bytes, name: str) -> bytes:
    lines = [line for line in data.splitlines(keepends=True) if line.startswith(prefix)]
    if len(lines) != 1:
        raise ValueError(f"expected one {name} line, found {len(lines)}")
    return replace_once(data, lines[0], lines[0] + appended, name)


def transform_pristine(source: bytes, header: bytes) -> tuple[bytes, bytes]:
    old_input = b"typedef esp_err_t (*uac_input_cb_t)(uint8_t *buf, size_t len, size_t *bytes_read, void *cb_ctx);\n"
    new_input = b"typedef esp_err_t (*uac_input_cb_t)(uint8_t *buf, size_t len, size_t *bytes_read, uint32_t stream_generation, void *cb_ctx);\n"
    header = replace_once(header, old_input, new_input, "microphone lease callback typedef")
    old_typedef = b"typedef void (*uac_set_volume_cb_t)(uint32_t volume, void *cb_ctx);\n"
    header = replace_once(
        header, old_typedef,
        old_typedef + b"// UTL01_LIFECYCLE_HOOK_V4: one generation step per AS alternate-setting change; pass the mic lease.\n"
        + b"typedef void (*uac_set_interface_cb_t)(uint8_t interface_number, uint8_t alternate_setting, void *cb_ctx);\n",
        "public callback typedefs",
    )
    header = append_after_prefix(
        header, b"    uac_set_volume_cb_t set_volume_cb;",
        b"    uac_set_interface_cb_t set_interface_cb;   /*!< optional callback before a streaming alternate-setting change */\n",
        "public config field",
    )
    source = replace_once(
        source, b"    bool spk_active;\n    bool mic_active;\n",
        b"    bool spk_active;\n    bool mic_active;\n    uint32_t spk_generation;\n    uint32_t mic_generation;\n",
        "stream generation state",
    )
    source = replace_once(
        source, b"    s_uac_device->user_cfg.set_volume_cb = config->set_volume_cb;\n",
        b"    s_uac_device->user_cfg.set_volume_cb = config->set_volume_cb;\n"
        + b"    s_uac_device->user_cfg.set_interface_cb = config->set_interface_cb;\n",
        "config copy",
    )
    source = replace_once(
        source,
        b'''    if (s_uac_device->spk_itf_num == itf && alt == 0) {
        TU_LOG2("Speaker interface closed");
        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_active = false;
    }
''',
        b'''    if (s_uac_device->spk_itf_num == itf && alt == 0) {
        UAC_ENTER_CRITICAL();
        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_active = false;
        UAC_EXIT_CRITICAL();
        TU_LOG2("Speaker interface closed");
    }
''', "speaker close state")
    source = replace_once(
        source,
        b'''    if (s_uac_device->mic_itf_num == itf && alt == 0) {
        TU_LOG2("Microphone interface closed");
        s_uac_device->mic_data_size = 0;
        s_uac_device->mic_active = false;
    }
''',
        b'''    if (s_uac_device->mic_itf_num == itf && alt == 0) {
        UAC_ENTER_CRITICAL();
        s_uac_device->mic_data_size = 0;
        s_uac_device->mic_active = false;
        UAC_EXIT_CRITICAL();
        TU_LOG2("Microphone interface closed");
    }
''', "microphone close state")
    source = replace_once(
        source,
        b'    TU_LOG2("Set interface %d alt %d\\r\\n", itf, alt);\n\n#if SPEAK_CHANNEL_NUM',
        b'''    TU_LOG2("Set interface %d alt %d\\r\\n", itf, alt);

    // UTL01_LIFECYCLE_HOOK_V4: advance each stream generation once before state changes.
#if SPEAK_CHANNEL_NUM
    if (s_uac_device->spk_itf_num == itf) {
        UAC_ENTER_CRITICAL();
        ++s_uac_device->spk_generation;
        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_active = false;
        UAC_EXIT_CRITICAL();
    }
#endif
#if MIC_CHANNEL_NUM
    if (s_uac_device->mic_itf_num == itf) {
        UAC_ENTER_CRITICAL();
        ++s_uac_device->mic_generation;
        s_uac_device->mic_data_size = 0;
        s_uac_device->mic_active = false;
        UAC_EXIT_CRITICAL();
    }
#endif
    if (s_uac_device->user_cfg.set_interface_cb != NULL) {
        s_uac_device->user_cfg.set_interface_cb(itf, alt, s_uac_device->user_cfg.cb_ctx);
    }

#if SPEAK_CHANNEL_NUM''', "pre-activation lifecycle hook")
    source = replace_once(
        source,
        b'''        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_resolution = spk_resolutions_per_format[alt - 1];
        s_uac_device->spk_active = true;
        s_uac_device->spk_bytes_per_ms = s_uac_device->current_sample_rate / 1000 * SPEAK_CHANNEL_NUM * CFG_TUD_AUDIO_FUNC_1_FORMAT_1_N_BYTES_PER_SAMPLE_RX;
        xTaskNotifyGive(s_uac_device->spk_task_handle);
''',
        b'''        UAC_ENTER_CRITICAL();
        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_resolution = spk_resolutions_per_format[alt - 1];
        s_uac_device->spk_bytes_per_ms = s_uac_device->current_sample_rate / 1000 * SPEAK_CHANNEL_NUM * CFG_TUD_AUDIO_FUNC_1_FORMAT_1_N_BYTES_PER_SAMPLE_RX;
        s_uac_device->spk_active = true;
        UAC_EXIT_CRITICAL();
        xTaskNotifyGive(s_uac_device->spk_task_handle);
''', "speaker activation ordering")
    source = replace_once(
        source,
        b'''        s_uac_device->mic_data_size = 0;
        s_uac_device->mic_resolution = mic_resolutions_per_format[alt - 1];
        s_uac_device->mic_active = true;
        s_uac_device->mic_bytes_per_ms = s_uac_device->current_sample_rate / 1000 * MIC_CHANNEL_NUM * CFG_TUD_AUDIO_FUNC_1_FORMAT_1_N_BYTES_PER_SAMPLE_TX;
''',
        b'''        UAC_ENTER_CRITICAL();
        s_uac_device->mic_data_size = 0;
        s_uac_device->mic_resolution = mic_resolutions_per_format[alt - 1];
        s_uac_device->mic_bytes_per_ms = s_uac_device->current_sample_rate / 1000 * MIC_CHANNEL_NUM * CFG_TUD_AUDIO_FUNC_1_FORMAT_1_N_BYTES_PER_SAMPLE_TX;
        s_uac_device->mic_active = true;
        UAC_EXIT_CRITICAL();
''', "microphone activation ordering")

    pattern = re.compile(rb"(?ms)^static void usb_mic_task\(void \*pvParam\)\n\{.*?^\}\n#endif")
    replacement = b'''static void usb_mic_task(void *pvParam)
{
    TickType_t xLastWakeTime = xTaskGetTickCount();
    while (1) {
        uint32_t generation;
        bool active;
        size_t bytes_require;
        uint8_t *write_buf;
        UAC_ENTER_CRITICAL();
        generation = s_uac_device->mic_generation;
        active = s_uac_device->mic_active;
        bytes_require = MIC_INTERVAL_MS * s_uac_device->mic_bytes_per_ms;
        write_buf = s_uac_device->mic_buf_write;
        UAC_EXIT_CRITICAL();
        if (!active) {
            ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
            xLastWakeTime = xTaskGetTickCount();
            continue;
        }

        if (s_uac_device->user_cfg.input_cb) {
            size_t bytes_read = 0;
            esp_err_t ret = s_uac_device->user_cfg.input_cb(write_buf, bytes_require, &bytes_read, generation, s_uac_device->user_cfg.cb_ctx);
            if (ret != ESP_OK) {
                ESP_LOGE(TAG, "Failed to read data from mic");
                xLastWakeTime = xTaskGetTickCount();
                vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(MIC_INTERVAL_MS));
                continue;
            }
            bool current_generation;
            UAC_ENTER_CRITICAL();
            current_generation = s_uac_device->mic_active &&
                                 s_uac_device->mic_generation == generation;
            if (current_generation) {
                uint8_t *tmp_buf = s_uac_device->mic_buf_write;
                s_uac_device->mic_buf_write = s_uac_device->mic_buf_read;
                s_uac_device->mic_buf_read = tmp_buf;
                s_uac_device->mic_data_size = bytes_read;
            }
            UAC_EXIT_CRITICAL();
            if (!current_generation) {
                // A stop/restart happened while input_cb ran; never publish that stale block.
                xLastWakeTime = xTaskGetTickCount();
                continue;
            }
        }
        vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(MIC_INTERVAL_MS));
    }
}
#endif'''
    source, count = pattern.subn(replacement, source)
    if count != 1:
        raise ValueError(f"expected one microphone task to replace, found {count}")
    return source, header


def transform_pending_handoff(source: bytes) -> bytes:
    """Add lossless backpressure to V4's single pending microphone block."""
    source = replace_once(
        source,
        b'#include "uac_descriptors.h"\n',
        b'#include "uac_descriptors.h"\n#include "utl01_mic_pending.h"\n',
        "pending handoff helper include",
    )
    source = replace_once(
        source,
        b"    int mic_data_size;\n",
        b"    utl01_mic_pending_t mic_pending;\n",
        "single pending microphone state",
    )
    source = replace_once(
        source,
        b"    uint32_t mic_generation;\n",
        b"    uint32_t mic_generation;\n    // UTL01_MIC_PENDING_HANDOFF_V5\n",
        "pending handoff marker",
    )
    clears = b"s_uac_device->mic_data_size = 0;"
    if source.count(clears) != 4:
        raise ValueError(f"expected four microphone lifecycle clears, found {source.count(clears)}")
    source = source.replace(clears, b"utl01_mic_pending_clear(&s_uac_device->mic_pending);")

    source = replace_once(
        source,
        b'''        ++s_uac_device->mic_generation;
        utl01_mic_pending_clear(&s_uac_device->mic_pending);
        s_uac_device->mic_active = false;
        UAC_EXIT_CRITICAL();
    }
#endif''',
        b'''        ++s_uac_device->mic_generation;
        utl01_mic_pending_clear(&s_uac_device->mic_pending);
        s_uac_device->mic_active = false;
        UAC_EXIT_CRITICAL();
        // Wake a producer waiting on the old lease so it observes cancellation.
        xTaskNotifyGive(s_uac_device->mic_task_handle);
    }
#endif''',
        "microphone cancellation notification",
    )

    source = replace_once(
        source,
        b'''    s_uac_device->spk_data_size = tud_audio_n_read(func_id, s_uac_device->spk_buf, bytes_require);
    xTaskNotifyGive(s_uac_device->spk_task_handle);
    return true;''',
        b'''    s_uac_device->spk_data_size = tud_audio_n_read(func_id, s_uac_device->spk_buf, bytes_require);
    BaseType_t higher_priority_task_woken = pdFALSE;
    vTaskNotifyGiveFromISR(s_uac_device->spk_task_handle, &higher_priority_task_woken);
    portYIELD_FROM_ISR(higher_priority_task_woken);
    return true;''',
        "speaker ISR notification",
    )
    tx_pattern = re.compile(rb"(?ms)^bool tud_audio_tx_done_isr\(.*?^}\n\n#if SPEAK_CHANNEL_NUM")
    tx_replacement = b'''bool tud_audio_tx_done_isr(uint8_t rhport, uint16_t n_bytes_sent, uint8_t func_id, uint8_t ep_in, uint8_t cur_alt_setting)
{
    (void)rhport;
    (void)n_bytes_sent;
    (void)ep_in;
    (void)cur_alt_setting;

    tu_fifo_t *sw_in_fifo = tud_audio_n_get_ep_in_ff(func_id);
    if (sw_in_fifo == NULL) {
        return true;
    }
    uint16_t fifo_remained = tu_fifo_remaining(sw_in_fifo);
    const size_t frame_bytes = CFG_TUD_AUDIO_FUNC_1_FORMAT_1_FRAME_SZ_TX;
    bool notify_mic_task = false;
    BaseType_t higher_priority_task_woken = pdFALSE;

    portENTER_CRITICAL_ISR(&s_mux);
    if (s_uac_device->mic_active && !s_uac_device->mic_pending.faulted) {
        size_t bytes_pending = utl01_mic_pending_remaining(&s_uac_device->mic_pending);
        if (bytes_pending > 0 && bytes_pending <= UINT16_MAX && fifo_remained >= bytes_pending) {
            uint8_t *pending_data = s_uac_device->mic_buf_read + s_uac_device->mic_pending.offset_bytes;
            uint16_t bytes_written = tud_audio_n_write(func_id, pending_data, (uint16_t)bytes_pending);
            utl01_mic_write_result_t result = utl01_mic_pending_commit(
                &s_uac_device->mic_pending, bytes_written, frame_bytes);
            notify_mic_task = result == UTL01_MIC_WRITE_COMPLETE || result == UTL01_MIC_WRITE_FAULT;
        }
    }
    portEXIT_CRITICAL_ISR(&s_mux);

    if (notify_mic_task) {
        vTaskNotifyGiveFromISR(s_uac_device->mic_task_handle, &higher_priority_task_woken);
        portYIELD_FROM_ISR(higher_priority_task_woken);
    }
    return true;
}

#if SPEAK_CHANNEL_NUM'''
    source, count = tx_pattern.subn(tx_replacement, source)
    if count != 1:
        raise ValueError(f"expected one microphone FIFO callback to replace, found {count}")

    task_pattern = re.compile(rb"(?ms)^static void usb_mic_task\(void \*pvParam\)\n\{.*?^\}\n#endif")
    task_replacement = b'''static void usb_mic_task(void *pvParam)
{
    (void)pvParam;
    TickType_t xLastWakeTime = xTaskGetTickCount();
    uint32_t reported_fault_generation = UINT32_MAX;
    while (1) {
        uint32_t generation;
        bool can_produce;
        bool pending_fault;
        size_t bytes_require;
        uint8_t *write_buf;
        UAC_ENTER_CRITICAL();
        generation = s_uac_device->mic_generation;
        pending_fault = s_uac_device->mic_pending.faulted;
        can_produce = utl01_mic_pending_can_produce(
            &s_uac_device->mic_pending, s_uac_device->mic_active);
        bytes_require = MIC_INTERVAL_MS * s_uac_device->mic_bytes_per_ms;
        write_buf = s_uac_device->mic_buf_write;
        UAC_EXIT_CRITICAL();

        if (!can_produce) {
            if (pending_fault && reported_fault_generation != generation) {
                ESP_LOGE(TAG, "Microphone block handoff fault; stream held until interface restart");
                reported_fault_generation = generation;
            }
            // The FIFO consumer or SET_INTERFACE transition wakes this bounded producer.
            ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
            xLastWakeTime = xTaskGetTickCount();
            continue;
        }

        if (s_uac_device->user_cfg.input_cb) {
            size_t bytes_read = 0;
            esp_err_t ret = s_uac_device->user_cfg.input_cb(
                write_buf, bytes_require, &bytes_read, generation, s_uac_device->user_cfg.cb_ctx);
            if (ret != ESP_OK) {
                ESP_LOGE(TAG, "Failed to read data from mic");
                xLastWakeTime = xTaskGetTickCount();
                vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(MIC_INTERVAL_MS));
                continue;
            }

            bool current_generation;
            bool publish_fault = false;
            UAC_ENTER_CRITICAL();
            current_generation = s_uac_device->mic_active &&
                                 s_uac_device->mic_generation == generation &&
                                 !s_uac_device->mic_pending.faulted;
            if (current_generation && bytes_read > 0) {
                publish_fault = !utl01_mic_pending_publish(
                    &s_uac_device->mic_pending, bytes_read,
                    bytes_require, CFG_TUD_AUDIO_FUNC_1_FORMAT_1_FRAME_SZ_TX);
                if (!publish_fault) {
                    uint8_t *tmp_buf = s_uac_device->mic_buf_write;
                    s_uac_device->mic_buf_write = s_uac_device->mic_buf_read;
                    s_uac_device->mic_buf_read = tmp_buf;
                }
            }
            UAC_EXIT_CRITICAL();
            if (publish_fault) {
                xLastWakeTime = xTaskGetTickCount();
                continue;
            }
            if (!current_generation) {
                // A stop/restart happened while input_cb ran; never publish that stale block.
                xLastWakeTime = xTaskGetTickCount();
                continue;
            }
        }
        vTaskDelayUntil(&xLastWakeTime, pdMS_TO_TICKS(MIC_INTERVAL_MS));
    }
}
#endif'''
    source, count = task_pattern.subn(task_replacement, source)
    if count != 1:
        raise ValueError(f"expected one microphone producer task to replace, found {count}")
    return source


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
    already = source_hash == PATCHED_SOURCE_SHA256 and header_hash == PATCHED_HEADER_SHA256
    if already:
        pass
    elif source_hash == V4_SOURCE_SHA256 and header_hash == V4_HEADER_SHA256:
        source = transform_pending_handoff(source)
    elif source_hash == PRISTINE_SHA256["usb_device_uac.c"] and header_hash == PRISTINE_SHA256["include/usb_device_uac.h"]:
        source, header = transform_pristine(source, header)
        source = transform_pending_handoff(source)
    else:
        if (MARKER_V4 in source or MARKER_V4 in header or MARKER_V5 in source or MARKER_V5 in header
                or b"UTL01_LIFECYCLE_HOOK_V1" in source or b"UTL01_LIFECYCLE_HOOK_V1" in header):
            raise ValueError("partial or unexpected lifecycle overlay detected; restore pinned component before rebuilding")
        raise ValueError("pinned component source/header hashes do not match pristine V1 or verified V4 overlay")

    if PATCHED_SOURCE_SHA256 and digest(source) != PATCHED_SOURCE_SHA256:
        raise ValueError(f"transformed UAC source hash changed: {digest(source)}")
    if PATCHED_HEADER_SHA256 and digest(header) != PATCHED_HEADER_SHA256:
        raise ValueError(f"transformed UAC header hash changed: {digest(header)}")

    helper_source = (Path(__file__).resolve().parents[2] /
                     "specimens/utilities/UTL-01-sequence-signal/firmware/main/utl01_mic_pending.h").read_bytes()
    if PENDING_HELPER_SHA256 and digest(helper_source) != PENDING_HELPER_SHA256:
        raise ValueError(f"microphone pending helper hash changed: {digest(helper_source)}")
    helper_path = component / "utl01_mic_pending.h"
    helper_path.write_bytes(helper_source)
    if PENDING_HELPER_SHA256 and digest(helper_path.read_bytes()) != PENDING_HELPER_SHA256:
        raise ValueError("generated microphone pending helper does not match the checked-in source")
    if not already:
        source_path.write_bytes(source)
        header_path.write_bytes(header)
    return {
        "schema": "utl01-uac-mic-pending-overlay-5",
        "verdict": "PASS",
        "component_version": EXPECTED_COMPONENT_VERSION,
        "component_repository_commit": EXPECTED_COMPONENT_COMMIT,
        "already_applied": already,
        "source_sha256": digest(source),
        "header_sha256": digest(header),
        "pending_helper_sha256": digest(helper_source),
        "overlay": "single pending microphone block is never overwritten under FIFO backpressure; aligned partial FIFO writes resume at the unwritten suffix; capture and playback callbacks use ISR-safe notification; producer resumes only after exact block commit or interface lifecycle notification; stale stream generations remain rejected",
    }


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component-dir", type=Path, default=root / "specimens/utilities/UTL-01-sequence-signal/firmware/managed_components/espressif__usb_device_uac")
    args = parser.parse_args()
    print(json.dumps(apply(args.component_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
