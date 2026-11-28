#!/usr/bin/env python3
"""Propagate USB PHY initialization failures from usb_device_uac 1.3.2."""

from __future__ import annotations

import sys
from pathlib import Path


MARKER = "TRN01_USB_PHY_INIT_ERROR_CHECK"


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f"expected one {label} anchor")
    return source.replace(old, new, 1)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: apply_uac_usb_phy_result_patch.py <usb_device_uac component directory>", file=sys.stderr)
        return 2

    component = Path(sys.argv[1]).resolve()
    manifest = component / "idf_component.yml"
    source_path = component / "usb_device_uac.c"
    if not manifest.is_file() or not source_path.is_file():
        raise FileNotFoundError("usb_device_uac manifest or source file is missing")
    if "version: 1.3.2" not in manifest.read_text(encoding="utf-8"):
        raise RuntimeError("TRN-01 USB PHY result patch is qualified only for usb_device_uac 1.3.2")

    source = source_path.read_text(encoding="utf-8")
    if MARKER in source:
        if source.count(MARKER) != 1 or "return usb_new_phy(&phy_conf, &s_uac_device->phy_hdl);" not in source:
            raise RuntimeError("component has a partial TRN-01 USB PHY result patch")
        print("usb_device_uac 1.3.2 TRN-01 USB PHY result patch already applied")
        return 0

    source = replace_once(source, "static void usb_phy_init(void)", "static esp_err_t usb_phy_init(void)", "USB PHY initializer signature")
    source = replace_once(
        source,
        "    usb_new_phy(&phy_conf, &s_uac_device->phy_hdl);",
        "    return usb_new_phy(&phy_conf, &s_uac_device->phy_hdl);",
        "usb_new_phy result",
    )
    source = replace_once(
        source,
        "        usb_phy_init();\n        bool usb_init = tusb_init();",
        "        // " + MARKER + ": fail before TinyUSB if the internal PHY was not acquired.\n"
        "        esp_err_t phy_result = usb_phy_init();\n"
        "        if (phy_result != ESP_OK) {\n"
        '            ESP_LOGE(TAG, "USB PHY initialization failed: %s", esp_err_to_name(phy_result));\n'
        "            return phy_result;\n"
        "        }\n"
        "        bool usb_init = tusb_init();",
        "USB initialization call site",
    )
    source_path.write_text(source, encoding="utf-8", newline="\n")
    print("applied TRN-01 USB PHY error propagation patch to usb_device_uac 1.3.2")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
