#!/usr/bin/env python3
"""UTL-01 sequence generator, WASAPI recorder and PCM continuity oracle."""

from __future__ import annotations

import argparse
import array
import datetime as dt
import hashlib
import json
import math
import os
import platform
import queue
import random
import re
import struct
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Iterable

try:  # Supports both `python host/utl01.py` and package-based offline tests.
    from . import windows_identity
except ImportError:  # pragma: no cover - exercised by the direct CLI entry point
    import windows_identity

RATE = 48_000
CHANNELS = 2
SAMPLE_WIDTH = 2
FRAME_BYTES = CHANNELS * SAMPLE_WIDTH
SEQ_MASK = 0x0FFFFFFF
SEQ_MODULUS = 0x10000000
SEQ_HALF = 0x08000000
LANE_MASK = 0x3FFF
LANE_CENTER = 8192
MAX_STARTUP_SILENCE_FRAMES = RATE
REORDER_WINDOW_FRAMES = 256
USB_VID = 0x303A
USB_PID = 0x80FD
HID_USAGE_PAGE = 0xFF00
# hidapi reports the HID collection's interface string in product_string on
# Windows. The firmware's HID iInterface string is "UTL-01 diagnostics <serial>";
# the composite device's iProduct string is different.
HID_INTERFACE_STRING_PREFIX = "UTL-01 diagnostics "
HID_SERIAL_PATTERN = re.compile(r"UTL01-[0-9A-F]{12}")
HID_STATUS_REPORT_ID = 2
HID_STATUS_WIRE_BYTES = 64
HID_STATUS_VERSION = 1
HID_QUEUE_DIAGNOSTICS_REPORT_ID = 3
HID_QUEUE_DIAGNOSTICS_WIRE_BYTES = 64
HID_QUEUE_DIAGNOSTICS_VERSION = 1
HID_FLAG_ACTIVE = 1 << 0
HID_FLAG_SYNCHRONIZED = 1 << 1
HID_FLAG_SNAPSHOT_CURRENT = 1 << 2
HID_FLAG_CALLBACK_SEEN = 1 << 3
HID_FLAG_COUNTER_SATURATED = 1 << 4


def encode_frame(sequence: int) -> tuple[int, int]:
    sequence &= SEQ_MASK
    left = (sequence & LANE_MASK) - LANE_CENTER
    right_code = (sequence >> 14) & LANE_MASK
    right = right_code - LANE_CENTER
    if right >= 0:
        right += 1
    return left, right


def encode_pcm(sequence: int) -> bytes:
    return struct.pack("<hh", *encode_frame(sequence))


def parse_hid_playback_status(data: bytes | bytearray | memoryview) -> dict[str, int | bool]:
    raw = bytes(data)
    if len(raw) != HID_STATUS_WIRE_BYTES or raw[0] != HID_STATUS_REPORT_ID:
        raise ValueError("HID playback status must be report ID 2 with a 63-byte payload")
    payload = raw[1:]
    if payload[0] != HID_STATUS_VERSION:
        raise ValueError(f"unsupported HID playback status version {payload[0]}")
    flags = payload[1]
    if flags & 0xE0:
        raise ValueError("HID playback status has nonzero reserved flag bits")
    return {
        "version": payload[0],
        "flags": flags,
        "playback_active": bool(flags & HID_FLAG_ACTIVE),
        "tracker_synchronized": bool(flags & HID_FLAG_SYNCHRONIZED),
        "snapshot_matches_current_generation": bool(flags & HID_FLAG_SNAPSHOT_CURRENT),
        "callback_seen": bool(flags & HID_FLAG_CALLBACK_SEEN),
        "counter_saturated": bool(flags & HID_FLAG_COUNTER_SATURATED),
        "report_sequence": struct.unpack_from("<H", payload, 2)[0],
        "current_generation": struct.unpack_from("<I", payload, 4)[0],
        "snapshot_generation": struct.unpack_from("<I", payload, 8)[0],
        "uptime_ms": struct.unpack_from("<I", payload, 12)[0],
        "last_callback_uptime_ms": struct.unpack_from("<I", payload, 16)[0],
        "indexed_frames": struct.unpack_from("<I", payload, 20)[0],
        "wraps": struct.unpack_from("<I", payload, 24)[0],
        "first_sequence": struct.unpack_from("<I", payload, 28)[0],
        "last_sequence": struct.unpack_from("<I", payload, 32)[0],
        "startup_prefill_exceeded_frames": struct.unpack_from("<I", payload, 36)[0],
        "invalid_codeword_frames": struct.unpack_from("<I", payload, 40)[0],
        "sequence_mismatch_frames": struct.unpack_from("<I", payload, 44)[0],
        "missing_frames": struct.unpack_from("<I", payload, 48)[0],
        "duplicated_frames": struct.unpack_from("<I", payload, 52)[0],
        "reordered_frames": struct.unpack_from("<I", payload, 56)[0],
        "callback_budget_overruns": struct.unpack_from("<H", payload, 60)[0],
        "invalid_bytes": payload[62],
    }


def parse_hid_queue_diagnostics(data: bytes | bytearray | memoryview) -> dict[str, int | bool]:
    """Parse the on-demand vendor HID Feature report; this is diagnostic only."""
    raw = bytes(data)
    if len(raw) != HID_QUEUE_DIAGNOSTICS_WIRE_BYTES or raw[0] != HID_QUEUE_DIAGNOSTICS_REPORT_ID:
        raise ValueError("HID queue diagnostics must be report ID 3 with a 63-byte payload")
    payload = raw[1:]
    if payload[0] != HID_QUEUE_DIAGNOSTICS_VERSION:
        raise ValueError(f"unsupported HID queue diagnostics version {payload[0]}")
    flags = payload[1]
    if flags & 0xF0:
        raise ValueError("HID queue diagnostics has nonzero reserved flag bits")
    if payload[2] > 11 or payload[3] > 11:
        raise ValueError("HID queue diagnostics packet depth exceeds the pinned 11-slot queue")
    first_discontinuity = bool(flags & (1 << 1))
    return {
        "version": payload[0],
        "flags": flags,
        "queue_diagnostics_available": bool(flags & (1 << 0)),
        "first_discontinuity_available": first_discontinuity,
        "fifo_observation_available": bool(flags & (1 << 2)),
        "counter_saturated": bool(flags & (1 << 3)),
        "queued_packets": payload[2],
        "queue_high_water_packets": payload[3],
        "full_events": struct.unpack_from("<I", payload, 4)[0],
        "stale_packets": struct.unpack_from("<I", payload, 8)[0],
        "invalid_packets": struct.unpack_from("<I", payload, 12)[0],
        "fifo_overflow_observations": struct.unpack_from("<I", payload, 16)[0],
        "fifo_high_water_bytes": struct.unpack_from("<H", payload, 20)[0],
        "fifo_capacity_bytes": struct.unpack_from("<H", payload, 22)[0],
        "enqueued_packets": struct.unpack_from("<I", payload, 24)[0],
        "dequeued_packets": struct.unpack_from("<I", payload, 28)[0],
        "enqueued_bytes": struct.unpack_from("<I", payload, 32)[0],
        "dequeued_bytes": struct.unpack_from("<I", payload, 36)[0],
        "playback_callback_count": struct.unpack_from("<I", payload, 40)[0],
        "playback_callback_bytes": struct.unpack_from("<I", payload, 44)[0],
        "first_discontinuity_callback": struct.unpack_from("<I", payload, 48)[0],
        "first_discontinuity_expected": struct.unpack_from("<I", payload, 52)[0],
        "first_discontinuity_received": struct.unpack_from("<I", payload, 56)[0],
        "first_discontinuity_frame_offset": struct.unpack_from("<H", payload, 60)[0],
        "last_callback_byte_length": payload[62],
    }


def _u32_delta(new: int, old: int) -> int:
    return (new - old) & 0xFFFFFFFF


def _u16_advanced(new: int, old: int) -> bool:
    delta = (new - old) & 0xFFFF
    return 0 < delta < 0x8000


def _u32_forward_delta(new: int, old: int) -> int | None:
    delta = _u32_delta(new, old)
    return delta if 0 < delta < 0x80000000 else None


def _hid_generation_trace_entry(
    report: dict[str, int | bool] | None,
    origin_ns: int | None = None,
) -> dict[str, int | bool | float | None] | None:
    if report is None:
        return None
    fields = (
        "report_sequence", "playback_active", "current_generation",
        "snapshot_generation", "snapshot_matches_current_generation",
        "callback_seen", "counter_saturated", "indexed_frames", "wraps",
        "first_sequence", "last_sequence", "startup_prefill_exceeded_frames",
        "invalid_codeword_frames", "sequence_mismatch_frames", "missing_frames",
        "duplicated_frames", "reordered_frames", "callback_budget_overruns",
        "invalid_bytes", "uptime_ms", "last_callback_uptime_ms",
    )
    entry: dict[str, int | bool | float | None] = {
        key: report.get(key) for key in fields
    }
    received_ns = int(report.get("host_received_monotonic_ns", 0))
    entry["stream_offset_ms"] = (
        round((received_ns - origin_ns) / 1_000_000, 3)
        if origin_ns is not None and received_ns else None
    )
    return entry


def qualify_playback_callback_receipt(
    baseline: dict[str, int | bool] | None,
    reports: list[dict[str, int | bool]],
    *,
    source_start_sequence: int,
    source_frames: int,
    minimum_frames: int,
    stream_start_ns: int | None,
    stream_end_ns: int | None,
    device_serial: str | None,
    audio_hid_container_binding_verified: bool,
    report_overflow: bool = False,
    malformed_reports: int = 0,
    reader_error: str | None = None,
) -> dict[str, object]:
    """Qualify callback-level receipt; this is not proof of on-wire USB OUT success."""
    result: dict[str, object] = {
        "schema": "utl01-playback-callback-receipt-2",
        "verdict": "INCONCLUSIVE",
        "reason": "no playback diagnostic status was supplied",
        "device_selected": device_serial is not None,
        "device_identity": "redacted" if device_serial else None,
        "audio_hid_container_binding_verified": audio_hid_container_binding_verified,
        "reports_received": len(reports),
        "malformed_reports": malformed_reports,
        "report_buffer_overflow": report_overflow,
        "reader_error": reader_error,
        "evidence_scope": "fresh application playback-callback status; not on-wire USB transfer proof",
    }
    generation_trace: dict[str, object] = {
        "baseline": _hid_generation_trace_entry(baseline),
        "active_reports_observed": 0,
        "active_generations": [],
        "first_active": None,
        "last_active": None,
        "final": None,
        "generation_change_during_active": False,
    }

    def finish(verdict: str, reason: str, **fields: object) -> dict[str, object]:
        result["verdict"] = verdict
        result["reason"] = reason
        result["generation_trace"] = generation_trace
        result.update(fields)
        return result

    if baseline is None or not reports:
        return finish("INCONCLUSIVE", "fresh HID baseline and in-trial reports are unavailable")
    if stream_start_ns is None or stream_end_ns is None or stream_end_ns < stream_start_ns:
        return finish("INCONCLUSIVE", "audio stream start/end timing boundary is incomplete")
    if reader_error or report_overflow or malformed_reports:
        return finish("INCONCLUSIVE", "HID status reader reported an error, malformed report, or bounded-buffer overflow")
    if not audio_hid_container_binding_verified:
        return finish("INCONCLUSIVE", "selected WASAPI endpoints and diagnostic HID path lack a verified shared PnP container")
    if bool(baseline["playback_active"]):
        return finish("INCONCLUSIVE", "playback was already active before the measured stream")

    baseline_rx = int(baseline.get("host_received_monotonic_ns", 0))
    if not baseline_rx or baseline_rx >= stream_start_ns:
        return finish("INCONCLUSIVE", "HID baseline did not arrive before playback started")
    in_window = [
        report for report in reports
        if stream_start_ns <= int(report.get("host_received_monotonic_ns", 0)) <= stream_end_ns
    ]
    after = [report for report in reports
             if int(report.get("host_received_monotonic_ns", 0)) >= stream_end_ns]
    if not in_window or not after:
        return finish("INCONCLUSIVE", "fresh status reports do not bracket the playback stream")

    latest = after[-1]
    active_reports = [report for report in in_window if bool(report["playback_active"])]
    active_generations: list[int] = []
    for report in active_reports:
        generation_value = int(report["current_generation"])
        if not active_generations or generation_value != active_generations[-1]:
            active_generations.append(generation_value)
    generation_trace.update({
        "active_reports_observed": len(active_reports),
        "active_generations": active_generations,
        "first_active": _hid_generation_trace_entry(active_reports[0], stream_start_ns)
        if active_reports else None,
        "last_active": _hid_generation_trace_entry(active_reports[-1], stream_start_ns)
        if active_reports else None,
        "final": _hid_generation_trace_entry(latest, stream_start_ns),
        "generation_change_during_active": len(active_generations) > 1,
        "generation_delta_from_baseline": (
            _u32_forward_delta(active_generations[0], int(baseline["current_generation"]))
            if active_generations else None
        ),
        "generation_delta_after_stop": None,
    })
    if active_generations and not bool(latest["playback_active"]):
        generation_trace["generation_delta_after_stop"] = _u32_forward_delta(
            int(latest["current_generation"]), active_generations[0]
        )
    if not _u16_advanced(int(latest["report_sequence"]), int(baseline["report_sequence"])):
        return finish("INCONCLUSIVE", "HID report sequence did not advance from the fresh baseline")
    if _u32_delta(int(latest["uptime_ms"]), int(baseline["uptime_ms"])) == 0:
        return finish("INCONCLUSIVE", "device uptime did not advance between status samples")

    if not active_reports:
        return finish("INCONCLUSIVE", "device never reported the selected playback interface active")
    if len(active_generations) != 1:
        return finish("FAIL", "playback lifecycle generation changed during the measured window")
    generation = active_generations[0]
    generation_delta = _u32_forward_delta(
        generation, int(baseline["current_generation"])
    )
    if generation_delta is None:
        return finish("INCONCLUSIVE", "active playback generation did not advance from the fresh baseline")
    matching = [report for report in active_reports
                if bool(report["snapshot_matches_current_generation"])
                and int(report["snapshot_generation"]) == generation
                and bool(report["callback_seen"])]
    if not matching:
        return finish("INCONCLUSIVE", "no playback callback snapshot matched the active stream generation")
    if int(latest["snapshot_generation"]) != generation:
        return finish("INCONCLUSIVE", "final status contains a stale playback snapshot")
    if bool(latest["playback_active"]):
        if int(latest["current_generation"]) != generation or not bool(latest["snapshot_matches_current_generation"]):
            return finish("FAIL", "active final status does not match the current playback generation")
    elif _u32_forward_delta(int(latest["current_generation"]), generation) is None:
        return finish("INCONCLUSIVE", "stopped playback status did not advance beyond the active generation")

    active_latest = matching[-1]
    callback_age_ms = _u32_delta(
        int(active_latest["uptime_ms"]), int(active_latest["last_callback_uptime_ms"])
    )
    if callback_age_ms > 250:
        return finish("FAIL", "playback callback status became stale while the interface was active",
                      callback_age_ms=callback_age_ms, generation=generation)

    if bool(latest["counter_saturated"]):
        return finish("INCONCLUSIVE", "firmware status counters saturated and cannot prove exact counts",
                      generation=generation)
    errors = {key: int(latest[key]) for key in (
        "startup_prefill_exceeded_frames", "invalid_codeword_frames",
        "sequence_mismatch_frames", "missing_frames", "duplicated_frames",
        "reordered_frames", "callback_budget_overruns", "invalid_bytes",
    )}
    if any(errors.values()):
        return finish("FAIL", "firmware playback callback reported sequence, alignment, or deadline errors",
                      generation=generation, errors=errors)

    if source_frames <= 0 or source_frames > SEQ_MODULUS:
        return finish("INCONCLUSIVE", "source frame count is outside the supported sequence window",
                      generation=generation)
    minimum = min(source_frames, max(1, minimum_frames))
    indexed = int(latest["indexed_frames"])
    expected_first = source_start_sequence & SEQ_MASK
    expected_last = (expected_first + source_frames - 1) & SEQ_MASK
    first = int(latest["first_sequence"])
    last = int(latest["last_sequence"])
    wraps = int(latest["wraps"])
    span = wraps * SEQ_MODULUS + last - first + 1
    if indexed < minimum:
        return finish("FAIL", "firmware callback saw fewer indexed frames than the declared minimum",
                      generation=generation, indexed_frames=indexed, minimum_frames=minimum)
    if (first != expected_first or last != expected_last or indexed != source_frames
            or span != indexed):
        return finish("FAIL", "firmware callback sequence bounds/count differ from the transmitted WAV",
                      generation=generation, indexed_frames=indexed,
                      expected_source_frames=source_frames, first_sequence=first,
                      expected_first_sequence=expected_first, last_sequence=last,
                      expected_last_sequence=expected_last, wraps=wraps,
                      sequence_span_frames=span)
    return finish("PASS", "fresh callback-level status confirms every indexed source frame was accepted",
                  generation=generation, generation_delta_from_baseline=generation_delta,
                  indexed_frames=indexed, first_sequence=first,
                  last_sequence=last, wraps=wraps, callback_age_ms=callback_age_ms,
                  firmware_errors=errors)


def _load_hid():
    try:
        import hid
    except ImportError as error:
        raise RuntimeError(
            "HID playback status needs the pinned dependency: "
            "python -m pip install -r host/requirements-windows.txt"
        ) from error
    return hid


def _redact_serial_text(value: object) -> str:
    return re.sub(r"UTL01-[0-9A-F]{12}", "UTL01-[REDACTED]", str(value), flags=re.IGNORECASE)


def _safe_audio_device_info(info: dict[str, object] | None) -> dict[str, object] | None:
    if info is None:
        return None
    safe = dict(info)
    if "name" in safe:
        safe["name"] = _redact_serial_text(safe["name"])
    return safe


def _safe_hid_device_info(info: dict[str, object] | None) -> dict[str, object] | None:
    if info is None:
        return None
    return {
        "product_family": HID_INTERFACE_STRING_PREFIX.rstrip(),
        "usage_page": info.get("usage_page"),
        "usage": info.get("usage"),
        "device_selected": bool(info.get("serial")),
        "device_identity": "redacted" if info.get("serial") else None,
    }


def enumerate_diagnostic_devices(hid_module=None) -> list[dict[str, object]]:
    hid_module = hid_module or _load_hid()
    devices = []
    for item in hid_module.enumerate(USB_VID, USB_PID):
        serial = str(item.get("serial_number") or "")
        product = str(item.get("product_string") or "")
        if (item.get("usage_page") != HID_USAGE_PAGE
                or product != HID_INTERFACE_STRING_PREFIX + serial
                or not HID_SERIAL_PATTERN.fullmatch(serial)):
            continue
        devices.append({
            "serial": serial,
            "product": item.get("product_string"),
            "usage_page": item.get("usage_page"),
            "usage": item.get("usage"),
            "path": item.get("path"),
        })
    return devices


class HidStatusReader:
    """Bounded, background-only reader for the optional diagnostic HID endpoint."""

    def __init__(self, device_info: dict[str, object], hid_module=None):
        hid_module = hid_module or _load_hid()
        self.device = hid_module.device()
        self.device.open_path(device_info["path"])
        self.device_info = device_info
        self.stop_event = threading.Event()
        self.first_report_event = threading.Event()
        self.lock = threading.Lock()
        self.device_io_lock = threading.Lock()
        self.reports: list[dict[str, int | bool]] = []
        self.malformed_reports = 0
        self.reader_error: str | None = None
        self.report_buffer_overflow = False
        self.thread = threading.Thread(target=self._run, name="utl01-hid-status", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def _run(self) -> None:
        while not self.stop_event.is_set():
            try:
                with self.device_io_lock:
                    data = self.device.read(HID_STATUS_WIRE_BYTES, timeout_ms=100)
            except Exception as error:
                with self.lock:
                    if not self.stop_event.is_set():
                        self.reader_error = f"{type(error).__name__}: {error}"
                return
            if not data:
                continue
            try:
                status = parse_hid_playback_status(data)
            except (TypeError, ValueError, struct.error):
                with self.lock:
                    self.malformed_reports += 1
                continue
            status["host_received_monotonic_ns"] = time.perf_counter_ns()
            with self.lock:
                if len(self.reports) < 65536:
                    self.reports.append(status)
                else:
                    self.report_buffer_overflow = True
                self.first_report_event.set()

    def wait_for_report(self, timeout_seconds: float) -> bool:
        return self.first_report_event.wait(timeout_seconds)

    def wait_for_after(self, monotonic_ns: int, timeout_seconds: float) -> bool:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            with self.lock:
                if self.reports and int(self.reports[-1]["host_received_monotonic_ns"]) >= monotonic_ns:
                    return True
                if self.reader_error:
                    return False
            time.sleep(0.02)
        return False

    def read_status_control(self) -> dict[str, int | bool]:
        """Issue a synchronous control GET_REPORT for Report 2 on this handle."""
        getter = getattr(self.device, "get_input_report", None)
        if not callable(getter):
            raise RuntimeError("HIDAPI does not expose control GET_REPORT for input reports")
        with self.device_io_lock:
            raw = getter(HID_STATUS_REPORT_ID, HID_STATUS_WIRE_BYTES)
        status = parse_hid_playback_status(raw)
        status["host_received_monotonic_ns"] = time.perf_counter_ns()
        return status

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            reports = [dict(report) for report in self.reports]
            return {
                "reports": reports,
                "malformed_reports": self.malformed_reports,
                "reader_error": self.reader_error,
                "report_buffer_overflow": self.report_buffer_overflow,
                "reports_received": len(reports),
            }

    def read_queue_diagnostics(self) -> dict[str, object]:
        """Request HID Feature report ID 3 once over the control endpoint."""
        getter = getattr(self.device, "get_feature_report", None)
        if not callable(getter):
            return {
                "status": "NOT-AVAILABLE",
                "verdict": "INCONCLUSIVE",
                "reason": "HIDAPI does not expose control GET_REPORT for this device handle",
            }
        try:
            # Serialize HIDAPI calls on the same handle; the interrupt reader
            # resumes immediately after the bounded feature transfer completes.
            with self.device_io_lock:
                raw = getter(HID_QUEUE_DIAGNOSTICS_REPORT_ID,
                             HID_QUEUE_DIAGNOSTICS_WIRE_BYTES)
            report = parse_hid_queue_diagnostics(raw)
        except Exception as error:
            return {
                "status": "NOT-AVAILABLE",
                "verdict": "INCONCLUSIVE",
                "reason_type": type(error).__name__,
                "reason": "control Feature GET_REPORT failed or returned an invalid ID 3 payload",
            }
        return {
            "status": "AVAILABLE" if report["queue_diagnostics_available"] else "NOT-AVAILABLE",
            "verdict": "OBSERVED" if report["queue_diagnostics_available"] else "INCONCLUSIVE",
            "report_id": HID_QUEUE_DIAGNOSTICS_REPORT_ID,
            "transport": "HID control GET_REPORT Feature; no periodic interrupt traffic",
            "report": report,
            "host_received_monotonic_ns": time.perf_counter_ns(),
        }

    def close(self) -> None:
        self.stop_event.set()
        self.thread.join(timeout=1.0)
        self.device.close()


def command_diagnostics(args: argparse.Namespace) -> int:
    devices = enumerate_diagnostic_devices()
    if args.serial is None:
        print(json.dumps([
            {key: value for key, value in item.items() if key != "path"}
            for item in devices
        ], indent=2))
        return 0
    matches = [item for item in devices if item["serial"] == args.serial]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one UTL-01 HID device with serial {args.serial!r}; found {len(matches)}")
    reader = HidStatusReader(matches[0])
    try:
        reader.start()
        if not reader.wait_for_report(2.0):
            raise RuntimeError("no valid HID status report arrived within 2 seconds")
        status = reader.snapshot()
        reports = status.pop("reports")
        status["latest_report"] = reports[-1]
        status["device"] = {key: value for key, value in matches[0].items() if key != "path"}
        print(json.dumps(status, indent=2))
        return 0
    finally:
        reader.close()


def decode_frame(left: int, right: int) -> int | None:
    """Decode only canonical lanes; None marks exact silence or corruption."""
    if not (-LANE_CENTER <= left <= LANE_CENTER - 1):
        return None
    if not (-LANE_CENTER <= right <= LANE_CENTER) or right == 0:
        return None
    left_code = left + LANE_CENTER
    right_code = right + LANE_CENTER if right < 0 else right + LANE_CENTER - 1
    return left_code | (right_code << 14)


def pcm_block(first_sequence: int, frames: int) -> bytes:
    return b"".join(encode_pcm(first_sequence + offset) for offset in range(frames))


class SequenceAnalyzer:
    """Incremental, bounded-memory continuity tracker for interleaved PCM16."""

    def __init__(self) -> None:
        self.frames = 0
        self.indexed_frames = 0
        self.startup_silence_frames = 0
        self.startup_prefill_exceeded_frames = 0
        self.invalid_codeword_frames = 0
        self.sequence_mismatch_frames = 0
        self.forward_gap_frames = 0
        self.late_arrival_frames = 0
        self.missing_frames = 0
        self.duplicated_frames = 0
        self.reordered_frames = 0
        self.wraps = 0
        self.first_sequence: int | None = None
        self.last_sequence: int | None = None
        self.expected_sequence: int | None = None
        self.pending_gap_sequences: list[int | None] = [None] * REORDER_WINDOW_FRAMES
        self.seen_sequences: list[int | None] = [None] * REORDER_WINDOW_FRAMES
        self.peak = 0
        self.sum_squares = 0

    def update(self, pcm: bytes | bytearray | memoryview) -> None:
        if len(pcm) % FRAME_BYTES:
            raise ValueError("PCM byte count is not aligned to a stereo PCM16 frame")
        for left, right in struct.iter_unpack("<hh", pcm):
            self.frames += 1
            self.peak = max(self.peak, abs(left), abs(right))
            self.sum_squares += left * left + right * right
            sequence = decode_frame(left, right)
            if sequence is None:
                if self.expected_sequence is None and left == 0 and right == 0:
                    if self.startup_silence_frames < MAX_STARTUP_SILENCE_FRAMES:
                        self.startup_silence_frames += 1
                    else:
                        self.startup_prefill_exceeded_frames += 1
                        self.invalid_codeword_frames += 1
                else:
                    self.invalid_codeword_frames += 1
                    if self.expected_sequence is not None:
                        self.sequence_mismatch_frames += 1
                        self.expected_sequence = (self.expected_sequence + 1) & SEQ_MASK
                continue

            self.indexed_frames += 1
            if self.expected_sequence is None:
                self.first_sequence = sequence
                self.last_sequence = sequence
                self.expected_sequence = (sequence + 1) & SEQ_MASK
                self.seen_sequences[sequence % REORDER_WINDOW_FRAMES] = sequence
                continue

            forward = (sequence - self.expected_sequence) & SEQ_MASK
            if forward == 0:
                if self.last_sequence is not None and sequence < self.last_sequence:
                    self.wraps += 1
                self.last_sequence = sequence
                self.expected_sequence = (sequence + 1) & SEQ_MASK
                self.seen_sequences[sequence % REORDER_WINDOW_FRAMES] = sequence
            elif forward < SEQ_HALF:
                self.sequence_mismatch_frames += 1
                self.forward_gap_frames += forward
                self.missing_frames += forward
                first_pending = max(0, forward - REORDER_WINDOW_FRAMES)
                for offset in range(first_pending, forward):
                    missing_sequence = (self.expected_sequence + offset) & SEQ_MASK
                    self.pending_gap_sequences[missing_sequence % REORDER_WINDOW_FRAMES] = missing_sequence
                if self.last_sequence is not None and sequence < self.last_sequence:
                    self.wraps += 1
                self.last_sequence = sequence
                self.expected_sequence = (sequence + 1) & SEQ_MASK
                self.seen_sequences[sequence % REORDER_WINDOW_FRAMES] = sequence
            else:
                self.sequence_mismatch_frames += 1
                backward = (self.expected_sequence - sequence) & SEQ_MASK
                if backward < REORDER_WINDOW_FRAMES:
                    slot = sequence % REORDER_WINDOW_FRAMES
                    if self.seen_sequences[slot] == sequence:
                        self.duplicated_frames += 1
                    else:
                        self.reordered_frames += 1
                        if self.pending_gap_sequences[slot] == sequence:
                            self.pending_gap_sequences[slot] = None
                            if self.missing_frames:
                                self.missing_frames -= 1
                            self.late_arrival_frames += 1
                        self.seen_sequences[slot] = sequence
                else:
                    self.reordered_frames += 1

    def result(
        self,
        minimum_frames: int = 1,
        *,
        expected_first_sequence: int | None = None,
        expected_sequence_frames: int | None = None,
        maximum_startup_silence_frames: int | None = None,
        stop_boundary_tolerance_frames: int = 0,
        post_window_tolerance_frames: int = 0,
    ) -> dict[str, object]:
        if expected_first_sequence is not None and not 0 <= expected_first_sequence <= SEQ_MASK:
            raise ValueError("expected first sequence must fit the 28-bit sequence field")
        if expected_sequence_frames is not None and expected_sequence_frames <= 0:
            raise ValueError("expected sequence frame count must be positive")
        if maximum_startup_silence_frames is not None and maximum_startup_silence_frames < 0:
            raise ValueError("maximum startup silence must not be negative")
        if stop_boundary_tolerance_frames < 0:
            raise ValueError("stop boundary tolerance must not be negative")
        if post_window_tolerance_frames < 0:
            raise ValueError("post-window tolerance must not be negative")

        boundary_errors: list[str] = []
        missing_prefix_frames = 0
        unexpected_prefix_frames = 0
        missing_suffix_frames = 0
        unexpected_suffix_frames = 0
        tolerated_stop_shortfall_frames = 0
        tolerated_post_window_frames = 0
        boundary_first = expected_first_sequence
        if boundary_first is None and expected_sequence_frames is not None:
            boundary_first = self.first_sequence
        expected_last = None
        if expected_sequence_frames is not None and boundary_first is not None:
            expected_last = (boundary_first + expected_sequence_frames - 1) & SEQ_MASK

        if expected_first_sequence is not None:
            if self.first_sequence is None:
                boundary_errors.append("no indexed frame was observed at the expected sequence start")
            elif self.first_sequence != expected_first_sequence:
                after_expected = (self.first_sequence - expected_first_sequence) & SEQ_MASK
                if after_expected < SEQ_HALF:
                    missing_prefix_frames = after_expected
                    boundary_errors.append(
                        f"capture starts {after_expected} frame(s) after expected sequence "
                        f"{expected_first_sequence}"
                    )
                else:
                    unexpected_prefix_frames = (expected_first_sequence - self.first_sequence) & SEQ_MASK
                    boundary_errors.append(
                        f"capture starts before expected sequence {expected_first_sequence}"
                    )

        if expected_last is not None:
            if self.last_sequence is None:
                boundary_errors.append("no indexed frame was observed at the expected sequence end")
            elif self.last_sequence != expected_last:
                after_expected = (self.last_sequence - expected_last) & SEQ_MASK
                if after_expected < SEQ_HALF:
                    unexpected_suffix_frames = after_expected
                    if after_expected <= post_window_tolerance_frames:
                        tolerated_post_window_frames = after_expected
                    else:
                        boundary_errors.append(
                            f"capture ends {after_expected} frame(s) after expected sequence "
                            f"{expected_last}"
                        )
                else:
                    missing_suffix_frames = (expected_last - self.last_sequence) & SEQ_MASK
                    if missing_suffix_frames <= stop_boundary_tolerance_frames:
                        tolerated_stop_shortfall_frames = missing_suffix_frames
                    else:
                        boundary_errors.append(
                            f"capture ends before expected sequence {expected_last}"
                        )

        if (maximum_startup_silence_frames is not None
                and self.startup_silence_frames > maximum_startup_silence_frames):
            boundary_errors.append(
                f"startup silence {self.startup_silence_frames} exceeds declared limit "
                f"{maximum_startup_silence_frames} frames"
            )

        rms = math.sqrt(self.sum_squares / (self.frames * CHANNELS)) if self.frames else 0.0
        errors = (
            self.sequence_mismatch_frames + self.missing_frames
            + self.duplicated_frames + self.reordered_frames
            + self.invalid_codeword_frames + self.startup_prefill_exceeded_frames
        )
        if errors or boundary_errors:
            verdict = "FAIL"
            reasons = list(boundary_errors)
            if errors:
                reasons.append("sequence or PCM integrity errors were observed")
            reason = "; ".join(reasons)
        elif self.indexed_frames == 0 and self.frames:
            verdict = "FAIL"
            reason = "capture contains no indexed sequence frames"
        elif self.indexed_frames < minimum_frames:
            verdict = "INCONCLUSIVE"
            reason = f"capture has {self.indexed_frames} indexed frames; {minimum_frames} required"
        elif self.frames == 0:
            verdict = "FAIL"
            reason = "capture contains no frames"
        else:
            verdict = "PASS"
            reason = "all captured frames form a valid contiguous indexed sequence"
            if tolerated_stop_shortfall_frames:
                reason += (
                    f"; {tolerated_stop_shortfall_frames} final frame(s) are within the "
                    f"declared {stop_boundary_tolerance_frames}-frame stop boundary"
                )
            if tolerated_post_window_frames:
                reason += (
                    f"; {tolerated_post_window_frames} post-window frame(s) are within the "
                    f"declared {post_window_tolerance_frames}-frame recorder-drain boundary"
                )
        return {
            "verdict": verdict,
            "reason": reason,
            "frames": self.frames,
            "indexed_sequence_frames": self.indexed_frames,
            "startup_silence_frames": self.startup_silence_frames,
            "startup_prefill_exceeded_frames": self.startup_prefill_exceeded_frames,
            "invalid_codeword_frames": self.invalid_codeword_frames,
            "sequence_mismatch_frames": self.sequence_mismatch_frames,
            "forward_gap_frames": self.forward_gap_frames,
            "late_arrival_frames": self.late_arrival_frames,
            "missing_frames": self.missing_frames,
            "duplicated_frames": self.duplicated_frames,
            "reordered_frames": self.reordered_frames,
            "sequence_wraps": self.wraps,
            "first_sequence": self.first_sequence,
            "last_sequence": self.last_sequence,
            "sequence_boundary_check": {
                "expected_first_sequence": expected_first_sequence,
                "expected_sequence_frames": expected_sequence_frames,
                "expected_last_sequence": expected_last,
                "observed_first_sequence": self.first_sequence,
                "observed_last_sequence": self.last_sequence,
                "maximum_startup_silence_frames": maximum_startup_silence_frames,
                "stop_boundary_tolerance_frames": stop_boundary_tolerance_frames,
                "post_window_tolerance_frames": post_window_tolerance_frames,
                "missing_prefix_frames": missing_prefix_frames,
                "unexpected_prefix_frames": unexpected_prefix_frames,
                "missing_suffix_frames": missing_suffix_frames,
                "unexpected_suffix_frames": unexpected_suffix_frames,
                "tolerated_stop_shortfall_frames": tolerated_stop_shortfall_frames,
                "tolerated_post_window_frames": tolerated_post_window_frames,
                "exact_match": not boundary_errors and tolerated_stop_shortfall_frames == 0
                and tolerated_post_window_frames == 0,
                "matches": not boundary_errors,
                "errors": boundary_errors,
            } if expected_first_sequence is not None or expected_sequence_frames is not None else None,
            "peak_pcm16": self.peak,
            "rms_pcm16": round(rms, 6),
        }


def write_sequence_wave(path: Path, frames: int, first_sequence: int = 0, chunk_frames: int = 4096) -> str:
    if frames <= 0:
        raise ValueError("frames must be positive")
    if chunk_frames <= 0:
        raise ValueError("chunk_frames must be positive")
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with wave.open(str(path), "wb") as output:
        output.setnchannels(CHANNELS)
        output.setsampwidth(SAMPLE_WIDTH)
        output.setframerate(RATE)
        position = 0
        while position < frames:
            count = min(chunk_frames, frames - position)
            block = pcm_block(first_sequence + position, count)
            output.writeframesraw(block)
            digest.update(block)
            position += count
    return digest.hexdigest()


def _riff_data_layout(
    path: Path,
) -> tuple[int | None, int | None, int | None, dict[str, int | str] | None, list[str]]:
    """Parse one supported PCM format and the single RIFF data chunk."""
    errors: list[str] = []
    try:
        file_size = path.stat().st_size
        with path.open("rb") as stream:
            header = stream.read(12)
            if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"WAVE":
                return None, None, None, None, ["invalid or unsupported RIFF/WAVE header"]
            riff_size = struct.unpack_from("<I", header, 4)[0]
            riff_end = riff_size + 8
            if riff_end != file_size:
                errors.append(f"RIFF declares {riff_end} bytes but file contains {file_size}")
            limit = min(riff_end, file_size)
            position = 12
            data_offset = None
            data_size = None
            declared_data_size = None
            fmt_info: dict[str, int | str] | None = None
            fmt_seen = False
            while position + 8 <= limit:
                stream.seek(position)
                chunk_header = stream.read(8)
                if len(chunk_header) != 8:
                    errors.append("truncated RIFF chunk header")
                    break
                chunk_id = chunk_header[:4]
                chunk_size = struct.unpack_from("<I", chunk_header, 4)[0]
                payload = position + 8
                available = max(0, min(chunk_size, file_size - payload, limit - payload))
                if available != chunk_size:
                    errors.append(f"truncated {chunk_id.decode('ascii', 'replace')} chunk")
                if chunk_id == b"fmt ":
                    if fmt_seen:
                        errors.append("multiple WAV fmt chunks are not supported")
                    fmt_seen = True
                    if available < 16:
                        errors.append("WAV fmt chunk is shorter than the WAVEFORMAT base")
                    elif fmt_info is None:
                        stream.seek(payload)
                        # The accepted base and extensible PCM layouts use at
                        # most 40 bytes; do not allocate an attacker-sized fmt chunk.
                        fmt = stream.read(min(available, 40))
                        tag, channels, rate, byte_rate, block_align, bits = struct.unpack_from(
                            "<HHIIHH", fmt, 0
                        )
                        fmt_info = {
                            "format_tag": tag,
                            "channels": channels,
                            "sample_rate_hz": rate,
                            "byte_rate": byte_rate,
                            "block_align": block_align,
                            "container_bits_per_sample": bits,
                            "format": "classic PCM" if tag == 1 else "unsupported",
                        }
                        if tag == 0xFFFE:
                            fmt_info["format"] = "WAVE_FORMAT_EXTENSIBLE"
                            if chunk_size < 40 or available < 40:
                                errors.append("WAVE_FORMAT_EXTENSIBLE fmt chunk is shorter than 40 bytes")
                            else:
                                extension_size, valid_bits, channel_mask = struct.unpack_from("<HHI", fmt, 16)
                                subformat = fmt[24:40]
                                fmt_info.update(
                                    valid_bits_per_sample=valid_bits,
                                    channel_mask=channel_mask,
                                    extensible_subformat=subformat.hex(),
                                )
                                if extension_size < 22 or 18 + extension_size != chunk_size:
                                    errors.append("WAVE_FORMAT_EXTENSIBLE extension size disagrees with fmt chunk")
                                if subformat != bytes.fromhex("0100000000001000800000aa00389b71"):
                                    errors.append("WAVE_FORMAT_EXTENSIBLE subtype must be integer PCM")
                                if valid_bits != 16:
                                    errors.append("WAVE_FORMAT_EXTENSIBLE valid bits must be 16")
                                if channel_mask not in (0, 0x00000003):
                                    errors.append("WAVE_FORMAT_EXTENSIBLE channel mask must be stereo FL/FR or unspecified")
                        elif tag == 1:
                            if chunk_size == 18 and available >= 18:
                                extension_size = struct.unpack_from("<H", fmt, 16)[0]
                                if extension_size != 0:
                                    errors.append("classic PCM WAVEFORMATEX extension must be empty")
                            elif chunk_size != 16:
                                errors.append("classic PCM fmt chunk must be 16 bytes or empty-extension WAVEFORMATEX")
                        else:
                            errors.append(f"WAV format tag is {tag}; integer PCM is required")

                        if channels != CHANNELS:
                            errors.append(f"WAV fmt declares {channels} channels; stereo is required")
                        if rate != RATE:
                            errors.append(f"WAV fmt declares {rate} Hz; {RATE} Hz is required")
                        expected_byte_rate = RATE * FRAME_BYTES
                        if byte_rate != expected_byte_rate:
                            errors.append(
                                f"WAV fmt byte rate is {byte_rate}; {expected_byte_rate} bytes/second is required"
                            )
                        if block_align != FRAME_BYTES:
                            errors.append(f"WAV fmt block alignment is {block_align}; {FRAME_BYTES} is required")
                        if bits != 16:
                            errors.append(f"WAV fmt declares {bits}-bit samples; PCM16 is required")
                elif chunk_id == b"data":
                    if fmt_info is None:
                        errors.append("WAV data chunk appears before its fmt chunk")
                    if data_offset is not None:
                        errors.append("multiple WAV data chunks are not supported")
                    else:
                        data_offset = payload
                        data_size = available
                        declared_data_size = chunk_size
                position = payload + chunk_size + (chunk_size & 1)
                if position > limit:
                    break
            if position != riff_end:
                errors.append("RIFF chunk layout does not end at the declared boundary")
            if fmt_info is None:
                errors.append("WAV fmt chunk is missing")
            if data_offset is None or data_size is None:
                errors.append("WAV data chunk is missing")
            return data_offset, data_size, declared_data_size, fmt_info, errors
    except OSError as error:
        return None, None, None, None, [f"cannot read WAV: {error}"]


def analyze_wave(
    path: Path,
    minimum_frames: int,
    *,
    expected_first_sequence: int | None = None,
    expected_sequence_frames: int | None = None,
    maximum_startup_silence_frames: int | None = None,
    stop_boundary_tolerance_frames: int = 0,
    post_window_tolerance_frames: int = 0,
) -> dict[str, object]:
    tracker = SequenceAnalyzer()
    structural_errors: list[str] = []
    declared_frames = 0
    actual_bytes = 0
    data_offset, data_size, declared_data_size, fmt_info, layout_errors = _riff_data_layout(path)
    structural_errors.extend(layout_errors)
    if declared_data_size is not None:
        declared_frames = declared_data_size // FRAME_BYTES
        if declared_data_size % FRAME_BYTES:
            structural_errors.append("WAV data chunk ends with a partial stereo frame")
    if data_offset is not None and data_size is not None:
        with path.open("rb") as pcm_file:
            pcm_file.seek(data_offset)
            remaining_bytes = data_size
            while remaining_bytes:
                data = pcm_file.read(min(32768, remaining_bytes))
                if not data:
                    break
                actual_bytes += len(data)
                complete_bytes = len(data) - (len(data) % FRAME_BYTES)
                if complete_bytes:
                    tracker.update(data[:complete_bytes])
                if complete_bytes != len(data):
                    structural_errors.append("capture ends with a partial stereo frame")
                remaining_bytes -= len(data)

    if declared_data_size is not None and actual_bytes != declared_data_size:
        structural_errors.append(
            f"WAV data chunk declares {declared_data_size} bytes but contains {actual_bytes}"
        )

    actual_frames = actual_bytes // FRAME_BYTES
    if actual_frames != declared_frames:
        structural_errors.append(f"WAV declares {declared_frames} frames but contains {actual_frames}")
    result = tracker.result(
        minimum_frames,
        expected_first_sequence=expected_first_sequence,
        expected_sequence_frames=expected_sequence_frames,
        maximum_startup_silence_frames=maximum_startup_silence_frames,
        stop_boundary_tolerance_frames=stop_boundary_tolerance_frames,
        post_window_tolerance_frames=post_window_tolerance_frames,
    )
    result.update(
        {
            "path": path.name,
            "sample_rate_hz": RATE,
            "channels": CHANNELS,
            "sample_format": "signed PCM16 little-endian",
            "wave_format": fmt_info,
            "declared_frames": declared_frames,
            "structural_errors": structural_errors,
        }
    )
    if structural_errors:
        result["verdict"] = "FAIL"
        result["reason"] = "; ".join(structural_errors)
    return result


def _paths_alias(first: Path, second: Path) -> bool:
    """Detect identical paths and existing hard links before writing evidence."""
    first = Path(first)
    second = Path(second)
    if os.path.normcase(str(first.resolve(strict=False))) == os.path.normcase(
        str(second.resolve(strict=False))
    ):
        return True
    try:
        return first.exists() and second.exists() and os.path.samefile(first, second)
    except OSError:
        return False


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _record_firmware_provenance(args: argparse.Namespace) -> dict[str, str]:
    profile = str(getattr(args, "firmware_profile", ""))
    firmware_sha256 = str(getattr(args, "firmware_sha256", ""))
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", profile):
        raise ValueError(
            "record requires --firmware-profile as a short identifier using letters, digits, dot, underscore, plus or dash"
        )
    if not re.fullmatch(r"[0-9a-fA-F]{64}", firmware_sha256):
        raise ValueError("record requires --firmware-sha256 with exactly 64 hexadecimal characters")
    return {"profile": profile, "application_sha256": firmware_sha256.lower()}


def _host_source_provenance() -> dict[str, object]:
    """Hash the exact host evaluator and pinned runtime requirements for live receipts."""
    host_dir = Path(__file__).resolve().parent
    paths = {
        "utl01.py": Path(__file__),
        "windows_identity.py": host_dir / "windows_identity.py",
        "requirements-windows.txt": host_dir / "requirements-windows.txt",
    }
    receipt: dict[str, object] = {}
    for name, path in paths.items():
        try:
            data = path.read_bytes()
            receipt[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        except OSError:
            raise RuntimeError(f"cannot fingerprint required host input {name}") from None
    return receipt


def _load_sounddevice():
    try:
        import sounddevice as sd
    except ImportError as error:
        raise RuntimeError(
            "Live WASAPI capture needs the pinned host dependency: "
            "python -m pip install -r host/requirements-windows.txt"
        ) from error
    return sd


def list_devices() -> int:
    sd = _load_sounddevice()
    hostapis = sd.query_hostapis()
    devices = sd.query_devices()
    rows = []
    for index, device in enumerate(devices):
        rows.append(
            {
                "index": index,
                "name": device["name"],
                "host_api": hostapis[device["hostapi"]]["name"],
                "max_input_channels": device["max_input_channels"],
                "max_output_channels": device["max_output_channels"],
                "default_samplerate": device["default_samplerate"],
            }
        )
    print(json.dumps(rows, indent=2))
    return 0


def _device_info(sd, index: int, direction: str) -> dict[str, object]:
    info = sd.query_devices(index)
    host_api = sd.query_hostapis(info["hostapi"])["name"]
    maximum = int(info["max_input_channels" if direction == "input" else "max_output_channels"])
    if maximum < CHANNELS:
        raise ValueError(f"selected {direction} device {index} has only {maximum} channel(s)")
    return {
        "index": index,
        "name": info["name"],
        "host_api": host_api,
        "max_input_channels": int(info["max_input_channels"]),
        "max_output_channels": int(info["max_output_channels"]),
        "default_samplerate": float(info["default_samplerate"]),
    }


def _open_wasapi_stream(sd, input_device, output_device, extra, block_frames, latency,
                        callback=None):
    """Create an explicitly selected WASAPI stream; PortAudio pairs input first."""
    settings = (extra, extra) if output_device is not None else extra
    common = {
        "samplerate": RATE,
        "blocksize": block_frames,
        "dtype": "int16",
        "latency": latency,
        "extra_settings": settings,
    }
    if output_device is None:
        if callback is not None:
            raise ValueError("callback servicing is supported only for duplex streams")
        return sd.RawInputStream(device=input_device, channels=CHANNELS, **common)
    if callback is not None:
        common["callback"] = callback
    return sd.RawStream(
        device=(input_device, output_device),
        channels=(CHANNELS, CHANNELS),
        **common,
    )


def record(args: argparse.Namespace) -> int:
    firmware_provenance = _record_firmware_provenance(args)
    host_source_provenance = _host_source_provenance()
    sd = _load_sounddevice()
    if platform.system() != "Windows":
        raise RuntimeError("the live recorder is Windows-only; use generate/analyze/selftest elsewhere")
    input_info = _device_info(sd, args.input_device, "input")
    output_info = _device_info(sd, args.output_device, "output") if args.output_device is not None else None
    if args.diagnostic_serial and output_info is None:
        raise ValueError("diagnostic-serial requires an explicitly selected playback output-device")
    if output_info is None and args.source_output:
        raise ValueError("source-output requires an explicitly selected playback output-device")
    if "WASAPI" not in input_info["host_api"].upper():
        raise ValueError("capture device must be selected from the WASAPI host API")
    if output_info is not None and "WASAPI" not in str(output_info["host_api"]).upper():
        raise ValueError("playback device must be selected from the WASAPI host API")
    service_model = getattr(args, "service_model", "blocking")
    if service_model not in ("blocking", "callback"):
        raise ValueError("service-model must be blocking or callback")
    if service_model == "callback" and output_info is None:
        raise ValueError("callback service model requires an explicitly selected playback output-device")
    if args.minimum_frames < 0:
        raise ValueError("minimum-frames must not be negative")

    expected_capture_first_sequence = int(getattr(args, "expected_capture_first_sequence", 0))
    maximum_startup_silence_frames = int(getattr(args, "maximum_startup_silence_frames", 528))
    stop_boundary_tolerance_frames = int(getattr(args, "stop_boundary_tolerance_frames", 48))
    post_window_tolerance_frames = int(getattr(args, "post_window_tolerance_frames", 960))
    if not 0 <= expected_capture_first_sequence <= SEQ_MASK:
        raise ValueError("expected capture first sequence must fit the 28-bit sequence field")
    if (maximum_startup_silence_frames < 0 or stop_boundary_tolerance_frames < 0
            or post_window_tolerance_frames < 0):
        raise ValueError("startup and stop-boundary tolerances must not be negative")

    extra = sd.WasapiSettings(
        exclusive=args.mode == "exclusive",
        auto_convert=args.mode == "shared",
        explicit_sample_format=args.mode == "exclusive",
    )
    sd.check_input_settings(
        device=args.input_device,
        channels=CHANNELS,
        dtype="int16",
        samplerate=RATE,
        extra_settings=extra,
    )
    if output_info is not None:
        sd.check_output_settings(
            device=args.output_device,
            channels=CHANNELS,
            dtype="int16",
            samplerate=RATE,
            extra_settings=extra,
        )

    total_frames = int(round(args.duration * RATE))
    if total_frames <= 0:
        raise ValueError("duration must be greater than zero")
    if args.block_frames < 48 or args.block_frames > RATE:
        raise ValueError("block-frames must be between 48 and 48000")
    if service_model == "callback" and total_frames % args.block_frames:
        raise ValueError("callback duplex duration must contain a whole number of configured callback blocks")

    capture_path = Path(args.output).resolve()
    receipt_path = Path(args.receipt).resolve() if args.receipt else capture_path.with_suffix(".json")
    source_path = Path(args.source_output).resolve() if args.source_output else None
    if output_info is not None and args.keep_source and source_path is None:
        source_path = capture_path.with_name(capture_path.stem + ".tx.wav")
    artifact_paths = [capture_path, receipt_path] + ([source_path] if source_path else [])
    if any(_paths_alias(artifact_paths[i], artifact_paths[j])
           for i in range(len(artifact_paths)) for j in range(i + 1, len(artifact_paths))):
        raise ValueError("capture, source and receipt paths must be distinct")

    capture_path.parent.mkdir(parents=True, exist_ok=True)
    if source_path:
        source_path.parent.mkdir(parents=True, exist_ok=True)
    capture_tracker = SequenceAnalyzer()
    captured_frames = 0
    capture_written_frames = 0
    source_written_frames = 0
    evidence_queue_overflows = 0
    input_overflows = 0
    output_underflows = 0
    callback_invocations = 0
    callback_deadline_misses = 0
    callback_frames_min: int | None = None
    callback_frames_max = 0
    source_digest = hashlib.sha256()
    audio_latency = None
    stream_errors: list[str] = []
    loop_service_us = array.array("I")
    loop_service_observations = 0
    loop_service_max_us = 0
    loop_service_rng = random.Random(0x55544C31)
    started_utc = _utc_now()
    started_ns = time.perf_counter_ns()
    audio_stream_start_ns: int | None = None
    audio_stream_end_ns: int | None = None
    next_sequence = args.start_sequence & SEQ_MASK
    evidence_queue: queue.Queue[tuple[bytes | None, bytes] | None] = queue.Queue(maxsize=16)
    diagnostic_info = None
    diagnostic_reader = None
    diagnostic_baseline = None
    diagnostic_open_error: str | None = None
    diagnostic_binding: dict[str, object] | None = None
    if output_info is not None and args.diagnostic_serial:
        try:
            candidates = enumerate_diagnostic_devices()
            matches = [item for item in candidates if item["serial"] == args.diagnostic_serial]
            if len(matches) != 1:
                raise ValueError(
                    f"expected exactly one matching HID serial; found {len(matches)}"
                )
            diagnostic_info = matches[0]
            # The HID serial chooses a path only. Bind that exact interface to
            # the selected PortAudio input/output endpoints by Windows PnP
            # ContainerId before opening its status reader. Friendly names are
            # intentionally not a fallback because they are user-editable.
            diagnostic_binding = windows_identity.bind_selected_windows_devices(
                args.input_device,
                args.output_device,
                diagnostic_info["path"],
                sd,
            )
            diagnostic_reader = HidStatusReader(diagnostic_info)
            diagnostic_reader.start()
            if not diagnostic_reader.wait_for_report(2.0):
                raise RuntimeError("no valid HID baseline arrived within 2 seconds")
            diagnostic_baseline = diagnostic_reader.snapshot()["reports"][0]
        except Exception as error:
            diagnostic_open_error = f"{type(error).__name__}: {error}"
            if diagnostic_reader is not None:
                diagnostic_reader.close()
                diagnostic_reader = None

    def evidence_writer() -> None:
        nonlocal capture_written_frames, source_written_frames
        capture_wav = None
        source_wav = None
        try:
            capture_wav = wave.open(str(capture_path), "wb")
            capture_wav.setnchannels(CHANNELS)
            capture_wav.setsampwidth(SAMPLE_WIDTH)
            capture_wav.setframerate(RATE)
            if source_path:
                source_wav = wave.open(str(source_path), "wb")
                source_wav.setnchannels(CHANNELS)
                source_wav.setsampwidth(SAMPLE_WIDTH)
                source_wav.setframerate(RATE)
        except Exception as error:
            stream_errors.append(f"evidence writer open {type(error).__name__}: {error}")

        while True:
            item = evidence_queue.get()
            if item is None:
                break
            tx, rx = item
            try:
                if source_wav is not None and tx is not None:
                    source_wav.writeframesraw(tx)
                    source_written_frames += len(tx) // FRAME_BYTES
                if capture_wav is not None:
                    capture_wav.writeframesraw(rx)
                    complete_bytes = len(rx) - (len(rx) % FRAME_BYTES)
                    if complete_bytes:
                        capture_tracker.update(rx[:complete_bytes])
                    if complete_bytes != len(rx):
                        stream_errors.append("evidence writer received a partial stereo frame")
                    capture_written_frames += len(rx) // FRAME_BYTES
            except Exception as error:
                stream_errors.append(f"evidence writer {type(error).__name__}: {error}")

        for evidence_file in (source_wav, capture_wav):
            if evidence_file is not None:
                try:
                    evidence_file.close()
                except Exception as error:
                    stream_errors.append(f"evidence writer close {type(error).__name__}: {error}")

    writer_thread = threading.Thread(target=evidence_writer, name="utl01-evidence-writer", daemon=True)
    writer_thread.start()

    try:
        if service_model == "callback":
            callback_done = threading.Event()
            callback_source_frames = 0

            def duplex_callback(indata, outdata, frames, _time_info, status) -> None:
                nonlocal callback_source_frames, callback_invocations
                nonlocal callback_deadline_misses, callback_frames_min, callback_frames_max
                nonlocal input_overflows, output_underflows, captured_frames
                nonlocal evidence_queue_overflows, next_sequence
                nonlocal loop_service_observations, loop_service_max_us

                callback_started_ns = time.perf_counter_ns()
                abort_callback = False
                stop_callback = False
                callback_invocations += 1
                callback_frames_min = frames if callback_frames_min is None else min(callback_frames_min, frames)
                callback_frames_max = max(callback_frames_max, frames)
                try:
                    if frames != args.block_frames:
                        raise RuntimeError(
                            f"PortAudio callback supplied {frames} frames; configured block is {args.block_frames}"
                        )
                    input_overflows += int(bool(getattr(status, "input_overflow", False)))
                    output_underflows += int(bool(getattr(status, "output_underflow", False)))
                    tx = pcm_block(next_sequence, frames)
                    if len(tx) != frames * FRAME_BYTES:
                        raise RuntimeError("generated source callback block is not frame aligned")
                    outdata[:] = tx
                    source_digest.update(tx)
                    next_sequence = (next_sequence + frames) & SEQ_MASK
                    callback_source_frames += frames

                    raw = bytes(indata)
                    if len(raw) != frames * FRAME_BYTES:
                        raise RuntimeError(
                            f"PortAudio callback supplied {len(raw)} capture bytes for {frames} frames"
                        )
                    captured_frames += frames
                    try:
                        evidence_queue.put_nowait((tx, raw))
                    except queue.Full:
                        evidence_queue_overflows += 1
                    stop_callback = callback_source_frames == total_frames
                    if callback_source_frames > total_frames:
                        raise RuntimeError("callback source exceeded the declared frame count")
                except Exception as error:
                    stream_errors.append(f"audio callback {type(error).__name__}: {error}")
                    abort_callback = True
                finally:
                    service_us = (time.perf_counter_ns() - callback_started_ns) // 1000
                    loop_service_observations += 1
                    loop_service_max_us = max(loop_service_max_us, service_us)
                    if len(loop_service_us) < 65536:
                        loop_service_us.append(service_us)
                    else:
                        replacement = loop_service_rng.randrange(loop_service_observations)
                        if replacement < len(loop_service_us):
                            loop_service_us[replacement] = service_us
                    if service_us > (frames * 1_000_000) // RATE:
                        callback_deadline_misses += 1

                if abort_callback:
                    callback_done.set()
                    raise sd.CallbackAbort()
                if stop_callback:
                    callback_done.set()
                    raise sd.CallbackStop()

            stream = _open_wasapi_stream(
                sd, args.input_device, args.output_device, extra,
                args.block_frames, args.latency, callback=duplex_callback,
            )
            audio_latency = stream.latency
            audio_stream_start_ns = time.perf_counter_ns()
            timed_out = False
            try:
                stream.start()
                deadline = time.monotonic() + max(args.duration + 5.0, 5.0)
                next_progress = time.monotonic() + 5.0
                while not callback_done.wait(0.25):
                    if args.progress and time.monotonic() >= next_progress:
                        print(
                            f"captured {captured_frames}/{total_frames} frames",
                            file=sys.stderr,
                        )
                        next_progress = time.monotonic() + 5.0
                    if time.monotonic() >= deadline:
                        timed_out = True
                        stream_errors.append("duplex callback did not complete the declared frame count before timeout")
                        break
            except Exception as error:
                stream_errors.append(f"stream start/wait {type(error).__name__}: {error}")
            finally:
                try:
                    if getattr(stream, "active", False):
                        if timed_out:
                            stream.abort()
                        else:
                            stream.stop()
                except Exception as error:
                    stream_errors.append(f"stream stop {type(error).__name__}: {error}")
                try:
                    stream.close()
                except Exception as error:
                    stream_errors.append(f"stream close {type(error).__name__}: {error}")
                audio_stream_end_ns = time.perf_counter_ns()
        else:
            with _open_wasapi_stream(
                sd, args.input_device, args.output_device, extra,
                args.block_frames, args.latency,
            ) as stream:
                audio_stream_start_ns = time.perf_counter_ns()
                audio_latency = stream.latency
                remaining = total_frames
                while remaining:
                    loop_started_ns = time.perf_counter_ns()
                    count = min(args.block_frames, remaining)
                    tx = None
                    if output_info is not None:
                        tx = pcm_block(next_sequence, count)
                        source_digest.update(tx)
                        # sounddevice's blocking RawStream.write returns True when
                        # output underflow caused data insertion since its previous
                        # call. Count each affected block for strict duplex
                        # qualification; exceptions remain stream errors.
                        output_underflowed = stream.write(tx)
                        output_underflows += int(bool(output_underflowed))
                        next_sequence = (next_sequence + count) & SEQ_MASK
                    input_data, overflowed = stream.read(count)
                    input_overflows += int(bool(overflowed))
                    raw = bytes(input_data)
                    actual = len(raw) // FRAME_BYTES
                    captured_frames += actual
                    remaining -= count
                    try:
                        evidence_queue.put_nowait((tx, raw))
                    except queue.Full:
                        evidence_queue_overflows += 1
                    service_us = (time.perf_counter_ns() - loop_started_ns) // 1000
                    loop_service_observations += 1
                    loop_service_max_us = max(loop_service_max_us, service_us)
                    if len(loop_service_us) < 65536:
                        loop_service_us.append(service_us)
                    else:
                        replacement = loop_service_rng.randrange(loop_service_observations)
                        if replacement < len(loop_service_us):
                            loop_service_us[replacement] = service_us
                    if args.progress and captured_frames and captured_frames % (RATE * 5) < count:
                        print(f"captured {captured_frames}/{total_frames} frames", file=sys.stderr)
    except Exception as error:
        stream_errors.append(f"{type(error).__name__}: {error}")
    finally:
        audio_stream_end_ns = time.perf_counter_ns()
        if diagnostic_reader is not None:
            diagnostic_reader.wait_for_after(audio_stream_end_ns, 1.0)
        evidence_queue.put(None)
        writer_thread.join()

    diagnostic_status = None
    playback_callback_receipt = None
    if output_info is not None:
        if args.diagnostic_serial is None:
            playback_callback_receipt = {
                "schema": "utl01-playback-callback-receipt-2",
                "verdict": "INCONCLUSIVE",
                "reason": "no exact HID serial was selected; playback callback receipt is unavailable",
                "device_serial": None,
                "evidence_scope": "callback-level acceptance is not inferred from a WASAPI duplex stream",
            }
        else:
            if diagnostic_reader is not None:
                diagnostic_status = diagnostic_reader.snapshot()
                diagnostic_reader.close()
            else:
                diagnostic_status = {
                    "reports": [], "malformed_reports": 0,
                    "reader_error": diagnostic_open_error,
                    "report_buffer_overflow": False, "reports_received": 0,
                }
            binding_verified = bool(diagnostic_binding and diagnostic_binding.get("verified"))
            playback_callback_receipt = qualify_playback_callback_receipt(
                diagnostic_baseline,
                diagnostic_status["reports"],
                source_start_sequence=args.start_sequence & SEQ_MASK,
                source_frames=total_frames,
                minimum_frames=args.minimum_frames,
                stream_start_ns=audio_stream_start_ns,
                stream_end_ns=audio_stream_end_ns,
                device_serial=args.diagnostic_serial,
                audio_hid_container_binding_verified=binding_verified,
                report_overflow=bool(diagnostic_status["report_buffer_overflow"]),
                malformed_reports=int(diagnostic_status["malformed_reports"]),
                reader_error=diagnostic_status["reader_error"],
            )

    ended_ns = time.perf_counter_ns()
    ended_utc = _utc_now()
    elapsed_seconds = (ended_ns - started_ns) / 1_000_000_000
    stream_interval_seconds = (
        (audio_stream_end_ns - audio_stream_start_ns) / 1_000_000_000
        if audio_stream_start_ns is not None and audio_stream_end_ns is not None
        and audio_stream_end_ns >= audio_stream_start_ns
        else None
    )
    sorted_loop_service = sorted(loop_service_us)

    def percentile(values: list[int], fraction: float) -> int | None:
        if not values:
            return None
        index = min(len(values) - 1, int((len(values) - 1) * fraction))
        return values[index]

    sample_result = capture_tracker.result(
        args.minimum_frames,
        expected_first_sequence=expected_capture_first_sequence,
        expected_sequence_frames=total_frames,
        maximum_startup_silence_frames=maximum_startup_silence_frames,
        stop_boundary_tolerance_frames=stop_boundary_tolerance_frames,
        post_window_tolerance_frames=post_window_tolerance_frames,
    )
    exact_frames = captured_frames == total_frames
    exact_saved_capture = capture_written_frames == captured_frames
    exact_saved_source = source_path is None or source_written_frames == total_frames
    host_flags_clear = input_overflows == 0 and output_underflows == 0
    if (
        stream_errors or not exact_frames or not exact_saved_capture
        or not exact_saved_source or not host_flags_clear or evidence_queue_overflows
        or callback_deadline_misses
    ):
        verdict = "FAIL"
        reason = (
            "stream/evidence error, frame-count mismatch, queue overflow, PortAudio input/output underflow, "
            "or callback deadline miss"
        )
    elif sample_result["verdict"] == "PASS":
        if output_info is None:
            verdict = "PASS"
            reason = "capture-only indexed sequence was contiguous with no host input overflow"
        elif playback_callback_receipt and playback_callback_receipt["verdict"] == "PASS":
            verdict = "PASS"
            reason = (
                "capture sequence passed and firmware callback-level status confirmed every "
                "indexed source frame; this does not prove on-wire USB OUT delivery"
            )
        elif playback_callback_receipt and playback_callback_receipt["verdict"] == "FAIL":
            verdict = "FAIL"
            reason = "capture sequence passed but the firmware callback-level playback receipt failed"
        else:
            verdict = "INCONCLUSIVE"
            reason = str((playback_callback_receipt or {}).get(
                "reason", "firmware playback callback receipt is unavailable"
            ))
    elif (
        args.mode == "shared"
        and sample_result["indexed_sequence_frames"] > 0
        and sample_result["invalid_codeword_frames"] > 0
        and not (sample_result["missing_frames"] or sample_result["duplicated_frames"]
                 or sample_result["reordered_frames"] or sample_result["startup_prefill_exceeded_frames"])
    ):
        verdict = "INCONCLUSIVE"
        reason = (
            "exact PCM sequence decoding failed; shared-mode conversion is a possible cause, "
            "but its contribution is not isolated"
        )
    else:
        verdict = str(sample_result["verdict"])
        reason = str(sample_result["reason"])

    receipt = {
        "schema": "utl01-windows-receipt-2",
        "verdict": verdict,
        "reason": reason,
        "created_start_utc": started_utc,
        "created_end_utc": ended_utc,
        "firmware_provenance": firmware_provenance,
        "host_source_provenance": host_source_provenance,
        "host": {"os": platform.platform(), "python": platform.python_version()},
        "transport": {
            "api": "WASAPI via PortAudio/python-sounddevice",
            "mode": args.mode,
            "service_model": (
                "callback-serviced duplex" if service_model == "callback"
                else "sequential blocking duplex baseline" if output_info is not None
                else "blocking capture-only"
            ),
            "sample_rate_hz": RATE,
            "channels": CHANNELS,
            "sample_format": "signed PCM16",
            "block_frames_requested": args.block_frames,
            "requested_latency": args.latency,
            "PortAudio_stream_latency_seconds": audio_latency,
            "elapsed_seconds_host_monotonic": round(elapsed_seconds, 6),
            "audio_stream_interval_seconds_monotonic": round(stream_interval_seconds, 6)
            if stream_interval_seconds is not None else None,
            "host_observed_capture_rate_hz": round(captured_frames / stream_interval_seconds, 3)
            if stream_interval_seconds is not None and stream_interval_seconds > 0 else None,
            "host_observed_capture_rate_meaning": (
                "frames returned by the host capture API per application stream-active interval; "
                "includes endpoint startup/drain behavior and is not a device clock measurement"
            ),
            "requested_roundtrip_latency_ms": None,
            "roundtrip_latency_claim": "not measured by this recorder",
            "wasapi_device_position_gaps": None,
            "wasapi_discontinuity_flags": None,
            "host_continuity_source": (
                "PortAudio callback input-overflow status only; WASAPI device positions and native discontinuities unavailable"
                if service_model == "callback" else
                "PortAudio blocking-read capture-input status only; WASAPI device positions and native discontinuities unavailable"
            ),
            "host_loop_service_us": {
                "observations": loop_service_observations,
                "sample_count": len(sorted_loop_service),
                "p50": percentile(sorted_loop_service, 0.50),
                "p95": percentile(sorted_loop_service, 0.95),
                "p99": percentile(sorted_loop_service, 0.99),
                "maximum": loop_service_max_us if loop_service_observations else None,
                "percentile_sampling": "uniform reservoir with fixed PRNG seed; bounded to 65,536 values",
                "maximum_is_exact": True,
                "meaning": (
                    "callback execution wall time for deterministic source generation and bounded evidence-queue handoff; "
                    "excludes async disk writes and is not USB or roundtrip latency"
                    if service_model == "callback" else
                    "host signal generation, sequential blocking write/read and bounded evidence-queue handoff; "
                    "excludes async disk writes and is not USB or roundtrip latency"
                    if output_info is not None else
                    "blocking capture read and bounded evidence-queue handoff; excludes async disk writes and is not USB or roundtrip latency"
                ),
            },
            "callback_service": ({
                "invocations": callback_invocations,
                "frames_min": callback_frames_min,
                "frames_max": callback_frames_max if callback_invocations else None,
                "deadline_misses": callback_deadline_misses,
                "deadline_meaning": "callback wall time exceeded frames/sample_rate; excludes USB transfer and host scheduling before callback entry",
            } if service_model == "callback" else None),
        },
        "devices": {
            "capture": _safe_audio_device_info(input_info),
            "playback": _safe_audio_device_info(output_info),
        },
        "diagnostic_hid": ({
            "device": _safe_hid_device_info(diagnostic_info),
            "reports_received": diagnostic_status["reports_received"] if diagnostic_status else 0,
            "malformed_reports": diagnostic_status["malformed_reports"] if diagnostic_status else 0,
            "report_buffer_overflow": diagnostic_status["report_buffer_overflow"] if diagnostic_status else False,
            "reader_error": (
                _redact_serial_text(diagnostic_status["reader_error"])
                if diagnostic_status and diagnostic_status["reader_error"]
                else _redact_serial_text(diagnostic_open_error) if diagnostic_open_error else None
            ),
            "identity_binding": diagnostic_binding,
            "audio_endpoint_container_binding_verified": bool(
                playback_callback_receipt and playback_callback_receipt.get("audio_hid_container_binding_verified")
            ),
        } if output_info is not None else None),
        "playback_callback_receipt": playback_callback_receipt,
        "counts": {
            "requested_frames": total_frames,
            "captured_frames": captured_frames,
            "capture_frames_written": capture_written_frames,
            "source_frames_written": source_written_frames if source_path else None,
            "exact_capture_frame_count": exact_frames,
            "exact_saved_capture_frame_count": exact_saved_capture,
            "exact_saved_source_frame_count": exact_saved_source if source_path else None,
            "evidence_queue_overflow_blocks": evidence_queue_overflows,
            "input_overflow_blocks": input_overflows,
            "output_underflow_blocks": output_underflows if output_info is not None else None,
            "output_underflow_observability": (
                "PortAudio callback output_underflow status counted per callback"
                if output_info is not None and service_model == "callback" else
                "PortAudio RawStream.write underflowed status counted per output block"
                if output_info is not None else "not applicable to capture-only operation"
            ),
            "input_overflow_observability": (
                "PortAudio callback input_overflow status counted per callback"
                if service_model == "callback" else
                "PortAudio blocking RawStream.read overflow flag counted per read"
            ),
        },
        "capture_sequence_oracle": sample_result,
        "source": {
            "codec": "UTL01 28-bit modulo frame index; signed 14-bit lanes with zero reserved for startup silence",
            "first_sequence": args.start_sequence & SEQ_MASK if output_info is not None else None,
            "next_sequence": next_sequence if output_info is not None else None,
            "sha256_pcm": source_digest.hexdigest() if output_info is not None else None,
            "retained_wav": source_path.name if source_path else None,
        },
        "capture_wav": capture_path.name,
        "stream_errors": stream_errors,
    }
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return {"PASS": 0, "FAIL": 2, "INCONCLUSIVE": 3}.get(verdict, 3)


def command_generate(args: argparse.Namespace) -> int:
    if args.chunk_frames <= 0:
        raise ValueError("chunk-frames must be positive")
    digest = write_sequence_wave(Path(args.output), args.frames, args.start_sequence, args.chunk_frames)
    result = analyze_wave(
        Path(args.output),
        args.frames,
        expected_first_sequence=args.start_sequence & SEQ_MASK,
        expected_sequence_frames=args.frames,
    )
    result["sha256_pcm"] = digest
    result["wav_path"] = Path(args.output).name
    print(json.dumps(result, indent=2))
    return 0 if result["verdict"] == "PASS" else 2


def command_analyze(args: argparse.Namespace) -> int:
    if args.minimum_frames < 0:
        raise ValueError("minimum-frames must not be negative")
    input_path = Path(args.input)
    json_path = Path(args.json) if args.json else None
    if json_path is not None and _paths_alias(input_path, json_path):
        raise ValueError("JSON report path must not alias the input WAV")
    result = analyze_wave(
        input_path,
        args.minimum_frames,
        expected_first_sequence=args.expected_first_sequence,
        expected_sequence_frames=args.expected_sequence_frames,
        maximum_startup_silence_frames=args.maximum_startup_silence_frames,
        stop_boundary_tolerance_frames=args.stop_boundary_tolerance_frames,
        post_window_tolerance_frames=args.post_window_tolerance_frames,
    )
    text = json.dumps(result, indent=2) + "\n"
    if json_path:
        json_path.write_text(text, encoding="utf-8")
    print(text, end="")
    return {"PASS": 0, "FAIL": 2, "INCONCLUSIVE": 3}.get(str(result["verdict"]), 3)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    devices = commands.add_parser("devices", help="list audio endpoints for explicit selection")
    devices.set_defaults(func=lambda _args: list_devices())

    diagnostics = commands.add_parser(
        "diagnostics", help="list or read explicitly selected UTL-01 HID status devices"
    )
    diagnostics.add_argument("--serial", help="exact UTL01- followed by 12 hexadecimal characters")
    diagnostics.set_defaults(func=command_diagnostics)

    generate = commands.add_parser("generate", help="write a deterministic indexed stereo PCM16 WAV")
    generate.add_argument("--output", required=True)
    generate.add_argument("--frames", required=True, type=int)
    generate.add_argument("--start-sequence", type=lambda value: int(value, 0), default=0)
    generate.add_argument("--chunk-frames", type=int, default=4096)
    generate.set_defaults(func=command_generate)

    analyze = commands.add_parser("analyze", help="check format, frame count and sequence continuity in a WAV")
    analyze.add_argument("--input", required=True)
    analyze.add_argument("--json")
    analyze.add_argument("--minimum-frames", type=int, default=RATE)
    analyze.add_argument("--expected-first-sequence", type=lambda value: int(value, 0))
    analyze.add_argument("--expected-sequence-frames", type=int)
    analyze.add_argument("--maximum-startup-silence-frames", type=int)
    analyze.add_argument("--stop-boundary-tolerance-frames", type=int, default=0)
    analyze.add_argument("--post-window-tolerance-frames", type=int, default=0)
    analyze.set_defaults(func=command_analyze)

    live = commands.add_parser("record", help="run explicitly selected Windows WASAPI capture/duplex trial")
    live.add_argument("--input-device", type=int, required=True, help="exact numeric index from the devices command")
    live.add_argument("--output-device", type=int, help="exact numeric index; omit for capture-only")
    live.add_argument("--diagnostic-serial", help="exact UTL-01 HID serial for callback-level playback receipt")
    live.add_argument(
        "--firmware-profile", required=True,
        help="short identifier for the firmware installed on the selected device",
    )
    live.add_argument(
        "--firmware-sha256", required=True,
        help="SHA-256 of the installed application image (not the full flash)",
    )
    live.add_argument("--output", required=True, help="captured sequence WAV")
    live.add_argument("--receipt", help="JSON receipt path; defaults beside captured WAV")
    live.add_argument("--source-output", help="retain exact generated playback WAV")
    live.add_argument("--keep-source", action=argparse.BooleanOptionalAction, default=True)
    live.add_argument("--duration", type=float, required=True, help="requested seconds")
    live.add_argument("--mode", choices=("exclusive", "shared"), default="exclusive")
    live.add_argument(
        "--service-model", choices=("blocking", "callback"), default="blocking",
        help="blocking sequential read/write baseline or independently serviced duplex callback",
    )
    live.add_argument("--block-frames", type=int, default=480)
    live.add_argument("--minimum-frames", type=int, default=RATE)
    live.add_argument("--start-sequence", type=lambda value: int(value, 0), default=0)
    live.add_argument(
        "--expected-capture-first-sequence", type=lambda value: int(value, 0), default=0,
        help="expected UTL-01 capture index at stream activation (default: 0)",
    )
    live.add_argument(
        "--maximum-startup-silence-frames", type=int, default=528,
        help="maximum leading zero frames: 480-frame UAC block plus one 48-frame USB interval",
    )
    live.add_argument(
        "--stop-boundary-tolerance-frames", type=int, default=48,
        help="declared final sequence shortfall allowed at the recording stop boundary",
    )
    live.add_argument(
        "--post-window-tolerance-frames", type=int, default=960,
        help="maximum contiguous sequence tail retained while the native recorder drains two 10 ms blocks",
    )
    live.add_argument("--latency", choices=("low", "high"), default="low",
                      help="PortAudio latency request; this is not a measured roundtrip latency")
    live.add_argument("--progress", action="store_true")
    live.set_defaults(func=record)
    return root


def main(argv: Iterable[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as error:
        print(f"UTL-01 error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
