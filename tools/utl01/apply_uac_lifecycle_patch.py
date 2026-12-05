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
PATCHED_SOURCE_SHA256 = "d664e222b5f4b9496f154fd71565cd67da014c297efd9b3e337cc56e71c69a9e"
PATCHED_HEADER_SHA256 = "d80547df3d71c08092cb24b05484da97576ab26c314857346b1c1d53ef45c75e"
MARKER = b"UTL01_LIFECYCLE_HOOK_V3"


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
        old_typedef + b"// UTL01_LIFECYCLE_HOOK_V3: notify before AS activation and pass the mic lease generation.\n"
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
        ++s_uac_device->spk_generation;
        s_uac_device->spk_data_size = 0;
        s_uac_device->spk_active = false;
        UAC_EXIT_CRITICAL();
        TU_LOG2("Speaker interface closed");
    }
''', "speaker close generation")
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
        ++s_uac_device->mic_generation;
        s_uac_device->mic_data_size = 0;
        s_uac_device->mic_active = false;
        UAC_EXIT_CRITICAL();
        TU_LOG2("Microphone interface closed");
    }
''', "microphone close generation")
    source = replace_once(
        source,
        b'    TU_LOG2("Set interface %d alt %d\\r\\n", itf, alt);\n\n#if SPEAK_CHANNEL_NUM',
        b'''    TU_LOG2("Set interface %d alt %d\\r\\n", itf, alt);

    // UTL01_LIFECYCLE_HOOK_V3: invalidate blocks before stream state changes.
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
    already = digest(source) == PATCHED_SOURCE_SHA256 and digest(header) == PATCHED_HEADER_SHA256
    if already:
        source_path.write_bytes(source)
        header_path.write_bytes(header)
    else:
        if MARKER in source or MARKER in header or b"UTL01_LIFECYCLE_HOOK_V1" in source or b"UTL01_LIFECYCLE_HOOK_V1" in header:
            raise ValueError("partial or unexpected lifecycle overlay detected; restore pinned component before rebuilding")
        for relative, data in (("usb_device_uac.c", source), ("include/usb_device_uac.h", header)):
            if digest(data) != PRISTINE_SHA256[relative]:
                raise ValueError(f"pinned component source differs from expected pristine {relative} hash")
        source, header = transform_pristine(source, header)
        if PATCHED_SOURCE_SHA256 and digest(source) != PATCHED_SOURCE_SHA256:
            raise ValueError(f"transformed UAC source hash changed: {digest(source)}")
        if PATCHED_HEADER_SHA256 and digest(header) != PATCHED_HEADER_SHA256:
            raise ValueError(f"transformed UAC header hash changed: {digest(header)}")
        source_path.write_bytes(source)
        header_path.write_bytes(header)
    return {
        "schema": "utl01-uac-lifecycle-overlay-3",
        "verdict": "PASS",
        "component_version": EXPECTED_COMPONENT_VERSION,
        "component_repository_commit": EXPECTED_COMPONENT_COMMIT,
        "already_applied": already,
        "source_sha256": digest(source),
        "header_sha256": digest(header),
        "overlay": "generation invalidation precedes stream activation; microphone lease generation is passed into the app so a stale pre-restart callback cannot consume the new stream reset; stale output is discarded before FIFO publication",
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
