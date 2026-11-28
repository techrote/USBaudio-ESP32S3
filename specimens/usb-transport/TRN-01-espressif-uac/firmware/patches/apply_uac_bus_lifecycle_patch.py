#!/usr/bin/env python3
"""Add explicit UAC task gating for mount, suspend, resume, and disconnect."""

from __future__ import annotations

import sys
from pathlib import Path


def replace_once(text: str, before: str, after: str, label: str) -> str:
    count = text.count(before)
    if count != 1:
        raise RuntimeError(f"expected one {label} anchor; found {count}")
    return text.replace(before, after, 1)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: apply_uac_bus_lifecycle_patch.py <usb_device_uac component directory>", file=sys.stderr)
        return 2

    component = Path(sys.argv[1]).resolve()
    manifest = component / "idf_component.yml"
    header_path = component / "include" / "usb_device_uac.h"
    source_path = component / "usb_device_uac.c"
    for path in (manifest, header_path, source_path):
        if not path.is_file():
            raise FileNotFoundError(path)
    if "version: 1.3.2" not in manifest.read_text(encoding="utf-8"):
        raise RuntimeError("TRN-01 bus lifecycle patch is qualified only for usb_device_uac 1.3.2")

    header = header_path.read_text(encoding="utf-8")
    source = source_path.read_text(encoding="utf-8")
    header_done = "uac_device_set_bus_state" in header
    source_done = "uac_device_set_bus_state" in source
    if header_done and source_done:
        print("usb_device_uac 1.3.2 bus lifecycle patch already applied")
        return 0
    if header_done != source_done:
        raise RuntimeError("component contains a partial bus lifecycle patch; refusing to modify it")

    header = replace_once(
        header,
        "esp_err_t uac_device_init(uac_device_config_t *config);",
        "esp_err_t uac_device_init(uac_device_config_t *config);\n\n"
        "/** Gate component stream tasks on USB mount/suspend/disconnect lifecycle. */\n"
        "void uac_device_set_bus_state(bool mounted, bool suspended);",
        "bus lifecycle API declaration",
    )
    source = replace_once(
        source,
        "    bool spk_active;\n    bool mic_active;",
        "    uint8_t spk_alt_setting;\n"
        "    uint8_t mic_alt_setting;\n"
        "    bool bus_mounted;\n"
        "    bool bus_suspended;\n"
        "    volatile bool spk_active;\n"
        "    volatile bool mic_active;",
        "component lifecycle state",
    )
    source = replace_once(
        source,
        "        s_uac_device->spk_active = false;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {",
        "        s_uac_device->spk_active = false;\n"
        "        s_uac_device->spk_alt_setting = 0;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {",
        "playback alternate reset",
    )
    source = replace_once(
        source,
        "        s_uac_device->mic_active = false;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {",
        "        s_uac_device->mic_active = false;\n"
        "        s_uac_device->mic_alt_setting = 0;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {",
        "capture alternate reset",
    )
    source = replace_once(
        source,
        "        s_uac_device->spk_active = true;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {\n"
        "            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_PLAYBACK, true, alt, s_uac_device->user_cfg.cb_ctx);\n"
        "        }",
        "        s_uac_device->spk_alt_setting = alt;\n"
        "        s_uac_device->spk_active = s_uac_device->bus_mounted && !s_uac_device->bus_suspended;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {\n"
        "            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_PLAYBACK, s_uac_device->spk_active, alt, s_uac_device->user_cfg.cb_ctx);\n"
        "        }",
        "playback alternate activation",
    )
    source = replace_once(
        source,
        "        s_uac_device->mic_active = true;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {\n"
        "            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_CAPTURE, true, alt, s_uac_device->user_cfg.cb_ctx);\n"
        "        }",
        "        s_uac_device->mic_alt_setting = alt;\n"
        "        s_uac_device->mic_active = s_uac_device->bus_mounted && !s_uac_device->bus_suspended;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {\n"
        "            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_CAPTURE, s_uac_device->mic_active, alt, s_uac_device->user_cfg.cb_ctx);\n"
        "        }",
        "capture alternate activation",
    )
    source = replace_once(
        source,
        "bool tud_audio_rx_done_isr(uint8_t rhport, uint16_t n_bytes_received, uint8_t func_id, uint8_t ep_out, uint8_t cur_alt_setting)",
        "void uac_device_set_bus_state(bool mounted, bool suspended)\n"
        "{\n"
        "    if (s_uac_device == NULL) {\n"
        "        return;\n"
        "    }\n"
        "    const bool effective_suspended = mounted && suspended;\n"
        "    bool playback_changed;\n"
        "    bool capture_changed;\n"
        "    bool playback_active;\n"
        "    bool capture_active;\n"
        "    uint8_t playback_alt;\n"
        "    uint8_t capture_alt;\n"
        "    UAC_ENTER_CRITICAL();\n"
        "    s_uac_device->bus_mounted = mounted;\n"
        "    s_uac_device->bus_suspended = effective_suspended;\n"
        "    if (!mounted) {\n"
        "        s_uac_device->spk_alt_setting = 0;\n"
        "        s_uac_device->mic_alt_setting = 0;\n"
        "    }\n"
        "    playback_alt = s_uac_device->spk_alt_setting;\n"
        "    capture_alt = s_uac_device->mic_alt_setting;\n"
        "    playback_active = mounted && !effective_suspended && playback_alt != 0;\n"
        "    capture_active = mounted && !effective_suspended && capture_alt != 0;\n"
        "    playback_changed = s_uac_device->spk_active != playback_active;\n"
        "    capture_changed = s_uac_device->mic_active != capture_active;\n"
        "    s_uac_device->spk_active = playback_active;\n"
        "    s_uac_device->mic_active = capture_active;\n"
        "    if (!playback_active) {\n"
        "        s_uac_device->spk_data_size = 0;\n"
        "    }\n"
        "    if (!capture_active) {\n"
        "        s_uac_device->mic_data_size = 0;\n"
        "    }\n"
        "    UAC_EXIT_CRITICAL();\n"
        "    if (playback_changed && s_uac_device->user_cfg.stream_state_cb) {\n"
        "        s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_PLAYBACK, playback_active, playback_active ? playback_alt : 0, s_uac_device->user_cfg.cb_ctx);\n"
        "    }\n"
        "    if (capture_changed && s_uac_device->user_cfg.stream_state_cb) {\n"
        "        s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_CAPTURE, capture_active, capture_active ? capture_alt : 0, s_uac_device->user_cfg.cb_ctx);\n"
        "    }\n"
        "    if (playback_changed && playback_active) {\n"
        "        xTaskNotifyGive(s_uac_device->spk_task_handle);\n"
        "    }\n"
        "    if (capture_changed && capture_active) {\n"
        "        xTaskNotifyGive(s_uac_device->mic_task_handle);\n"
        "    }\n"
        "}\n\n"
        "bool tud_audio_rx_done_isr(uint8_t rhport, uint16_t n_bytes_received, uint8_t func_id, uint8_t ep_out, uint8_t cur_alt_setting)",
        "bus lifecycle state implementation",
    )

    header_path.write_text(header, encoding="utf-8", newline="\n")
    source_path.write_text(source, encoding="utf-8", newline="\n")
    print("applied TRN-01 mount/suspend/resume/disconnect gating patch to usb_device_uac 1.3.2")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"component bus lifecycle patch failed: {error}", file=sys.stderr)
        raise SystemExit(1)
