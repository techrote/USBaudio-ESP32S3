#!/usr/bin/env python3
"""Exercise the hash-checked UTL-01 playback overlay on an isolated component copy."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from apply_uac_playback_queue_patch import (
    PLAYBACK_POSTIMAGE_HEADER_SHA256,
    PLAYBACK_POSTIMAGE_SOURCE_SHA256,
    SPK_QUEUE_HELPER_SHA256,
    apply,
    digest,
    normalized,
)
from test_fixtures import FIXTURE_ROOT, copy_verified_component

PATCHED_SOURCE_SHA256 = PLAYBACK_POSTIMAGE_SOURCE_SHA256
PATCHED_HEADER_SHA256 = PLAYBACK_POSTIMAGE_HEADER_SHA256


ROOT = Path(__file__).resolve().parents[2]


def isolated_component(destination: Path) -> Path:
    return copy_verified_component(destination)


class PlaybackOverlayTests(unittest.TestCase):
    def test_offline_fixture_loader_rejects_changed_source(self) -> None:
        with tempfile.TemporaryDirectory(prefix="utl01-pinned-uac-fixture-") as temporary:
            fixture = Path(temporary) / "fixture"
            shutil.copytree(FIXTURE_ROOT, fixture)
            source = fixture / "usb_device_uac.c"
            source.write_bytes(source.read_bytes() + b"\n/* changed fixture */\n")
            with self.assertRaisesRegex(ValueError, "sha256 mismatch for usb_device_uac.c"):
                copy_verified_component(Path(temporary) / "component", fixture)

    def test_postimage_hashes_and_idempotence(self) -> None:
        with tempfile.TemporaryDirectory(prefix="utl01-playback-overlay-") as temporary:
            component = isolated_component(Path(temporary) / "component")
            first = apply(component)
            source = normalized((component / "usb_device_uac.c").read_bytes())
            header = normalized((component / "include/usb_device_uac.h").read_bytes())
            self.assertEqual(digest(source), PATCHED_SOURCE_SHA256)
            self.assertEqual(digest(header), PATCHED_HEADER_SHA256)
            self.assertEqual(first["postimage_source_sha256"], PLAYBACK_POSTIMAGE_SOURCE_SHA256)
            self.assertEqual(first["postimage_header_sha256"], PLAYBACK_POSTIMAGE_HEADER_SHA256)
            self.assertEqual(
                digest(normalized((component / "utl01_spk_queue.h").read_bytes())),
                SPK_QUEUE_HELPER_SHA256,
            )
            self.assertFalse(first["already_applied"])

            second = apply(component)
            self.assertTrue(second["already_applied"])
            self.assertEqual(second["postimage_source_sha256"], PATCHED_SOURCE_SHA256)
            self.assertEqual(second["postimage_header_sha256"], PATCHED_HEADER_SHA256)

    def test_marker_only_postimage_tamper_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="utl01-playback-tamper-") as temporary:
            component = isolated_component(Path(temporary) / "component")
            apply(component)
            source = component / "usb_device_uac.c"
            content = source.read_bytes()
            marker = b"UTL01_SPK_PACKET_QUEUE_V1"
            self.assertEqual(content.count(marker), 1)
            source.write_bytes(content.replace(marker, b"UTL01_SPK_PACKET_QUEUE_X1", 1))
            with self.assertRaisesRegex(ValueError, "overlay detected|hashes do not match"):
                apply(component)


if __name__ == "__main__":
    unittest.main()
