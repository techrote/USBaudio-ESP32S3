#!/usr/bin/env python3
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "tts"))
from target_receipt import (
    CONFIG_SIGNATURE,
    DEVICE_PREFIX,
    DEVICE_SUFFIX,
    EXPECTED_PIDS,
    find_configuration_descriptor,
    find_device_descriptor,
    inspect_usb_descriptors,
    no_psram_enabled,
)
import target_receipt


def device_descriptor(pid):
    return DEVICE_PREFIX + pid.to_bytes(2, "little") + DEVICE_SUFFIX


def configuration_descriptor():
    return CONFIG_SIGNATURE + bytes(211 - len(CONFIG_SIGNATURE))


def fixture_image(payload, total=None):
    # Structurally valid synthetic single-segment image, not bootable firmware.
    if total is not None:
        payload = payload.ljust(total - 80, b"\x00")
    payload = payload.ljust((len(payload) + 3) // 4 * 4, b"\x00")
    header = bytearray(24)
    header[0:2] = bytes((0xe9, 1))
    header[12:14] = (9).to_bytes(2, "little")
    header[23] = 1
    body = bytes(header) + bytes(4) + len(payload).to_bytes(4, "little") + payload
    checksum = 0xef
    for value in payload:
        checksum ^= value
    body += bytes((15 - len(body) % 16)) + bytes((checksum,))
    return body + hashlib.sha256(body).digest()


def fixture_flash_contents():
    # Minimal synthetic format witnesses, not bootable firmware. Keep the
    # role and partition checks real; only USB inspection is mocked below.
    boot = fixture_image(b"\x50")
    app = fixture_image(bytes.fromhex("3254cdab"))
    entry = bytearray(32)
    entry[:2] = b"\xaa\x50"
    entry[4:8] = (0x10000).to_bytes(4, "little")
    entry[8:12] = (0x100000).to_bytes(4, "little")
    entry[12:19] = b"factory"
    checksum = b"\xeb\xeb" + b"\xff" * 14 + hashlib.md5(entry, usedforsecurity=False).digest()
    table = (bytes(entry) + checksum).ljust(0xc00, b"\xff")
    return {
        "bootloader/bootloader.bin": bytes(boot),
        "partition_table/partition-table.bin": table,
        "microvox.bin": bytes(app),
    }


def fixture_flasher_args(flash_files):
    roles = {0x0: "bootloader", 0x8000: "partition-table", 0x10000: "app"}
    return {
        "flash_files": flash_files,
        "write_flash_args": ["--flash-mode", "dio"],
        "flash_settings": {"flash_mode": "dio"},
        "extra_esptool_args": {"chip": "esp32s3"},
        **{roles[int(offset, 0)]: {"offset": offset, "file": name}
           for offset, name in flash_files.items() if int(offset, 0) in roles},
    }


class TargetReceiptTests(unittest.TestCase):
    def test_all_four_expected_pids_are_distinct(self):
        self.assertEqual(set(EXPECTED_PIDS.values()), {0x80C1, 0x80C2, 0x80C3, 0x80C4})

    def test_exact_identity_and_configuration_are_reported(self):
        specimen = "TTS-01-microvox"
        config = configuration_descriptor()
        image = b"prefix" + device_descriptor(EXPECTED_PIDS[specimen]) + b"middle" + config + b"tail"
        result = inspect_usb_descriptors(image, specimen, hashlib.sha256(config).hexdigest())
        self.assertEqual(result["vid"], "303A")
        self.assertEqual(result["pid"], "80C1")
        self.assertEqual(result["device_descriptor_offset"], len(b"prefix"))
        self.assertEqual(result["configuration_offset"], len(b"prefix") + 18 + len(b"middle"))
        self.assertEqual(result["configuration_bytes"], 211)

    def test_wrong_pid_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unexpected PID"):
            find_device_descriptor(device_descriptor(0x80B1), "TTS-01-microvox")

    def test_neurovox_identity_and_wrong_pid_are_checked(self):
        specimen = "TTS-03-neurovox"
        self.assertEqual(find_device_descriptor(device_descriptor(0x80C3), specimen)["pid"], "80C3")
        with self.assertRaisesRegex(ValueError, "expected 0x80C3"):
            find_device_descriptor(device_descriptor(0x80B3), specimen)

    def test_polyglot_expected_pid_is_repository_local_c4(self):
        self.assertEqual(EXPECTED_PIDS["TTS-04-polyglot"], 0x80C4)
        result = find_device_descriptor(device_descriptor(0x80C4), "TTS-04-polyglot")
        self.assertEqual(result["pid"], "80C4")

    def test_polyglot_old_b4_pid_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unexpected PID"):
            find_device_descriptor(device_descriptor(0x80B4), "TTS-04-polyglot")

    def test_duplicate_device_descriptors_are_rejected(self):
        descriptor = device_descriptor(0x80C2)
        with self.assertRaisesRegex(ValueError, "found 2"):
            find_device_descriptor(descriptor + descriptor, "TTS-02-lpc-speak")

    def test_truncated_device_descriptor_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "found 0"):
            find_device_descriptor(device_descriptor(0x80C3)[:-1], "TTS-03-neurovox")

    def test_unknown_specimen_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unknown TTS specimen"):
            find_device_descriptor(device_descriptor(0x80C1), "TTS-99-unknown")

    def test_wrong_configuration_hash_is_rejected(self):
        config = configuration_descriptor()
        with self.assertRaisesRegex(ValueError, "found 0"):
            find_configuration_descriptor(config, "0" * 64)

    def test_truncated_configuration_is_rejected(self):
        config = configuration_descriptor()[:-1]
        with self.assertRaisesRegex(ValueError, "found 0"):
            find_configuration_descriptor(config, hashlib.sha256(config).hexdigest())

    def test_duplicate_configurations_are_rejected(self):
        config = configuration_descriptor()
        with self.assertRaisesRegex(ValueError, "found 2"):
            find_configuration_descriptor(config + config, hashlib.sha256(config).hexdigest())

    def test_psram_enabled_config_is_not_mislabeled(self):
        self.assertFalse(no_psram_enabled("CONFIG_SPIRAM=y\n"))

    def test_disabled_psram_comment_is_treated_as_disabled(self):
        self.assertTrue(no_psram_enabled("# CONFIG_SPIRAM=y is not set\n"))

    def test_other_disabled_spiram_value_is_treated_as_disabled(self):
        self.assertTrue(no_psram_enabled("CONFIG_SPIRAM=n\n"))

    def run_receipt_fixture(self, root, flash_files, sdkconfig="# CONFIG_SPIRAM is not set\n"):
        specimen = "TTS-01-microvox"
        fw = root / "specimens" / "tts" / specimen / "firmware"
        build = fw / "build"
        build.mkdir(parents=True)
        contents = fixture_flash_contents()
        for name, data in contents.items():
            path = build / pathlib.PurePosixPath(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (build / "compiler-abi-probe.bin").write_bytes(b"not a flash image\n")
        (build / "flasher_args.json").write_text(
            json.dumps(fixture_flasher_args(flash_files)),
            encoding="utf-8",
        )
        (fw / "sdkconfig").write_text(sdkconfig, encoding="utf-8")
        out = root / "receipt-output"
        script_path = root / "tools" / "tts" / "target_receipt.py"
        with (
            mock.patch.object(target_receipt, "__file__", str(script_path)),
            mock.patch.object(
                target_receipt,
                "inspect_usb_descriptors",
                return_value={"vid": "303A", "pid": "80C1", "device_descriptor_offset": 12},
            ),
            mock.patch.object(
                sys,
                "argv",
                ["target_receipt.py", "--specimen", specimen, "--source", "deadbeef", "--out", str(out)],
            ),
        ):
            target_receipt.main()
        receipt_path = out / f"{specimen}-target-receipt.json"
        return json.loads(receipt_path.read_text(encoding="utf-8")), out, contents

    def test_corrupt_image_footer_fails_before_publication(self):
        flash_files = {"0x0": "bootloader/bootloader.bin", "0x8000": "partition_table/partition-table.bin",
                       "0x10000": "microvox.bin"}
        for name in ("bootloader/bootloader.bin", "microvox.bin"):
            for kind, message in (
                ("payload", "invalid image XOR checksum"),
                ("checksum", "invalid image XOR checksum"),
                ("digest", "invalid image SHA256 footer"),
                ("truncated", "unexpected image footer length"),
            ):
                with self.subTest(name=name, kind=kind), tempfile.TemporaryDirectory() as temp:
                    root = pathlib.Path(temp)
                    contents = fixture_flash_contents()
                    data = bytearray(contents[name])
                    if kind == "truncated":
                        del data[-1:]
                    else:
                        # The first segment's role magic must remain intact.
                        if kind == "payload":
                            data = bytearray(fixture_image(bytes(data[32:36]) + b"abcd"))
                        index = {"payload": 36, "checksum": -33, "digest": -1}[kind]
                        data[index] ^= 1
                    contents[name] = bytes(data)
                    with mock.patch(__name__ + ".fixture_flash_contents", return_value=contents):
                        with self.assertRaisesRegex(ValueError, message):
                            self.run_receipt_fixture(root, flash_files)
                    self.assertFalse((root / "receipt-output").exists())

    def test_psram_enabled_receipt_fails_before_publication(self):
        flash_files = {"0x0": "bootloader/bootloader.bin", "0x8000": "partition_table/partition-table.bin",
                       "0x10000": "microvox.bin"}
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            with self.assertRaisesRegex(SystemExit, "PSRAM enabled"):
                self.run_receipt_fixture(root, flash_files, sdkconfig="CONFIG_SPIRAM=y\n")
            self.assertFalse((root / "receipt-output").exists())

    def test_duplicate_numeric_flash_offset_fails_before_publication(self):
        flash_files = {"0x0": "bootloader/bootloader.bin", "0x8000": "partition_table/partition-table.bin",
                       "0x10000": "microvox.bin", "65536": "microvox.bin"}
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            with self.assertRaisesRegex(SystemExit, "duplicate flash offset"):
                self.run_receipt_fixture(root, flash_files)
            self.assertFalse((root / "receipt-output").exists())

    def test_overlapping_flash_ranges_fail_before_publication(self):
        flash_files = {"0x0": "bootloader/bootloader.bin", "0x8000": "partition_table/partition-table.bin",
                       "0x8001": "partition_table/partition-table.bin", "0x10000": "microvox.bin"}
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            with self.assertRaisesRegex(SystemExit, "overlapping flash ranges"):
                self.run_receipt_fixture(root, flash_files)
            self.assertFalse((root / "receipt-output").exists())

    def test_negative_flash_offset_fails_before_publication(self):
        flash_files = {"-1": "bootloader/bootloader.bin", "0x0": "bootloader/bootloader.bin",
                       "0x8000": "partition_table/partition-table.bin", "0x10000": "microvox.bin"}
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            with self.assertRaisesRegex(SystemExit, "negative flash offset"):
                self.run_receipt_fixture(root, flash_files)
            self.assertFalse((root / "receipt-output").exists())

    def test_displaced_adjacent_partition_is_rejected_before_publication(self):
        flash_files = {"0x0": "bootloader/bootloader.bin", hex(len(fixture_flash_contents()["bootloader/bootloader.bin"])): "partition_table/partition-table.bin",
                       "0x10000": "microvox.bin"}
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            with self.assertRaisesRegex(ValueError, "unexpected speech flash map"):
                self.run_receipt_fixture(root, flash_files)
            self.assertFalse((root / "receipt-output").exists())

    def test_adjacent_flash_ranges_are_accepted(self):
        flash_files = {"0x0": "bootloader/bootloader.bin", "0x8000": "partition_table/partition-table.bin",
                       "0x10000": "microvox.bin"}
        contents = fixture_flash_contents()
        contents["bootloader/bootloader.bin"] = fixture_image(b"\x50", total=0x8000)
        with tempfile.TemporaryDirectory() as temp, mock.patch(__name__ + ".fixture_flash_contents", return_value=contents):
            receipt, out, actual = self.run_receipt_fixture(pathlib.Path(temp), flash_files)
            self.assertEqual([item["offset"] for item in receipt["flash_tuple"]], ["0x0", "0x8000", "0x10000"])
            for item in receipt["flash_tuple"]:
                self.assertEqual((out / item["artifact_path"]).read_bytes(),
                                 actual[item["path"].replace("\\", "/").removeprefix("build/")])

    def test_flasher_mapping_is_the_only_flash_tuple_source(self):
        flash_files = {
            "0x10000": "microvox.bin",
            "0x8000": "partition_table/partition-table.bin",
            "0x0": "bootloader/bootloader.bin",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            receipt, out, contents = self.run_receipt_fixture(root, flash_files)

            flash_tuple = receipt["flash_tuple"]
            self.assertEqual([item["offset"] for item in flash_tuple], ["0x0", "0x8000", "0x10000"])
            names = [pathlib.PurePosixPath(item["path"].replace("\\", "/")).name for item in flash_tuple]
            self.assertEqual(names, ["bootloader.bin", "partition-table.bin", "microvox.bin"])
            self.assertFalse(any("abi-probe" in item["path"] for item in flash_tuple))
            self.assertFalse(any("abi-probe" in item["artifact_path"] for item in flash_tuple))
            copied_names = sorted(path.name for path in (out / "flash").glob("*.bin"))
            self.assertEqual(copied_names, [
                "00000000-bootloader.bin",
                "00008000-partition-table.bin",
                "00010000-microvox.bin",
            ])
            for item in flash_tuple:
                source_relative = item["path"].replace("\\", "/").removeprefix("build/")
                data = contents[source_relative]
                self.assertEqual(item["bytes"], len(data))
                self.assertEqual(item["sha256"], hashlib.sha256(data).hexdigest())
                artifact = out / pathlib.Path(item["artifact_path"])
                self.assertEqual(artifact.read_bytes(), data)
            self.assertEqual(receipt["usb_identity"]["pid"], "80C1")
            self.assertIs(receipt["no_psram"], True)

    def test_missing_mapped_flash_files_fail(self):
        flash_files = {
            "0x0": "bootloader/bootloader.bin",
            "0x8000": "partition_table/partition-table.bin",
            "0x10000": "microvox.bin",
        }
        for missing in ("bootloader/bootloader.bin", "partition_table/partition-table.bin", "microvox.bin"):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as temp:
                root = pathlib.Path(temp)
                specimen = "TTS-01-microvox"
                fw = root / "specimens" / "tts" / specimen / "firmware"
                build = fw / "build"
                build.mkdir(parents=True)
                for name, data in fixture_flash_contents().items():
                    if name != missing:
                        path = build / pathlib.PurePosixPath(name)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
                (build / "flasher_args.json").write_text(json.dumps(fixture_flasher_args(flash_files)), encoding="utf-8")
                (fw / "sdkconfig").write_text("# CONFIG_SPIRAM is not set\n", encoding="utf-8")
                script_path = root / "tools" / "tts" / "target_receipt.py"
                with (
                    mock.patch.object(target_receipt, "__file__", str(script_path)),
                    mock.patch.object(target_receipt, "inspect_usb_descriptors", return_value={"pid": "80C1"}),
                    mock.patch.object(
                        sys,
                        "argv",
                        ["target_receipt.py", "--specimen", specimen, "--source", "deadbeef", "--out", str(root / "out")],
                    ),
                ):
                    with self.assertRaisesRegex(SystemExit, "missing flash file"):
                        target_receipt.main()

    def test_missing_application_mapping_fails(self):
        flash_files = {"0x0": "bootloader/bootloader.bin", "0x8000": "partition_table/partition-table.bin"}
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            with self.assertRaisesRegex(SystemExit, "missing ESP32-S3 application image"):
                self.run_receipt_fixture(root, flash_files)


class PublicationPreflightTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=pathlib.Path(self.tmp.name)
  self.fw=self.root/'specimens/tts/TTS-01-microvox/firmware'; self.build=self.fw/'build'; self.build.mkdir(parents=True)
  (self.fw/'sdkconfig').write_text('# CONFIG_SPIRAM is not set\n')
  images=fixture_flash_contents()
  app=fixture_image(bytes.fromhex('3254cdab')+target_receipt.DEVICE_PREFIX+(0x80c2).to_bytes(2,'little')+target_receipt.DEVICE_SUFFIX)
  self.data={'0x0':('boot.bin',images['bootloader/bootloader.bin']),'0x8000':('part.bin',images['partition_table/partition-table.bin']),'0x10000':('app.bin',app)}
  for name,data in self.data.values(): (self.build/name).write_bytes(data)
  self.mapping={k:v[0] for k,v in self.data.items()}; self.write_map(); self.out=self.root/'out'
 def write_map(self): (self.build/'flasher_args.json').write_text(json.dumps(fixture_flasher_args(self.mapping)))
 def invoke(self):
  with mock.patch.object(target_receipt,'__file__',str(self.root/'tools/tts/target_receipt.py')),mock.patch.object(sys,'argv',['target_receipt.py','--specimen','TTS-01-microvox','--source','fixture','--out',str(self.out)]): target_receipt.main()
 def test_wrong_pid_no_publication(self):
  with self.assertRaisesRegex(ValueError,'unexpected PID'): self.invoke()
  self.assertFalse(self.out.exists())
 def test_missing_app_no_publication(self):
  del self.mapping['0x10000']; self.write_map()
  with self.assertRaisesRegex(SystemExit,'missing ESP32-S3 application'): self.invoke()
  self.assertFalse(self.out.exists())
 def test_invalid_metadata_no_publication(self):
  (self.build/'project_description.json').write_text('{')
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}):
   with self.assertRaises(json.JSONDecodeError): self.invoke()
  self.assertFalse(self.out.exists())
 def test_generated_idf_revision(self):
  (self.build/'project_description.json').write_text(json.dumps({'git_revision':'v5.5.6','target':'esp32s3'}))
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}): self.invoke()
  self.assertEqual(json.loads((self.out/'TTS-01-microvox-target-receipt.json').read_text())['idf_ver'],'v5.5.6')
 def test_legacy_idf_version_preserved(self):
  (self.build/'project_description.json').write_text(json.dumps({'idf_ver':'legacy-version','git_revision':'v5.5.6'}))
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}): self.invoke()
  self.assertEqual(json.loads((self.out/'TTS-01-microvox-target-receipt.json').read_text())['idf_ver'],'legacy-version')
 def test_missing_idf_version_stays_unknown(self):
  (self.build/'project_description.json').write_text('{}')
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}): self.invoke()
  self.assertIsNone(json.loads((self.out/'TTS-01-microvox-target-receipt.json').read_text())['idf_ver'])
 def test_invalid_idf_revision_no_publication(self):
  (self.build/'project_description.json').write_text(json.dumps({'git_revision':123}))
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}):
   with self.assertRaisesRegex(ValueError,'invalid generated ESP-IDF version'): self.invoke()
  self.assertFalse(self.out.exists())
 def test_stale_flash_untouched(self):
  f=self.out/'flash/old.bin'; f.parent.mkdir(parents=True); f.write_bytes(b'old')
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}):
   with self.assertRaisesRegex(SystemExit,'existing target output'): self.invoke()
  self.assertEqual(list(f.parent.iterdir()),[f]); self.assertEqual(f.read_bytes(),b'old')
 def test_stale_receipt_untouched(self):
  self.out.mkdir(); f=self.out/'TTS-01-microvox-target-receipt.json'; f.write_bytes(b'old receipt')
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}):
   with self.assertRaisesRegex(SystemExit,'existing target output'): self.invoke()
  self.assertEqual(f.read_bytes(),b'old receipt'); self.assertFalse((self.out/'flash').exists())
 def test_stale_partial_receipt_untouched(self):
  self.out.mkdir(); f=self.out/'TTS-01-microvox-target-receipt.json.partial'; f.write_bytes(b'old partial')
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}):
   with self.assertRaisesRegex(SystemExit,'existing target output'): self.invoke()
  self.assertEqual(f.read_bytes(),b'old partial'); self.assertFalse((self.out/'flash').exists())
 def test_ci_logs_and_valid_fixture(self):
  self.out.mkdir(); log=self.out/'source.txt'; log.write_bytes(b'fixture log')
  with mock.patch.object(target_receipt,'inspect_usb_descriptors',return_value={'pid':'80C1'}): self.invoke()
  self.assertEqual(log.read_bytes(),b'fixture log')
  receipt=json.loads((self.out/'TTS-01-microvox-target-receipt.json').read_text())
  self.assertEqual(len(receipt['flash_tuple']),3)
  for row in receipt['flash_tuple']:
   data=self.data[row['offset']][1]; self.assertEqual((self.out/row['artifact_path']).read_bytes(),data); self.assertEqual(row['sha256'],hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    unittest.main()
