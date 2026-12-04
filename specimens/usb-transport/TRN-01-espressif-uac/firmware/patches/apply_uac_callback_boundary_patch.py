#!/usr/bin/env python3
"""Instrument the pinned UAC mic-task input callback caller boundary."""

from __future__ import annotations

import sys
from pathlib import Path

INCLUDE_ANCHOR = '#include "usb_device_uac.h"'
INCLUDE_BLOCK = '''#include "usb_device_uac.h"
#include "sdkconfig.h"
#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
#include <stdint.h>
#include "esp_cpu.h"
#include "freertos/portmacro.h"
extern uint64_t trn01_callback_boundary_begin(void);
extern void trn01_callback_boundary_record(uint64_t token, uint32_t start_cycles,
                                           uint32_t end_cycles, uint8_t start_core_id,
                                           uint8_t end_core_id, int callback_result);
#endif'''

CALL_ANCHOR = '''            const esp_err_t result = s_uac_device->user_cfg.input_cb(write_buffer, bytes_required,
                                                                     &bytes_read, s_uac_device->user_cfg.cb_ctx);'''
CALL_REPLACEMENT = '''#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
            const uint64_t callback_boundary_token = trn01_callback_boundary_begin();
            const uint8_t callback_boundary_start_core = (uint8_t)xPortGetCoreID();
            const uint32_t callback_boundary_start_cycles = esp_cpu_get_cycle_count();
#endif
            // TRN01_CALLBACK_BOUNDARY_ELAPSED brackets the complete caller-visible input_cb call.
            const esp_err_t result = s_uac_device->user_cfg.input_cb(write_buffer, bytes_required,
                                                                     &bytes_read, s_uac_device->user_cfg.cb_ctx);
#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS
            const uint32_t callback_boundary_end_cycles = esp_cpu_get_cycle_count();
            const uint8_t callback_boundary_end_core = (uint8_t)xPortGetCoreID();
            trn01_callback_boundary_record(callback_boundary_token,
                callback_boundary_start_cycles, callback_boundary_end_cycles,
                callback_boundary_start_core, callback_boundary_end_core, result);
#endif'''


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"expected exactly one {label}; found {count}")
    return text.replace(old, new, 1)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: apply_uac_callback_boundary_patch.py <usb_device_uac component directory>", file=sys.stderr)
        return 2

    component = Path(sys.argv[1]).resolve()
    manifest = component / "idf_component.yml"
    source_path = component / "usb_device_uac.c"
    if not manifest.is_file() or not source_path.is_file():
        raise FileNotFoundError("usb_device_uac manifest or source file is missing")
    if "version: 1.3.2" not in manifest.read_text(encoding="utf-8"):
        raise RuntimeError("TRN-01 callback-boundary patch is qualified only for usb_device_uac 1.3.2")

    source = source_path.read_text(encoding="utf-8")
    marker = "TRN01_CALLBACK_BOUNDARY_ELAPSED"
    if marker in source:
        if (source.count(marker) != 1 or INCLUDE_BLOCK not in source or
                CALL_REPLACEMENT not in source):
            raise RuntimeError("component contains a partial TRN-01 callback-boundary patch")
        print("usb_device_uac 1.3.2 TRN-01 callback-boundary patch already applied")
        return 0

    required = ("TRN01_USB_EVENT_PACED_CAPTURE", "user_cfg.input_cb", "mic_task_handle")
    if any(token not in source for token in required):
        raise RuntimeError("apply the TRN-01 capture-pacing patch before callback-boundary instrumentation")

    source = replace_once(source, INCLUDE_ANCHOR, INCLUDE_BLOCK, "usb_device_uac.h include")
    source = replace_once(source, CALL_ANCHOR, CALL_REPLACEMENT, "mic-task input_cb call boundary")
    source_path.write_text(source, encoding="utf-8", newline="\n")
    print("applied TRN-01 caller-boundary elapsed-time hook to usb_device_uac 1.3.2")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"component callback-boundary patch failed: {error}", file=sys.stderr)
        raise SystemExit(1)
