#!/usr/bin/env python3
"""Pace the UAC capture producer from consumed USB IN data, not an RTOS timer."""

from __future__ import annotations

import sys
from pathlib import Path


def replace_function(text: str, signature: str, next_signature: str, replacement: str) -> str:
    start = text.find(signature)
    if start < 0 or text.find(signature, start + 1) >= 0:
        raise RuntimeError(f"expected one function signature: {signature}")
    end = text.find(next_signature, start)
    if end < 0:
        raise RuntimeError(f"could not find end of function {signature}")
    return text[:start] + replacement + "\n\n" + text[end:]


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: apply_uac_capture_pacing_patch.py <usb_device_uac component directory>", file=sys.stderr)
        return 2

    component = Path(sys.argv[1]).resolve()
    manifest = component / "idf_component.yml"
    source_path = component / "usb_device_uac.c"
    if not manifest.is_file() or not source_path.is_file():
        raise FileNotFoundError("usb_device_uac manifest or source file is missing")
    if "version: 1.3.2" not in manifest.read_text(encoding="utf-8"):
        raise RuntimeError("TRN-01 capture pacing patch is qualified only for usb_device_uac 1.3.2")

    source = source_path.read_text(encoding="utf-8")
    marker = "TRN01_USB_EVENT_PACED_CAPTURE"
    if marker in source:
        if source.count(marker) != 1:
            raise RuntimeError("component has a partial TRN-01 USB-paced capture patch")
        print("usb_device_uac 1.3.2 TRN-01 USB-paced capture patch already applied")
        return 0
    required = ("TRN01_DIRECT_PLAYBACK_CALLBACK", "stream_state_cb", "uac_device_set_bus_state")
    if any(token not in source for token in required):
        raise RuntimeError("apply the TRN-01 lifecycle and bounded-buffer patches before capture pacing")

    tx_callback = '''bool tud_audio_tx_done_isr(uint8_t rhport, uint16_t n_bytes_sent, uint8_t func_id, uint8_t ep_in, uint8_t cur_alt_setting)
{
    (void)rhport;
    (void)n_bytes_sent;
    (void)ep_in;
    (void)cur_alt_setting;

    size_t bytes_required;
    bool active;
    UAC_ENTER_CRITICAL();
    active = s_uac_device->mic_active;
    bytes_required = MIC_INTERVAL_MS * s_uac_device->mic_bytes_per_ms;
    UAC_EXIT_CRITICAL();
    if (!active || bytes_required == 0) {
        return true;
    }

    tu_fifo_t *sw_in_fifo = tud_audio_n_get_ep_in_ff(func_id);
    if (tu_fifo_remaining(sw_in_fifo) < bytes_required) {
        return true;
    }

    // TRN01_USB_EVENT_PACED_CAPTURE: publish a new block only after USB has drained
    // enough endpoint FIFO space. Waking the producer here keeps its source reads
    // phase-locked to successfully queued IN audio instead of a tick-scheduled timer.
    bool block_consumed = false;
    UAC_ENTER_CRITICAL();
    if (s_uac_device->mic_active && s_uac_device->mic_data_size > 0) {
        const uint16_t bytes_to_write = (uint16_t)s_uac_device->mic_data_size;
        const uint16_t written = tud_audio_n_write(func_id, s_uac_device->mic_buf_read, bytes_to_write);
        if (written == bytes_to_write) {
            s_uac_device->mic_data_size = 0;
            block_consumed = true;
        }
    }
    UAC_EXIT_CRITICAL();
    if (block_consumed && s_uac_device->mic_task_handle != NULL) {
        xTaskNotifyGive(s_uac_device->mic_task_handle);
    }
    return true;
}'''
    source = replace_function(
        source,
        "bool tud_audio_tx_done_isr(",
        "#if MIC_CHANNEL_NUM\nstatic void usb_mic_task(",
        tx_callback,
    )

    mic_task = '''#if MIC_CHANNEL_NUM
static void usb_mic_task(void *pvParam)
{
    (void)pvParam;
    for (;;) {
        bool active;
        bool slot_free;
        uint32_t generation;
        uint8_t *write_buffer;
        size_t bytes_required;

        UAC_ENTER_CRITICAL();
        active = s_uac_device->mic_active;
        slot_free = s_uac_device->mic_data_size == 0;
        generation = s_uac_device->mic_generation;
        write_buffer = s_uac_device->mic_buf_write;
        bytes_required = MIC_INTERVAL_MS * s_uac_device->mic_bytes_per_ms;
        UAC_EXIT_CRITICAL();

        if (!active) {
            ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
            continue;
        }

        bool block_published = false;
        if (slot_free && s_uac_device->user_cfg.input_cb != NULL && bytes_required > 0) {
            size_t bytes_read = 0;
            const esp_err_t result = s_uac_device->user_cfg.input_cb(write_buffer, bytes_required,
                                                                     &bytes_read, s_uac_device->user_cfg.cb_ctx);
            if (result != ESP_OK) {
                ESP_LOGE(TAG, "Failed to read data from capture source: %s", esp_err_to_name(result));
            } else {
                if (bytes_read > bytes_required) {
                    ESP_LOGW(TAG, "Capture source returned %u bytes for a %u-byte buffer",
                             (unsigned)bytes_read, (unsigned)bytes_required);
                    bytes_read = 0;
                }
                UAC_ENTER_CRITICAL();
                if (generation == s_uac_device->mic_generation && s_uac_device->mic_active &&
                    s_uac_device->mic_data_size == 0) {
                    uint8_t *temporary = s_uac_device->mic_buf_write;
                    s_uac_device->mic_buf_write = s_uac_device->mic_buf_read;
                    s_uac_device->mic_buf_read = temporary;
                    s_uac_device->mic_data_size = (int)bytes_read;
                    block_published = bytes_read > 0;
                }
                UAC_EXIT_CRITICAL();
            }
        }

        // A published (or previously pending) block is released by the next USB IN
        // completion that queues it. Retry empty/error callbacks at the configured cadence.
        const bool wait_for_usb = block_published || !slot_free;
        (void)ulTaskNotifyTake(pdTRUE, wait_for_usb ? portMAX_DELAY : pdMS_TO_TICKS(MIC_INTERVAL_MS));
    }
}
#endif'''
    source = replace_function(
        source,
        "#if MIC_CHANNEL_NUM\nstatic void usb_mic_task(",
        "esp_err_t uac_device_init(",
        mic_task,
    )

    source_path.write_text(source, encoding="utf-8", newline="\n")
    print("applied TRN-01 USB-IN-paced capture producer patch to usb_device_uac 1.3.2")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"component capture pacing patch failed: {error}", file=sys.stderr)
        raise SystemExit(1)
