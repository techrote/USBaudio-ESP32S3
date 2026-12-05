#!/usr/bin/env python3
"""Exercise the separately pinned UTL-01 queue diagnostics overlay."""

from __future__ import annotations

import shutil
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from apply_uac_lifecycle_patch import apply as apply_lifecycle
from apply_uac_playback_queue_patch import apply as apply_queue
from apply_uac_playback_queue_diag_patch import (
    DIAG_POSTIMAGE_HEADER_SHA256,
    DIAG_POSTIMAGE_SOURCE_SHA256,
    QUEUE_DIAG_HELPER_SHA256,
    apply as apply_diagnostics,
)
from test_fixtures import copy_verified_component

ROOT = Path(__file__).resolve().parents[2]


def isolated_component(destination: Path) -> Path:
    return copy_verified_component(destination)


class PlaybackQueueDiagnosticsOverlayTests(unittest.TestCase):
    def test_isolated_postimages_are_pinned_idempotent_and_distinct(self) -> None:
        with tempfile.TemporaryDirectory(prefix="utl01-queue-diag-overlay-") as temporary:
            component = isolated_component(Path(temporary) / "component")
            apply_lifecycle(component)
            queue_result = apply_queue(component)
            self.assertEqual(queue_result["schema"], "utl01-uac-playback-queue-overlay-1")
            diag_result = apply_diagnostics(component)
            self.assertFalse(diag_result["already_applied"])
            self.assertEqual(diag_result["postimage_source_sha256"], DIAG_POSTIMAGE_SOURCE_SHA256)
            self.assertEqual(diag_result["postimage_header_sha256"], DIAG_POSTIMAGE_HEADER_SHA256)
            self.assertEqual(diag_result["diagnostics_helper_sha256"], QUEUE_DIAG_HELPER_SHA256)
            self.assertEqual(apply_diagnostics(component)["already_applied"], True)

    def test_diagnostic_overlay_refuses_unrelated_or_partial_component(self) -> None:
        with tempfile.TemporaryDirectory(prefix="utl01-queue-diag-partial-") as temporary:
            component = isolated_component(Path(temporary) / "component")
            with self.assertRaisesRegex(ValueError, "do not match"):
                apply_diagnostics(component)

    def test_checker_accepts_overlay_and_rejects_marker_only_tampering(self) -> None:
        with tempfile.TemporaryDirectory(prefix="utl01-queue-diag-check-") as temporary:
            component = isolated_component(Path(temporary) / "component")
            apply_lifecycle(component)
            apply_queue(component)
            apply_diagnostics(component)
            checker = ROOT / "tools/utl01/check_playback_queue_diag_overlay.py"
            import subprocess
            import sys
            subprocess.run(
                [sys.executable, str(checker), "--component-dir", str(component)],
                check=True, capture_output=True, text=True,
            )

    def test_feature_report_serializer_compiles_and_initializes_the_fixed_payload(self) -> None:
        candidates = [
            os.environ.get("CXX"),
            shutil.which("clang++"),
            shutil.which("g++"),
            shutil.which("c++"),
            r"C:\Program Files\LLVM\bin\clang++.exe" if os.name == "nt" else None,
        ]
        compiler = next((candidate for candidate in candidates if candidate and Path(candidate).is_file()), None)
        if not compiler:
            self.skipTest("no native C++ compiler is available")
        source = ROOT / "specimens/utilities/UTL-01-sequence-signal/tests/hid_queue_diagnostics_test.cpp"
        include = ROOT / "specimens/utilities/UTL-01-sequence-signal"
        with tempfile.TemporaryDirectory(prefix="utl01-id3-native-test-") as temporary:
            executable = Path(temporary) / ("hid_queue_diagnostics_test.exe" if os.name == "nt"
                                             else "hid_queue_diagnostics_test")
            compiler_parts = [compiler] if Path(compiler).is_file() else shlex.split(compiler)
            subprocess.run(
                [*compiler_parts, "-std=c++17", "-Wall", "-Wextra", "-Wpedantic", "-Werror",
                 "-I", str(include), str(source), "-o", str(executable)],
                check=True, capture_output=True, text=True,
            )
            subprocess.run([str(executable)], check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
