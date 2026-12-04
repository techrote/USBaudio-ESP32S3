#!/usr/bin/env python3
"""Pin-version, placement, and idempotence checks for the caller-boundary hook."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch as mock_patch


PATCH_PATH = Path(__file__).resolve().parents[1] / "patches" / "apply_uac_callback_boundary_patch.py"
SPEC = importlib.util.spec_from_file_location("callback_boundary_patch", PATCH_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load caller-boundary patch at {PATCH_PATH}")
PATCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PATCH)


SOURCE = '''#include "usb_device_uac.h"
void usb_mic_task(void)
{
    // TRN01_USB_EVENT_PACED_CAPTURE
    if (slot_free && s_uac_device->user_cfg.input_cb != NULL && bytes_required > 0) {
        size_t bytes_read = 0;
            const esp_err_t result = s_uac_device->user_cfg.input_cb(write_buffer, bytes_required,
                                                                     &bytes_read, s_uac_device->user_cfg.cb_ctx);
        if (result != ESP_OK) { error_path(); }
    }
    if (s_uac_device->mic_task_handle != NULL) { wait_for_usb(); }
}
'''


class CallbackBoundaryPatchTests(unittest.TestCase):
    def run_patch(self, component: Path) -> int:
        with mock_patch.object(sys, "argv", [str(PATCH_PATH), str(component)]):
            return PATCH.main()

    def fixture(self, root: Path, version: str = "1.3.2") -> Path:
        component = root / "managed_components" / "espressif__usb_device_uac"
        component.mkdir(parents=True)
        (component / "idf_component.yml").write_text(f"version: {version}\n", encoding="utf-8")
        (component / "usb_device_uac.c").write_text(SOURCE, encoding="utf-8")
        return component

    def test_version_checked_boundary_and_return_code_path(self) -> None:
        with tempfile.TemporaryDirectory(prefix="trn01-boundary-patch-") as temporary:
            component = self.fixture(Path(temporary))
            self.assertEqual(self.run_patch(component), 0)
            patched = (component / "usb_device_uac.c").read_text(encoding="utf-8")
            start = patched.index("callback_boundary_start_cycles = esp_cpu_get_cycle_count()")
            call = patched.index("s_uac_device->user_cfg.input_cb(write_buffer")
            end = patched.index("callback_boundary_end_cycles = esp_cpu_get_cycle_count()")
            record = patched.index("trn01_callback_boundary_record(callback_boundary_token")
            self.assertLess(start, call)
            self.assertLess(call, end)
            self.assertLess(end, record)
            self.assertLess(patched.index('#include "sdkconfig.h"'),
                            patched.index("#if CONFIG_TRN01_CALLBACK_BOUNDARY_METRICS"))
            self.assertIn("callback_boundary_start_core = (uint8_t)xPortGetCoreID()", patched)
            self.assertIn("callback_boundary_end_core = (uint8_t)xPortGetCoreID()", patched)
            self.assertIn("callback_boundary_end_cycles", patched)
            self.assertIn("result);", patched)
            self.assertEqual(patched.count("TRN01_CALLBACK_BOUNDARY_ELAPSED"), 1)

    def test_patch_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory(prefix="trn01-boundary-patch-") as temporary:
            component = self.fixture(Path(temporary))
            self.assertEqual(self.run_patch(component), 0)
            source_path = component / "usb_device_uac.c"
            first = source_path.read_bytes()
            self.assertEqual(self.run_patch(component), 0)
            self.assertEqual(source_path.read_bytes(), first)

    def test_partial_existing_patch_is_rejected_without_edit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="trn01-boundary-patch-") as temporary:
            component = self.fixture(Path(temporary))
            self.assertEqual(self.run_patch(component), 0)
            source_path = component / "usb_device_uac.c"
            patched = source_path.read_text(encoding="utf-8")
            partial = patched.replace(
                "const uint32_t callback_boundary_start_cycles = esp_cpu_get_cycle_count();",
                "/* partial instrumentation lost start CCOUNT */", 1)
            self.assertNotEqual(partial, patched)
            source_path.write_text(partial, encoding="utf-8")
            before = source_path.read_bytes()
            with self.assertRaises(RuntimeError):
                self.run_patch(component)
            self.assertEqual(source_path.read_bytes(), before)

    def test_other_component_version_is_rejected_without_edit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="trn01-boundary-patch-") as temporary:
            component = self.fixture(Path(temporary), version="1.3.3")
            source_path = component / "usb_device_uac.c"
            before = source_path.read_bytes()
            with self.assertRaises(RuntimeError):
                self.run_patch(component)
            self.assertEqual(source_path.read_bytes(), before)

    def test_unexpected_call_site_is_rejected_without_edit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="trn01-boundary-patch-") as temporary:
            component = self.fixture(Path(temporary))
            source_path = component / "usb_device_uac.c"
            source_path.write_text(SOURCE.replace("user_cfg.cb_ctx", "other_ctx"), encoding="utf-8")
            before = source_path.read_bytes()
            with self.assertRaises(RuntimeError):
                self.run_patch(component)
            self.assertEqual(source_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
