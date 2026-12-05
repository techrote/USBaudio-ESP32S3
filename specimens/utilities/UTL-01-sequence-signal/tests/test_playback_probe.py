import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from host import playback_probe
from host import utl01
from host import windows_identity


SERIAL = "UTL01-1C2904BEC3D8"


def hid_report(*, sequence, generation, active, indexed=0, first=0, last=0,
               callback_seen=False, snapshot_generation=None, uptime=1000,
               callback_uptime=None, received=None):
    status = {
        "version": 1,
        "flags": 0,
        "playback_active": active,
        "tracker_synchronized": True,
        "snapshot_matches_current_generation": True,
        "callback_seen": callback_seen,
        "counter_saturated": False,
        "report_sequence": sequence,
        "current_generation": generation,
        "snapshot_generation": generation if snapshot_generation is None else snapshot_generation,
        "uptime_ms": uptime,
        "last_callback_uptime_ms": uptime if callback_uptime is None else callback_uptime,
        "indexed_frames": indexed,
        "wraps": 0,
        "first_sequence": first,
        "last_sequence": last,
        "startup_prefill_exceeded_frames": 0,
        "invalid_codeword_frames": 0,
        "sequence_mismatch_frames": 0,
        "missing_frames": 0,
        "duplicated_frames": 0,
        "reordered_frames": 0,
        "callback_budget_overruns": 0,
        "invalid_bytes": 0,
        "host_received_monotonic_ns": received or time.perf_counter_ns(),
    }
    return status


class FakeHidApi:
    @staticmethod
    def enumerate(vid, pid):
        return [{
            "serial_number": SERIAL,
            "product_string": utl01.HID_INTERFACE_STRING_PREFIX + SERIAL,
            "usage_page": utl01.HID_USAGE_PAGE,
            "usage": 1,
            "path": b"private-fake-hid-path",
        }]


class FakeStatusReader:
    latest = None
    queue_diagnostic_result = None

    def __init__(self, _info, _hid):
        self.reports = [hid_report(sequence=100, generation=40, active=False, uptime=1000)]
        self.reader_error = None
        self.malformed_reports = 0
        self.report_buffer_overflow = False
        FakeStatusReader.latest = self

    def start(self):
        self.reports[0]["host_received_monotonic_ns"] = time.perf_counter_ns()

    def add_active(self):
        baseline = self.reports[0]
        self.reports.append(hid_report(
            sequence=102, generation=47, active=True, indexed=1001,
            first=0, last=1000, callback_seen=True, uptime=1100,
            received=time.perf_counter_ns(),
        ))

    def wait_for_after(self, timestamp, timeout):
        self.reports.append(hid_report(
            sequence=103, generation=49, active=False, indexed=1001,
            first=0, last=1000, callback_seen=True, snapshot_generation=47,
            uptime=1200, received=max(time.perf_counter_ns(), timestamp + 1),
        ))
        return True

    def snapshot(self):
        return {
            "reports": [dict(report) for report in self.reports],
            "malformed_reports": self.malformed_reports,
            "reader_error": self.reader_error,
            "report_buffer_overflow": self.report_buffer_overflow,
            "reports_received": len(self.reports),
        }

    def read_queue_diagnostics(self):
        if FakeStatusReader.queue_diagnostic_result is not None:
            return dict(FakeStatusReader.queue_diagnostic_result)
        return {
            "status": "NOT-AVAILABLE",
            "verdict": "INCONCLUSIVE",
            "reason": "legacy firmware has no ID 3 Feature report",
        }

    def close(self):
        pass


class FakeCallbackStop(Exception):
    pass


class FakeCallbackAbort(Exception):
    pass


class FakeStream:
    def __init__(self, *, callback, blocksize, underflow=False, **_kwargs):
        self.callback = callback
        self.blocksize = blocksize
        self.underflow = underflow
        self.latency = 0.01
        self.active = False

    def start(self):
        self.active = True
        FakeStatusReader.latest.add_active()
        while self.active:
            buffer = bytearray(self.blocksize * utl01.FRAME_BYTES)
            try:
                self.callback(
                    buffer,
                    self.blocksize,
                    None,
                    SimpleNamespace(output_underflow=self.underflow),
                )
            except FakeCallbackStop:
                self.active = False
            except FakeCallbackAbort:
                self.active = False
                raise

    def stop(self):
        self.active = False

    def abort(self):
        self.active = False

    def close(self):
        pass


class FakeSoundDevice:
    CallbackStop = FakeCallbackStop
    CallbackAbort = FakeCallbackAbort

    def __init__(self, *, underflow=False):
        self.underflow = underflow

    @staticmethod
    def query_devices(_index):
        return {
            "hostapi": 0,
            "max_output_channels": 2,
            "default_samplerate": 48000.0,
        }

    @staticmethod
    def query_hostapis(_index):
        return {"name": "Windows WASAPI"}

    @staticmethod
    def WasapiSettings(**kwargs):
        return kwargs

    @staticmethod
    def check_output_settings(**_kwargs):
        pass

    def RawOutputStream(self, **kwargs):
        return FakeStream(underflow=self.underflow, **kwargs)


def trial_args(root):
    return SimpleNamespace(
        output_device=17,
        diagnostic_serial=SERIAL,
        firmware_profile="utl01-target-v5-speaker-core1",
        firmware_sha256="c" * 64,
        duration=1001 / 48000,
        start_sequence=0,
        block_frames=480,
        mode="exclusive",
        latency="low",
        source_output=str(root / "source.wav"),
        receipt=str(root / "receipt.json"),
        baseline_timeout=0.2,
        final_status_timeout=0.2,
        timeout_seconds=1.0,
    )


def fake_binding(_output_index, _hid_path, _sd):
    return {
        "verified": True,
        "binding_method": "windows-pnp-container-id",
        "playback_endpoint_fingerprint": "1234567890abcdef",
        "container_fingerprint": "abcdef1234567890",
    }


class PlaybackProbeTests(unittest.TestCase):
    def test_feature_report_id3_layout_parses_queue_and_first_discontinuity(self):
        raw = bytearray(utl01.HID_QUEUE_DIAGNOSTICS_WIRE_BYTES)
        raw[0] = utl01.HID_QUEUE_DIAGNOSTICS_REPORT_ID
        payload = memoryview(raw)[1:]
        payload[0] = utl01.HID_QUEUE_DIAGNOSTICS_VERSION
        payload[1] = 0x07
        payload[2] = 4
        payload[3] = 9
        payload[4:8] = (2).to_bytes(4, "little")
        payload[8:12] = (3).to_bytes(4, "little")
        payload[12:16] = (4).to_bytes(4, "little")
        payload[16:20] = (5).to_bytes(4, "little")
        payload[20:22] = (1536).to_bytes(2, "little")
        payload[22:24] = (4096).to_bytes(2, "little")
        payload[24:28] = (100).to_bytes(4, "little")
        payload[28:32] = (99).to_bytes(4, "little")
        payload[32:36] = (19200).to_bytes(4, "little")
        payload[36:40] = (19008).to_bytes(4, "little")
        payload[40:44] = (100).to_bytes(4, "little")
        payload[44:48] = (19200).to_bytes(4, "little")
        payload[48:52] = (50).to_bytes(4, "little")
        payload[52:56] = (1234).to_bytes(4, "little")
        payload[56:60] = (1236).to_bytes(4, "little")
        payload[60:62] = (7).to_bytes(2, "little")
        payload[62] = 192

        report = utl01.parse_hid_queue_diagnostics(raw)
        self.assertTrue(report["queue_diagnostics_available"])
        self.assertTrue(report["first_discontinuity_available"])
        self.assertEqual(report["queued_packets"], 4)
        self.assertEqual(report["queue_high_water_packets"], 9)
        self.assertEqual(report["fifo_overflow_observations"], 5)
        self.assertEqual(report["fifo_high_water_bytes"], 1536)
        self.assertEqual(report["fifo_capacity_bytes"], 4096)
        self.assertEqual(report["enqueued_bytes"], 19200)
        self.assertEqual(report["dequeued_bytes"], 19008)
        self.assertEqual(report["playback_callback_bytes"], 19200)
        self.assertEqual(report["first_discontinuity_callback"], 50)
        self.assertEqual(report["first_discontinuity_expected"], 1234)
        self.assertEqual(report["first_discontinuity_received"], 1236)
        self.assertEqual(report["first_discontinuity_frame_offset"], 7)
        self.assertEqual(report["last_callback_byte_length"], 192)

    def test_feature_report_id3_rejects_wrong_id_version_length_and_reserved_flags(self):
        valid = bytearray(utl01.HID_QUEUE_DIAGNOSTICS_WIRE_BYTES)
        valid[0] = utl01.HID_QUEUE_DIAGNOSTICS_REPORT_ID
        valid[1] = utl01.HID_QUEUE_DIAGNOSTICS_VERSION
        for malformed in (
            bytes(valid[:-1]),
            bytes([2, *valid[1:]]),
            bytes([3, 9, *valid[2:]]),
            bytes([3, 1, 0x80, *valid[3:]]),
            bytes([3, 1, 0, 12, *valid[4:]]),
        ):
            with self.subTest(length=len(malformed), header=malformed[:4]):
                with self.assertRaises(ValueError):
                    utl01.parse_hid_queue_diagnostics(malformed)

    def test_hid_reader_requests_feature_report_id3_by_control_get_report(self):
        raw = bytearray(utl01.HID_QUEUE_DIAGNOSTICS_WIRE_BYTES)
        raw[0] = utl01.HID_QUEUE_DIAGNOSTICS_REPORT_ID
        raw[1] = utl01.HID_QUEUE_DIAGNOSTICS_VERSION
        raw[2] = 0x01

        class FeatureDevice:
            def __init__(self):
                self.request = None

            def open_path(self, _path):
                pass

            def get_feature_report(self, report_id, length):
                self.request = (report_id, length)
                return raw

            def close(self):
                pass

        device = FeatureDevice()

        class FeatureHidApi:
            @staticmethod
            def device():
                return device

        reader = utl01.HidStatusReader({"path": b"private-fake-hid-path"}, FeatureHidApi())
        result = reader.read_queue_diagnostics()
        reader.device.close()
        self.assertEqual(device.request, (3, 64))
        self.assertEqual(result["status"], "AVAILABLE")
        self.assertEqual(result["report_id"], 3)
        self.assertIn("control GET_REPORT", result["transport"])

    def test_callback_generates_exact_frames_and_pads_only_final_host_buffer(self):
        source = playback_probe.CallbackSource(start_sequence=0x0FFFFFFE, requested_frames=3)
        output = bytearray(5 * utl01.FRAME_BYTES)
        status = SimpleNamespace(output_underflow=False)
        self.assertTrue(source.render(output, 5, status))
        self.assertEqual(source.generated_frames, 3)
        self.assertEqual(source.callback_frames, 5)
        self.assertEqual(source.padding_frames, 2)
        self.assertEqual(bytes(output[:3 * utl01.FRAME_BYTES]), utl01.pcm_block(0x0FFFFFFE, 3))
        self.assertEqual(bytes(output[3 * utl01.FRAME_BYTES:]), b"\0" * (2 * utl01.FRAME_BYTES))

    def test_callback_counts_underflow_and_deadline_miss(self):
        source = playback_probe.CallbackSource(start_sequence=0, requested_frames=480)
        ticks = iter((0, 11_000_000))
        output = bytearray(480 * utl01.FRAME_BYTES)
        self.assertTrue(source.render(
            output, 480, SimpleNamespace(output_underflow=True), now_ns=lambda: next(ticks)
        ))
        self.assertEqual(source.output_underflow_callbacks, 1)
        self.assertEqual(source.deadline_misses, 1)

    def test_exact_output_and_firmware_callback_receipt_pass_with_generation_delta_above_one(self):
        with tempfile.TemporaryDirectory() as directory:
            args = trial_args(Path(directory))
            receipt = playback_probe.run_qualification(
                args,
                sd_module=FakeSoundDevice(),
                hid_module=FakeHidApi(),
                reader_factory=FakeStatusReader,
                identity_resolver=fake_binding,
                system_name="Windows",
            )
            self.assertEqual(receipt["verdict"], "PASS", receipt["reason"])
            self.assertEqual(receipt["firmware_queue_diagnostics"]["status"], "NOT-AVAILABLE")
            self.assertEqual(receipt["firmware_queue_diagnostics"]["verdict"], "INCONCLUSIVE")
            self.assertEqual(receipt["source"]["generated_frames"], 1001)
            self.assertEqual(receipt["host_callback"]["callback_frames_including_final_padding"], 1440)
            self.assertEqual(receipt["host_callback"]["final_callback_padding_frames"], 439)
            self.assertEqual(
                receipt["host_callback"]["callback_pcm_sha256"],
                receipt["source"]["pcm_sha256"],
            )
            trace = receipt["hid_status"]["generation_trace"]
            self.assertEqual(trace["generation_delta_from_baseline"], 7)
            self.assertTrue(receipt["pnp_binding"]["verified"])
            self.assertEqual(receipt["firmware_provenance"]["profile"], "utl01-target-v5-speaker-core1")
            self.assertEqual(len(receipt["firmware_provenance"]["sha256"]), 64)
            self.assertEqual(
                set(receipt["host_source_provenance"]),
                {"playback_probe.py", "utl01.py", "windows_identity.py", "requirements-windows.txt"},
            )
            self.assertNotIn(SERIAL, json.dumps(receipt))

    def test_portaudio_output_underflow_is_fail_not_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt = playback_probe.run_qualification(
                trial_args(Path(directory)),
                sd_module=FakeSoundDevice(underflow=True),
                hid_module=FakeHidApi(),
                reader_factory=FakeStatusReader,
                identity_resolver=fake_binding,
                system_name="Windows",
            )
            self.assertEqual(receipt["verdict"], "FAIL")
            self.assertEqual(receipt["host_callback"]["portaudio_output_underflow_callbacks"], 3)

    def test_queue_feature_counters_do_not_replace_existing_playback_fail_policy(self):
        previous = FakeStatusReader.queue_diagnostic_result
        FakeStatusReader.queue_diagnostic_result = {
            "status": "AVAILABLE",
            "verdict": "OBSERVED",
            "report_id": 3,
            "report": {"full_events": 2, "fifo_overflow_observations": 1},
        }
        try:
            with tempfile.TemporaryDirectory() as directory:
                receipt = playback_probe.run_qualification(
                    trial_args(Path(directory)),
                    sd_module=FakeSoundDevice(underflow=True),
                    hid_module=FakeHidApi(),
                    reader_factory=FakeStatusReader,
                    identity_resolver=fake_binding,
                    system_name="Windows",
                )
                self.assertEqual(receipt["verdict"], "FAIL")
                self.assertEqual(receipt["firmware_queue_diagnostics"]["status"], "AVAILABLE")
                self.assertEqual(receipt["firmware_queue_diagnostics"]["report"]["full_events"], 2)
                self.assertEqual(
                    receipt["firmware_queue_diagnostics"]["callback_generation_association"]["generation"],
                    47,
                )
            self.assertEqual(
                receipt["firmware_queue_diagnostics"]["callback_generation_association"][
                    "current_lifecycle_generation"
                ],
                49,
            )
        finally:
            FakeStatusReader.queue_diagnostic_result = previous

    def test_queue_feature_unavailable_reader_is_explicit_but_nonfatal(self):
        result = playback_probe._read_queue_diagnostics(object())
        self.assertEqual(result["status"], "NOT-AVAILABLE")
        self.assertEqual(result["verdict"], "INCONCLUSIVE")

        class IncorrectReader:
            @staticmethod
            def read_queue_diagnostics():
                return {"status": "NOT-AVAILABLE", "verdict": "OBSERVED"}

        normalized = playback_probe._read_queue_diagnostics(IncorrectReader())
        self.assertEqual(normalized["verdict"], "INCONCLUSIVE")

    def test_container_mismatch_is_rejected_without_exposing_ids(self):
        with self.assertRaises(windows_identity.IdentityMismatch):
            playback_probe.verify_output_hid_container_binding(
                17, b"private", object(),
                audio_identity_for_index=lambda _index: ("endpoint-private", "{11111111-1111-1111-1111-111111111111}"),
                hid_container_for_path=lambda _path: "{22222222-2222-2222-2222-222222222222}",
            )

    def test_container_match_returns_only_sanitized_identity_evidence(self):
        result = playback_probe.verify_output_hid_container_binding(
            17, b"private", object(),
            audio_identity_for_index=lambda _index: (
                "private-endpoint-id", "{11111111-1111-1111-1111-111111111111}"
            ),
            hid_container_for_path=lambda _path: "11111111-1111-1111-1111-111111111111",
        )
        self.assertTrue(result["verified"])
        self.assertEqual(result["binding_method"], "windows-pnp-container-id")
        self.assertNotIn("11111111", json.dumps(result))
        self.assertNotIn("private", json.dumps(result))

    def test_missing_hid_is_inconclusive_and_does_not_open_audio(self):
        class MissingHid:
            @staticmethod
            def enumerate(_vid, _pid):
                return []

        with tempfile.TemporaryDirectory() as directory:
            receipt = playback_probe.run_qualification(
                trial_args(Path(directory)),
                sd_module=FakeSoundDevice(),
                hid_module=MissingHid(),
                reader_factory=FakeStatusReader,
                identity_resolver=fake_binding,
                system_name="Windows",
            )
            self.assertEqual(receipt["verdict"], "INCONCLUSIVE")
            self.assertIn("HID interface", receipt["reason"])
            self.assertEqual(receipt["firmware_queue_diagnostics"]["status"], "NOT-AVAILABLE")
            self.assertEqual(receipt["firmware_queue_diagnostics"]["verdict"], "INCONCLUSIVE")
            self.assertFalse((Path(directory) / "source.wav").exists())


if __name__ == "__main__":
    unittest.main()
