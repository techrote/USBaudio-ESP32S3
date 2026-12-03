"""Regression tests for the pinned UAC component patch's static bounds."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

PATCHES_DIR = Path(__file__).resolve().parents[2] / "patches"
sys.path.insert(0, str(PATCHES_DIR))

from apply_uac_buffer_safety_patch import compact_staging_and_fix_restart_units


class ComponentPatchTests(unittest.TestCase):
    def test_compacts_staging_arrays_and_corrects_timer_units(self) -> None:
        source = "\n".join(
            (
                "uint8_t mic_buf1[CFG_TUD_AUDIO_FUNC_1_EP_IN_SW_BUF_SZ];",
                "uint8_t mic_buf2[CFG_TUD_AUDIO_FUNC_1_EP_IN_SW_BUF_SZ];",
                "uint8_t spk_buf[CFG_TUD_AUDIO_FUNC_1_EP_OUT_SW_BUF_SZ];",
                "if (now - last > 100 * CONFIG_UAC_SPK_NEW_PLAY_INTERVAL)",
            )
        )

        result, changed = compact_staging_and_fix_restart_units(source)

        self.assertTrue(changed)
        self.assertIn("mic_buf1[TOP01_UAC_MIC_STAGE_BYTES]", result)
        self.assertIn("mic_buf2[TOP01_UAC_MIC_STAGE_BYTES]", result)
        self.assertIn("spk_buf[TOP01_UAC_SPK_STAGE_BYTES]", result)
        self.assertIn("> 1000LL * CONFIG_UAC_SPK_NEW_PLAY_INTERVAL", result)

    def test_component_patch_is_idempotent_after_update(self) -> None:
        source = "\n".join(
            (
                "uint8_t mic_buf1[TOP01_UAC_MIC_STAGE_BYTES];",
                "uint8_t mic_buf2[TOP01_UAC_MIC_STAGE_BYTES];",
                "uint8_t spk_buf[TOP01_UAC_SPK_STAGE_BYTES];",
                "if (now - last > 1000LL * CONFIG_UAC_SPK_NEW_PLAY_INTERVAL)",
            )
        )

        result, changed = compact_staging_and_fix_restart_units(source)

        self.assertFalse(changed)
        self.assertEqual(result, source)

    def test_component_patch_rejects_unknown_source_shape(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "capture staging buffer 1"):
            compact_staging_and_fix_restart_units("unrecognized source")


if __name__ == "__main__":
    unittest.main()
