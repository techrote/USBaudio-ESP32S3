import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path


PATCH_PATH = Path(__file__).resolve().parents[1] / "patches" / "apply_uac_usb_phy_result_patch.py"
SPEC = importlib.util.spec_from_file_location("usb_phy_result_patch", PATCH_PATH)
PATCH = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(PATCH)


SOURCE = """static void usb_phy_init(void)
{
    usb_phy_config_t phy_conf = {0};
    usb_new_phy(&phy_conf, &s_uac_device->phy_hdl);
}

static void tusb_device_task(void *arg) { (void)arg; }

esp_err_t uac_device_init(uac_device_config_t *config)
{
    if (!config->skip_tinyusb_init) {
        usb_phy_init();
        bool usb_init = tusb_init();
    }
    return ESP_OK;
}
"""


class UsbPhyResultPatchTests(unittest.TestCase):
    def test_propagates_phy_error_before_tinyusb_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            component = Path(temporary)
            (component / "idf_component.yml").write_text("version: 1.3.2\n", encoding="utf-8")
            source_path = component / "usb_device_uac.c"
            source_path.write_text(SOURCE, encoding="utf-8")

            old_argv = sys.argv
            try:
                sys.argv = [str(PATCH_PATH), str(component)]
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(PATCH.main(), 0)
                    patched = source_path.read_text(encoding="utf-8")
                    self.assertIn("static esp_err_t usb_phy_init(void)", patched)
                    self.assertIn("return usb_new_phy(&phy_conf, &s_uac_device->phy_hdl);", patched)
                    self.assertIn("esp_err_t phy_result = usb_phy_init();", patched)
                    self.assertIn("return phy_result;", patched)
                    self.assertLess(patched.index("return phy_result;"), patched.index("bool usb_init = tusb_init();"))
                    self.assertEqual(PATCH.main(), 0)
            finally:
                sys.argv = old_argv

    def test_rejects_unexpected_component_without_changing_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            component = Path(temporary)
            (component / "idf_component.yml").write_text("version: 1.3.2\n", encoding="utf-8")
            source_path = component / "usb_device_uac.c"
            source_path.write_text("unexpected source\n", encoding="utf-8")

            old_argv = sys.argv
            try:
                sys.argv = [str(PATCH_PATH), str(component)]
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(RuntimeError):
                    PATCH.main()
                self.assertEqual(source_path.read_text(encoding="utf-8"), "unexpected source\n")
            finally:
                sys.argv = old_argv


if __name__ == "__main__":
    unittest.main()
