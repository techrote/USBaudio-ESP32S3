#!/usr/bin/env python3
"""Apply the small, version-checked TRN-01 alternate-setting callback patch."""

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
        print("usage: apply_uac_lifecycle_patch.py <usb_device_uac component directory>", file=sys.stderr)
        return 2

    component = Path(sys.argv[1]).resolve()
    manifest = component / "idf_component.yml"
    header_path = component / "include" / "usb_device_uac.h"
    source_path = component / "usb_device_uac.c"
    for path in (manifest, header_path, source_path):
        if not path.is_file():
            raise FileNotFoundError(path)
    if "version: 1.3.2" not in manifest.read_text(encoding="utf-8"):
        raise RuntimeError("TRN-01 lifecycle patch is qualified only for usb_device_uac 1.3.2")

    header = header_path.read_text(encoding="utf-8")
    source = source_path.read_text(encoding="utf-8")
    marker = "typedef enum {\n    UAC_STREAM_PLAYBACK = 0,"
    if marker in header and "stream_state_cb" in source:
        print("usb_device_uac 1.3.2 lifecycle callback patch already applied")
        return 0
    if "stream_state_cb" in header or "stream_state_cb" in source:
        raise RuntimeError("component contains a partial lifecycle patch; refusing to modify it")

    header = replace_once(
        header,
        "typedef void (*uac_set_volume_cb_t)(uint32_t volume, void *cb_ctx);",
        "typedef void (*uac_set_volume_cb_t)(uint32_t volume, void *cb_ctx);\n"
        "\n"
        "typedef enum {\n"
        "    UAC_STREAM_PLAYBACK = 0,\n"
        "    UAC_STREAM_CAPTURE = 1\n"
        "} uac_stream_direction_t;\n"
        "typedef void (*uac_stream_state_cb_t)(uac_stream_direction_t direction, bool active,\n"
        "                                       uint8_t alternate_setting, void *cb_ctx);",
        "stream callback declaration",
    )
    header = replace_once(
        header,
        "    uac_set_volume_cb_t set_volume_cb;           /*!< callback function for set volume, if NULL, the set volume request will be ignored */",
        "    uac_set_volume_cb_t set_volume_cb;           /*!< callback function for set volume, if NULL, the set volume request will be ignored */\n"
        "    uac_stream_state_cb_t stream_state_cb;       /*!< callback for playback/capture alternate setting changes */",
        "stream callback config field",
    )

    source = replace_once(
        source,
        "        s_uac_device->spk_data_size = 0;\n"
        "        s_uac_device->spk_active = false;",
        "        s_uac_device->spk_data_size = 0;\n"
        "        s_uac_device->spk_active = false;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {\n"
        "            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_PLAYBACK, false, alt, s_uac_device->user_cfg.cb_ctx);\n"
        "        }",
        "playback stop callback",
    )
    source = replace_once(
        source,
        "        s_uac_device->mic_data_size = 0;\n"
        "        s_uac_device->mic_active = false;",
        "        s_uac_device->mic_data_size = 0;\n"
        "        s_uac_device->mic_active = false;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {\n"
        "            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_CAPTURE, false, alt, s_uac_device->user_cfg.cb_ctx);\n"
        "        }",
        "capture stop callback",
    )
    source = replace_once(
        source,
        "        s_uac_device->spk_active = true;\n"
        "        s_uac_device->spk_bytes_per_ms =",
        "        s_uac_device->spk_active = true;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {\n"
        "            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_PLAYBACK, true, alt, s_uac_device->user_cfg.cb_ctx);\n"
        "        }\n"
        "        s_uac_device->spk_bytes_per_ms =",
        "playback start callback",
    )
    source = replace_once(
        source,
        "        s_uac_device->mic_active = true;\n"
        "        s_uac_device->mic_bytes_per_ms =",
        "        s_uac_device->mic_active = true;\n"
        "        if (s_uac_device->user_cfg.stream_state_cb) {\n"
        "            s_uac_device->user_cfg.stream_state_cb(UAC_STREAM_CAPTURE, true, alt, s_uac_device->user_cfg.cb_ctx);\n"
        "        }\n"
        "        s_uac_device->mic_bytes_per_ms =",
        "capture start callback",
    )
    source = replace_once(
        source,
        "    s_uac_device->user_cfg.set_volume_cb = config->set_volume_cb;",
        "    s_uac_device->user_cfg.set_volume_cb = config->set_volume_cb;\n"
        "    s_uac_device->user_cfg.stream_state_cb = config->stream_state_cb;",
        "stream callback config assignment",
    )

    header_path.write_text(header, encoding="utf-8", newline="\n")
    source_path.write_text(source, encoding="utf-8", newline="\n")
    print("applied TRN-01 playback/capture alternate-setting callback patch to usb_device_uac 1.3.2")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # Keep dependency drift failures explicit in build logs.
        print(f"component patch failed: {error}", file=sys.stderr)
        raise SystemExit(1)
