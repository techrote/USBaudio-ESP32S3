#!/usr/bin/env python3
"""Make usb_device_uac 1.3.2 stream handoff bounded and lifecycle-safe for TRN-01."""

from __future__ import annotations

import sys
from pathlib import Path


def replace_once(text: str, before: str, after: str, label: str) -> str:
    count = text.count(before)
    if count != 1:
        raise RuntimeError(f"expected one {label} anchor; found {count}")
    return text.replace(before, after, 1)


def replace_function(text: str, signature: str, next_signature: str, replacement: str) -> str:
    start = text.find(signature)
    if start < 0 or text.find(signature, start + 1) >= 0:
        raise RuntimeError(f"expected one function signature: {signature}")
    end = text.find(next_signature, start)
    if end < 0:
        raise RuntimeError(f"could not find end of function {signature}")
    return text[:start] + replacement + "\n\n" + text[end:]


def compact_staging_and_fix_restart_units(source: str) -> tuple[str, bool]:
    """Bound component scratch arrays to callback maxima and convert ms to us."""
    changes = (
        (
            "uint8_t mic_buf1[CFG_TUD_AUDIO_FUNC_1_EP_IN_SW_BUF_SZ];",
            "uint8_t mic_buf1[TOP01_UAC_MIC_STAGE_BYTES];",
            "capture staging buffer 1",
        ),
        (
            "uint8_t mic_buf2[CFG_TUD_AUDIO_FUNC_1_EP_IN_SW_BUF_SZ];",
            "uint8_t mic_buf2[TOP01_UAC_MIC_STAGE_BYTES];",
            "capture staging buffer 2",
        ),
        (
            "uint8_t spk_buf[CFG_TUD_AUDIO_FUNC_1_EP_OUT_SW_BUF_SZ];",
            "uint8_t spk_buf[TOP01_UAC_SPK_STAGE_BYTES];",
            "playback staging buffer",
        ),
    )
    changed = False
    for old, new, label in changes:
        if old in source:
            source = replace_once(source, old, new, label)
            changed = True
        elif new not in source:
            raise RuntimeError(f"could not find old or corrected {label}")
    corrected_threshold = "> 1000LL * CONFIG_UAC_SPK_NEW_PLAY_INTERVAL"
    if corrected_threshold not in source:
        old_thresholds = (
            "> 100 * CONFIG_UAC_SPK_NEW_PLAY_INTERVAL",
            "> 1000 * CONFIG_UAC_SPK_NEW_PLAY_INTERVAL",
        )
        old_threshold = next((item for item in old_thresholds if item in source), None)
        if old_threshold is None:
            raise RuntimeError("could not find old or corrected playback restart interval unit conversion")
        source = replace_once(source, old_threshold, corrected_threshold, "playback restart interval unit conversion")
        changed = True
    return source, changed


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: apply_uac_buffer_safety_patch.py <usb_device_uac component directory>", file=sys.stderr)
        return 2

    component = Path(sys.argv[1]).resolve()
    manifest = component / "idf_component.yml"
    source_path = component / "usb_device_uac.c"
    for path in (manifest, source_path):
        if not path.is_file():
            raise FileNotFoundError(path)
    if "version: 1.3.2" not in manifest.read_text(encoding="utf-8"):
        raise RuntimeError("TRN-01 buffer safety patch is qualified only for usb_device_uac 1.3.2")

    source = source_path.read_text(encoding="utf-8")
    marker = "TRN01_DIRECT_PLAYBACK_CALLBACK"
    if marker in source:
        source, changed = compact_staging_and_fix_restart_units(source)
        if changed:
            source_path.write_text(source, encoding="utf-8", newline="\n")
        print("usb_device_uac 1.3.2 TRN-01 bounded handoff patch already applied" +
              ("; compact staging and timer units updated" if changed else "; sizing and timer units verified"))
        return 0
    if "stream_state_cb" not in source or "uac_device_set_bus_state" not in source:
        raise RuntimeError("apply the TRN-01 alternate-setting and bus lifecycle patches first")

    source = replace_once(
        source,
        "    int spk_data_size;                                           // Speaker data size received in the last frame\n"
        "    int mic_data_size;",
        "    int mic_data_size;\n"
        "    uint32_t mic_generation;",
        "component audio handoff state",
    )
    source = replace_once(
        source,
        "    TaskHandle_t mic_task_handle;\n"
        "    TaskHandle_t spk_task_handle;",
        "    TaskHandle_t mic_task_handle;",
        "speaker worker handle removal",
    )
    source = replace_once(
        source,
        "    volatile bool mic_active;",
        "    volatile bool mic_active;\n"
        "    bool spk_new_play;\n"
        "    int64_t spk_last_time;",
        "playback priming state",
    )

    close_function = '''bool tud_audio_set_itf_close_EP_cb(uint8_t rhport, tusb_control_request_t const *p_request)
{
    (void)rhport;

    uint8_t const itf = tu_u16_low(tu_le16toh(p_request->wIndex));
    uint8_t const alt = tu_u16_low(tu_le16toh(p_request->wValue));
    bool playback_closed = false;
    bool capture_closed = false;

    UAC_ENTER_CRITICAL();
#if SPEAK_CHANNEL_NUM
    if (s_uac_device->spk_itf_num == itf && alt == 0) {
        s_uac_device->spk_active = false;
        s_uac_device->spk_alt_setting = 0;
        s_uac_device->spk_new_play = true;
        s_uac_device->spk_last_time = 0;
        playback_closed = true;
    }
#endif
#if MIC_CHANNEL_NUM
    if (s_uac_device->mic_itf_num == itf && alt == 0) {
        s_uac_device->mic_data_size = 0;
        s_uac_device->mic_active = false;
        s_uac_device->mic_alt_setting = 0;
        s_uac_device->mic_generation++;
        capture_closed = true;
    }
#endif
    UAC_EXIT_CRITICAL();

    if (playback_closed) {
        tud_audio_n_clear_ep_out_ff(0);
        if (s_uac_device->user_cfg.stream_state_cb) {
            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_PLAYBACK, false, 0, s_uac_device->user_cfg.cb_ctx);
        }
    }
    if (capture_closed && s_uac_device->user_cfg.stream_state_cb) {
        s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_CAPTURE, false, 0, s_uac_device->user_cfg.cb_ctx);
    }
    return true;
}'''
    source = replace_function(
        source,
        "bool tud_audio_set_itf_close_EP_cb(",
        "bool tud_audio_set_itf_cb(",
        close_function,
    )

    set_interface = '''bool tud_audio_set_itf_cb(uint8_t rhport, tusb_control_request_t const *p_request)
{
    (void)rhport;
    uint8_t const itf = tu_u16_low(tu_le16toh(p_request->wIndex));
    uint8_t const alt = tu_u16_low(tu_le16toh(p_request->wValue));
    bool playback_active = false;
    bool capture_active = false;

    TU_LOG2("Set interface %d alt %d\\r\\n", itf, alt);

#if SPEAK_CHANNEL_NUM
    if (s_uac_device->spk_itf_num == itf && alt != 0) {
        UAC_ENTER_CRITICAL();
        s_uac_device->spk_resolution = spk_resolutions_per_format[alt - 1];
        s_uac_device->spk_alt_setting = alt;
        s_uac_device->spk_active = s_uac_device->bus_mounted && !s_uac_device->bus_suspended;
        s_uac_device->spk_bytes_per_ms = s_uac_device->current_sample_rate / 1000 * SPEAK_CHANNEL_NUM * CFG_TUD_AUDIO_FUNC_1_FORMAT_1_N_BYTES_PER_SAMPLE_RX;
        s_uac_device->spk_new_play = true;
        s_uac_device->spk_last_time = 0;
        playback_active = s_uac_device->spk_active;
        UAC_EXIT_CRITICAL();
        tud_audio_n_clear_ep_out_ff(0);
        if (s_uac_device->user_cfg.stream_state_cb) {
            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_PLAYBACK, playback_active, alt, s_uac_device->user_cfg.cb_ctx);
        }
        TU_LOG1("Speaker interface %d-%d opened", itf, alt);
        printf("Speaker interface %d-%d opened\\n", itf, alt);
    }
#endif

#if MIC_CHANNEL_NUM
    if (s_uac_device->mic_itf_num == itf && alt != 0) {
        UAC_ENTER_CRITICAL();
        s_uac_device->mic_resolution = mic_resolutions_per_format[alt - 1];
        s_uac_device->mic_alt_setting = alt;
        s_uac_device->mic_active = s_uac_device->bus_mounted && !s_uac_device->bus_suspended;
        s_uac_device->mic_bytes_per_ms = s_uac_device->current_sample_rate / 1000 * MIC_CHANNEL_NUM * CFG_TUD_AUDIO_FUNC_1_FORMAT_1_N_BYTES_PER_SAMPLE_TX;
        s_uac_device->mic_generation++;
        s_uac_device->mic_data_size = 0;
        capture_active = s_uac_device->mic_active;
        UAC_EXIT_CRITICAL();
        if (s_uac_device->user_cfg.stream_state_cb) {
            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_CAPTURE, capture_active, alt, s_uac_device->user_cfg.cb_ctx);
        }
        // Prime the component flow-control FIFO before the producer task publishes its first block.
        tu_fifo_t *in_ff = tud_audio_get_ep_in_ff();
        if (in_ff != NULL) {
            static const uint8_t zeros[64] = {0};
            uint16_t want = tu_fifo_depth(in_ff) / 2;
            while (want > 0) {
                uint16_t chunk = (want > sizeof(zeros)) ? (uint16_t)sizeof(zeros) : want;
                if (tud_audio_write(zeros, chunk) != chunk) {
                    break;
                }
                want -= chunk;
            }
        }
        xTaskNotifyGive(s_uac_device->mic_task_handle);
        TU_LOG1("Microphone interface %d-%d opened", itf, alt);
        printf("Microphone interface %d-%d opened\\n", itf, alt);
    }
#endif

    return true;
}'''
    source = replace_function(
        source,
        "bool tud_audio_set_itf_cb(",
        "void uac_device_set_bus_state(",
        set_interface,
    )

    bus_state = '''void uac_device_set_bus_state(bool mounted, bool suspended)
{
    if (s_uac_device == NULL) {
        return;
    }
    const bool effective_suspended = mounted && suspended;
    bool playback_changed;
    bool capture_changed;
    bool playback_active;
    bool capture_active;
    bool clear_playback_fifo;
    uint8_t playback_alt;
    uint8_t capture_alt;
    UAC_ENTER_CRITICAL();
    const bool bus_changed = s_uac_device->bus_mounted != mounted ||
                             s_uac_device->bus_suspended != effective_suspended;
    s_uac_device->bus_mounted = mounted;
    s_uac_device->bus_suspended = effective_suspended;
    if (!mounted) {
        s_uac_device->spk_alt_setting = 0;
        s_uac_device->mic_alt_setting = 0;
    }
    playback_alt = s_uac_device->spk_alt_setting;
    capture_alt = s_uac_device->mic_alt_setting;
    playback_active = mounted && !effective_suspended && playback_alt != 0;
    capture_active = mounted && !effective_suspended && capture_alt != 0;
    playback_changed = s_uac_device->spk_active != playback_active;
    capture_changed = s_uac_device->mic_active != capture_active;
    s_uac_device->spk_active = playback_active;
    s_uac_device->mic_active = capture_active;
    clear_playback_fifo = !playback_active && (bus_changed || playback_changed);
    if (bus_changed || capture_changed) {
        s_uac_device->mic_generation++;
        if (!capture_active) {
            s_uac_device->mic_data_size = 0;
        }
    }
    if (bus_changed || playback_changed) {
        s_uac_device->spk_new_play = true;
        s_uac_device->spk_last_time = 0;
    }
    UAC_EXIT_CRITICAL();

    if (clear_playback_fifo) {
        tud_audio_n_clear_ep_out_ff(0);
    }
    if (playback_changed && s_uac_device->user_cfg.stream_state_cb) {
        s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_PLAYBACK, playback_active,
                                               playback_active ? playback_alt : 0, s_uac_device->user_cfg.cb_ctx);
    }
    if (capture_changed && s_uac_device->user_cfg.stream_state_cb) {
        s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_CAPTURE, capture_active,
                                               capture_active ? capture_alt : 0, s_uac_device->user_cfg.cb_ctx);
    }
    if (capture_changed) {
        xTaskNotifyGive(s_uac_device->mic_task_handle);
    }
}'''
    source = replace_function(
        source,
        "void uac_device_set_bus_state(",
        "bool tud_audio_rx_done_isr(",
        bus_state,
    )

    rx_callback = '''bool tud_audio_rx_done_isr(uint8_t rhport, uint16_t n_bytes_received, uint8_t func_id, uint8_t ep_out, uint8_t cur_alt_setting)
{
    (void)rhport;
    (void)n_bytes_received;
    (void)ep_out;
    (void)cur_alt_setting;

    bool active;
    size_t bytes_per_ms;
    UAC_ENTER_CRITICAL();
    active = s_uac_device->spk_active;
    bytes_per_ms = s_uac_device->spk_bytes_per_ms;
    UAC_EXIT_CRITICAL();
    if (!active || bytes_per_ms == 0) {
        return true;
    }

    const int64_t now = esp_timer_get_time();
    if (now - s_uac_device->spk_last_time > 1000LL * CONFIG_UAC_SPK_NEW_PLAY_INTERVAL) {
        s_uac_device->spk_new_play = true;
        tud_audio_n_clear_ep_out_ff(func_id);
    }
    s_uac_device->spk_last_time = now;

    int bytes_available = tud_audio_n_available(func_id);
    size_t bytes_required = bytes_per_ms;
    if (s_uac_device->spk_new_play) {
        // Prime from a bounded half-interval before delivering playback to the application.
        bytes_required = SPK_INTERVAL_MS * bytes_per_ms / 2;
        if ((size_t)bytes_available < bytes_required) {
            return true;
        }
        s_uac_device->spk_new_play = false;
    }

    const size_t bytes_read = tud_audio_n_read(func_id, s_uac_device->spk_buf, bytes_required);
    if (bytes_read > 0 && s_uac_device->user_cfg.output_cb != NULL) {
        // TRN01_DIRECT_PLAYBACK_CALLBACK: bounded sink runs synchronously in TinyUSB task context.
        // This removes the component's single-slot staging race with a separately scheduled worker.
        const esp_err_t result = s_uac_device->user_cfg.output_cb(s_uac_device->spk_buf, bytes_read,
                                                                  s_uac_device->user_cfg.cb_ctx);
        if (result != ESP_OK) {
            ESP_LOGW(TAG, "Playback sink callback returned %s", esp_err_to_name(result));
        }
    }
    return true;
}'''
    source = replace_function(
        source,
        "bool tud_audio_rx_done_isr(",
        "bool tud_audio_tx_done_isr(",
        rx_callback,
    )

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
    uint16_t fifo_remaining = tu_fifo_remaining(sw_in_fifo);
    if (fifo_remaining < bytes_required) {
        return true;
    }

    // The producer publishes at most one complete block. Lifecycle changes and this consumer
    // serialize data_size under the same lock; an in-flight producer validates its generation.
    UAC_ENTER_CRITICAL();
    if (s_uac_device->mic_active && s_uac_device->mic_data_size > 0) {
        const uint16_t bytes_to_write = (uint16_t)s_uac_device->mic_data_size;
        const uint16_t written = tud_audio_n_write(func_id, s_uac_device->mic_buf_read, bytes_to_write);
        if (written == bytes_to_write) {
            s_uac_device->mic_data_size = 0;
        }
    }
    UAC_EXIT_CRITICAL();
    return true;
}'''
    source = replace_function(
        source,
        "bool tud_audio_tx_done_isr(",
        "#if SPEAK_CHANNEL_NUM\nstatic void usb_spk_task(",
        tx_callback,
    )

    source = replace_function(
        source,
        "#if SPEAK_CHANNEL_NUM\nstatic void usb_spk_task(",
        "#if MIC_CHANNEL_NUM\nstatic void usb_mic_task(",
        "",
    )

    mic_task = '''#if MIC_CHANNEL_NUM
static void usb_mic_task(void *pvParam)
{
    (void)pvParam;
    TickType_t last_wake_time = xTaskGetTickCount();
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
            last_wake_time = xTaskGetTickCount();
            continue;
        }

        // Never overwrite an unconsumed capture block. The host-facing endpoint may be
        // temporarily backpressured; in that case this producer waits for its next interval.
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
                }
                UAC_EXIT_CRITICAL();
            }
        }

        vTaskDelayUntil(&last_wake_time, pdMS_TO_TICKS(MIC_INTERVAL_MS));
    }
}
#endif'''
    source = replace_function(
        source,
        "#if MIC_CHANNEL_NUM\nstatic void usb_mic_task(",
        "esp_err_t uac_device_init(",
        mic_task,
    )

    source = replace_once(
        source,
        "#if SPEAK_CHANNEL_NUM\n"
        "    ret_val = xTaskCreatePinnedToCore(usb_spk_task, \"usb_spk_task\", 4096, NULL, CONFIG_UAC_SPK_TASK_PRIORITY,\n"
        "                                      &s_uac_device->spk_task_handle, CONFIG_UAC_SPK_TASK_CORE == -1 ? tskNO_AFFINITY : CONFIG_UAC_SPK_TASK_CORE);\n"
        "    ESP_RETURN_ON_FALSE(ret_val == pdPASS, ESP_FAIL, TAG, \"Failed to create usb_spk task\");\n"
        "#endif\n\n",
        "",
        "speaker worker task removal",
    )

    source, _ = compact_staging_and_fix_restart_units(source)
    source_path.write_text(source, encoding="utf-8", newline="\n")
    print("applied TRN-01 bounded handoff and lifecycle-safe buffer patch to usb_device_uac 1.3.2")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"component buffer safety patch failed: {error}", file=sys.stderr)
        raise SystemExit(1)
