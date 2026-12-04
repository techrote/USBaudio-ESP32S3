from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from verify_render import verify


ROOT = Path(__file__).parent
RECEIPT = ROOT / "evidence" / "wld01-knotfield-seed42-4s.json"
WAV = ROOT / "examples" / "wld01-knotfield-seed42-4s.wav"


class RenderVerifierTests(unittest.TestCase):
    def test_committed_fixture_is_independently_reproduced(self) -> None:
        result = verify(RECEIPT, WAV, WAV)
        self.assertEqual(result["outcome"], "PASS")
        self.assertEqual(result["physical"], "NOT-RUN")

    def test_verifier_rejects_corrupted_wav_bytes(self) -> None:
        data = bytearray(WAV.read_bytes())
        data[-1] ^= 0x01
        with tempfile.TemporaryDirectory() as temporary:
            corrupted = Path(temporary) / "corrupted.wav"
            corrupted.write_bytes(data)
            with self.assertRaises(ValueError):
                verify(RECEIPT, WAV, corrupted)

    def test_verifier_rejects_a_false_linear_control_metric(self) -> None:
        receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
        receipt["linear_reference"]["rms_pcm16_integer"] += 1
        with tempfile.TemporaryDirectory() as temporary:
            altered = Path(temporary) / "altered.json"
            altered.write_text(json.dumps(receipt), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "linear rms_pcm16_integer"):
                verify(altered, WAV, WAV)


if __name__ == "__main__":
    unittest.main()
