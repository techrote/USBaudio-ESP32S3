#!/usr/bin/env python3
"""Check UTL-01 overlay idempotence, generation parity and marker-only tampering."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from apply_uac_lifecycle_patch import apply


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--component-dir", required=True, type=Path)
    args = parser.parse_args()
    result = apply(args.component_dir)
    if not result["already_applied"]:
        raise SystemExit("overlay was not already applied by the target build")

    source_text = (args.component_dir / "usb_device_uac.c").read_text(encoding="utf-8")
    header_text = (args.component_dir / "include/usb_device_uac.h").read_text(encoding="utf-8")
    app_source = Path(__file__).resolve().parents[2] / "specimens/utilities/UTL-01-sequence-signal/firmware/main/main.cpp"
    app_text = app_source.read_text(encoding="utf-8")
    set_interface_start = source_text.index("bool tud_audio_set_itf_cb(")
    set_interface_end = source_text.index("\nbool tud_audio_rx_done_isr(", set_interface_start)
    set_interface_text = source_text[set_interface_start:set_interface_end]
    invariants = {
        "one_speaker_generation_increment": source_text.count("++s_uac_device->spk_generation;") == 1,
        "one_microphone_generation_increment": source_text.count("++s_uac_device->mic_generation;") == 1,
        "one_app_playback_generation_increment": app_text.count("++playback_stream_generation;") == 1,
        "one_app_capture_generation_increment": app_text.count("++capture_stream_generation;") == 1,
        "lease_generation_passed_to_app": source_text.count(
            "input_cb(write_buf, bytes_require, &bytes_read, generation, s_uac_device->user_cfg.cb_ctx)"
        ) == 1,
        "public_input_callback_carries_generation": "size_t *bytes_read, uint32_t stream_generation, void *cb_ctx" in header_text,
        "component_mic_increment_precedes_app_callback": set_interface_text.index("++s_uac_device->mic_generation;") < set_interface_text.index(
            "s_uac_device->user_cfg.set_interface_cb(itf, alt, s_uac_device->user_cfg.cb_ctx)"
        ) < set_interface_text.index("s_uac_device->mic_active = true;"),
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
        "schema": "utl01-lifecycle-overlay-check-2",
        "verdict": "PASS",
        "idempotent_postimage": True,
        "generation_invariants": invariants,
        "marker_only_tamper_rejected": True,
        "rejection": rejection,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
