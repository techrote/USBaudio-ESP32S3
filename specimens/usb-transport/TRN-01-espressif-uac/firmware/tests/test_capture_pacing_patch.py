import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path


PATCH_PATH = Path(__file__).resolve().parents[1] / "patches" / "apply_uac_capture_pacing_patch.py"
SPEC = importlib.util.spec_from_file_location("capture_pacing_patch", PATCH_PATH)
PATCH = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(PATCH)


class CapturePacingPatchTests(unittest.TestCase):
    def test_replaces_tick_pacing_with_usb_completion_notification_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            component = Path(temporary)
            (component / "idf_component.yml").write_text("version: 1.3.2\n", encoding="utf-8")
            source_path = component / "usb_device_uac.c"
            source_path.write_text(
                "/* TRN01_DIRECT_PLAYBACK_CALLBACK stream_state_cb uac_device_set_bus_state */\n"
                "bool tud_audio_tx_done_isr(void) { return true; }\n"
                "#if MIC_CHANNEL_NUM\n"
                "static void usb_mic_task(void *arg) { vTaskDelayUntil(&last, ticks); }\n"
                "#endif\n"
                "esp_err_t uac_device_init(void) { return ESP_OK; }\n",
                encoding="utf-8",
            )

            old_argv = sys.argv
            try:
                sys.argv = [str(PATCH_PATH), str(component)]
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(PATCH.main(), 0)
                    patched = source_path.read_text(encoding="utf-8")
                    self.assertIn("xTaskNotifyGive(s_uac_device->mic_task_handle)", patched)
                    self.assertIn("ulTaskNotifyTake(pdTRUE, portMAX_DELAY)", patched)
                    self.assertIn("pdMS_TO_TICKS(MIC_INTERVAL_MS)", patched)
                    self.assertNotIn("vTaskDelayUntil", patched)
                    self.assertEqual(PATCH.main(), 0)
            finally:
                sys.argv = old_argv


if __name__ == "__main__":
    unittest.main()
