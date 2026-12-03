"""Offline tests for the memory fields carried by TOP-01 build receipts."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS_DIR))

from write_build_receipt import summarize_linker_memory


class BuildReceiptTests(unittest.TestCase):
    def test_linker_memory_summary_preserves_target_section_totals(self) -> None:
        report = {
            "used_diram": 74767,
            "diram_total": 341760,
            "diram_remain": 266993,
            "used_iram": 16384,
            "iram_total": 16384,
            "iram_remain": 0,
            "flash_code": 101600,
            "flash_rodata": 43180,
            "used_flash_non_ram": 145036,
            "total_size": 212259,
        }

        result = summarize_linker_memory(report)

        self.assertEqual(result["target"], "esp32s3")
        self.assertEqual(result["diram_remaining_bytes"], 266993)
        self.assertEqual(result["iram_remaining_bytes"], 0)
        self.assertIn("runtime heap availability", result["scope"])

    def test_linker_memory_summary_rejects_missing_sections(self) -> None:
        with self.assertRaisesRegex(ValueError, "used_diram"):
            summarize_linker_memory({})


if __name__ == "__main__":
    unittest.main()
