#!/usr/bin/env python3
"""Playback-only UTL-01 WASAPI callback qualification probe.

This tool verifies that one explicitly selected WASAPI render endpoint and the
exact UTL diagnostic HID interface share a Windows PnP ContainerId, emits a
deterministic indexed source through a RawOutputStream callback, and compares
fresh firmware callback counters around that stream. It cannot prove USB OUT
endpoint delivery; use an independent capture/oracle for that.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import platform
import re
import sys
import threading
import time
from pathlib import Path
from typing import Callable

try:
    from . import utl01, windows_identity
except ImportError:  # direct script execution
    import utl01
    import windows_identity


RATE = utl01.RATE
CHANNELS = utl01.CHANNELS
FRAME_BYTES = utl01.FRAME_BYTES
SCHEMA = "utl01-playback-only-qualification-1"


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _safe_exception(error: BaseException) -> dict[str, str]:
    # Native audio/HID errors can contain device paths, serials or host names.
    return {"type": type(error).__name__, "detail": "platform error text omitted from receipt"}


def _read_queue_diagnostics(reader) -> dict[str, object]:
    """Collect optional ID3 once; this observation never affects playback verdicts."""
    getter = getattr(reader, "read_queue_diagnostics", None)
    if not callable(getter):
        return {
            "status": "NOT-AVAILABLE",
            "verdict": "INCONCLUSIVE",
            "reason": "selected firmware/reader does not expose HID Feature report ID 3",
        }
    try:
        result = getter()
    except Exception as error:
        return {
            "status": "NOT-AVAILABLE",
            "verdict": "INCONCLUSIVE",
            "reason_type": type(error).__name__,
            "reason": "HID Feature GET_REPORT failed",
        }
    if not isinstance(result, dict) or result.get("status") not in ("AVAILABLE", "NOT-AVAILABLE"):
        return {
            "status": "NOT-AVAILABLE",
            "verdict": "INCONCLUSIVE",
            "reason": "HID Feature GET_REPORT returned an invalid result shape",
        }
    result = dict(result)
    if result["status"] == "NOT-AVAILABLE":
        result["verdict"] = "INCONCLUSIVE"
    return result


def _fingerprint(value: object) -> str:
    return hashlib.sha256(str(value).encode("utf-8", errors="surrogatepass")).hexdigest()[:16]


def _source_file_provenance() -> dict[str, object]:
    root = Path(__file__).resolve().parent
    paths = {
        "playback_probe.py": Path(__file__),
        "utl01.py": root / "utl01.py",
        "windows_identity.py": root / "windows_identity.py",
        "requirements-windows.txt": root / "requirements-windows.txt",
    }
    evidence: dict[str, object] = {}
    for name, path in paths.items():
        try:
            data = path.read_bytes()
            evidence[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        except OSError:
            evidence[name] = None
    return evidence


def verify_output_hid_container_binding(
    output_index: int,
    hid_path: str | bytes,
    sounddevice_module,
    *,
    audio_identity_for_index: Callable | None = None,
    hid_container_for_path: Callable | None = None,
) -> dict[str, object]:
    """Fail-closed PnP ContainerId join for exactly one render endpoint and HID path."""
    if isinstance(output_index, bool) or not isinstance(output_index, int) or output_index < 0:
        raise windows_identity.IdentityNotFound("selected playback endpoint index is invalid")
    if not isinstance(hid_path, (str, bytes)) or not hid_path:
        raise windows_identity.IdentityNotFound("selected diagnostic HID path is unavailable")
    if audio_identity_for_index is None:
        audio_identity_for_index = lambda index: windows_identity._portaudio_endpoint_identity(
            index, sounddevice_module
        )
    if hid_container_for_path is None:
        hid_container_for_path = windows_identity._setupapi_hid_container_for_path
    try:
        endpoint_id, endpoint_container = audio_identity_for_index(output_index)
        hid_container = hid_container_for_path(hid_path)
    except windows_identity.IdentityResolutionError:
        raise
    except Exception as error:
        raise windows_identity.IdentityNotFound("selected endpoint identity lookup failed") from error
    if not endpoint_id:
        raise windows_identity.IdentityNotFound("selected playback endpoint identity is incomplete")
    endpoint_container = windows_identity._canonical_guid(endpoint_container, "playback endpoint")
    hid_container = windows_identity._canonical_guid(hid_container, "diagnostic HID interface")
    if endpoint_container != hid_container:
        raise windows_identity.IdentityMismatch(
            "selected WASAPI playback and diagnostic HID functions have different container identities"
        )
    return {
        "verified": True,
        "binding_method": "windows-pnp-container-id",
        "playback_endpoint_fingerprint": _fingerprint(endpoint_id),
        "container_fingerprint": _fingerprint(endpoint_container),
    }


def _safe_output_info(sd, index: int) -> dict[str, object]:
    info = sd.query_devices(index)
    host_api = sd.query_hostapis(info["hostapi"])["name"]
    channels = int(info["max_output_channels"])
    if channels < CHANNELS:
        raise ValueError("selected output endpoint does not expose stereo playback")
    if "WASAPI" not in str(host_api).upper():
        raise ValueError("selected output endpoint must use the Windows WASAPI host API")
    return {
        "index": int(index),
        "host_api": "WASAPI",
        "channels": CHANNELS,
        "max_output_channels": channels,
        "default_samplerate_hz": float(info["default_samplerate"]),
    }


class CallbackSource:
    """Deterministic, exactly bounded source generator for RawOutputStream."""

    def __init__(self, start_sequence: int, requested_frames: int):
        if requested_frames <= 0 or requested_frames > utl01.SEQ_MODULUS:
            raise ValueError("requested frame count must be within the UTL sequence window")
        self.start_sequence = int(start_sequence) & utl01.SEQ_MASK
        self.requested_frames = int(requested_frames)
        self.generated_frames = 0
        self.callback_frames = 0
        self.callback_count = 0
        self.padding_frames = 0
        self.output_underflow_callbacks = 0
        self.deadline_misses = 0
        self.callback_error: dict[str, str] | None = None
        self.service_us: list[int] = []
        self.service_max_us = 0
        self._digest = hashlib.sha256()

    def render(self, outdata, frames: int, status, *, now_ns: Callable[[], int] = time.perf_counter_ns) -> bool:
        """Fill one callback buffer; return True after the requested source ends."""
        started = now_ns()
        stop = False
        try:
            frames = int(frames)
            if frames <= 0:
                raise ValueError("PortAudio supplied a nonpositive callback frame count")
            required_bytes = frames * FRAME_BYTES
            if len(outdata) != required_bytes:
                raise ValueError("PortAudio output buffer length does not match its frame count")
            self.callback_count += 1
            self.callback_frames += frames
            if bool(getattr(status, "output_underflow", False)):
                self.output_underflow_callbacks += 1
            remaining = self.requested_frames - self.generated_frames
            count = min(frames, remaining)
            target = memoryview(outdata).cast("B")
            if count:
                block = utl01.pcm_block(self.start_sequence + self.generated_frames, count)
                source_bytes = len(block)
                target[:source_bytes] = block
                self._digest.update(block)
                self.generated_frames += count
            else:
                source_bytes = 0
            padded = frames - count
            if padded:
                target[source_bytes:required_bytes] = b"\0" * (padded * FRAME_BYTES)
                self.padding_frames += padded
            stop = self.generated_frames == self.requested_frames
        except Exception as error:
            self.callback_error = _safe_exception(error)
            # Keep the PortAudio buffer initialized if a callback-side defect occurs.
            try:
                memoryview(outdata).cast("B")[:] = b"\0" * len(outdata)
            except Exception:
                pass
            stop = True
        finally:
            elapsed_ns = max(0, now_ns() - started)
            elapsed_us = elapsed_ns // 1000
            self.service_max_us = max(self.service_max_us, elapsed_us)
            # The probe is short; cap retained timings while keeping all aggregates.
            if len(self.service_us) < 65536:
                self.service_us.append(int(elapsed_us))
            if frames > 0 and elapsed_ns * RATE > int(frames) * 1_000_000_000:
                self.deadline_misses += 1
        return stop

    @property
    def pcm_sha256(self) -> str:
        return self._digest.hexdigest()

    def metrics(self) -> dict[str, object]:
        ordered = sorted(self.service_us)

        def percentile(fraction: float) -> int | None:
            if not ordered:
                return None
            return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * fraction))]

        return {
            "callback_count": self.callback_count,
            "callback_frames_including_final_padding": self.callback_frames,
            "source_frames_generated": self.generated_frames,
            "final_callback_padding_frames": self.padding_frames,
            "portaudio_output_underflow_callbacks": self.output_underflow_callbacks,
            "callback_deadline_misses": self.deadline_misses,
            "service_duration_us": {
                "observations": self.callback_count,
                "sample_count": len(self.service_us),
                "p50": percentile(0.50),
                "p95": percentile(0.95),
                "p99": percentile(0.99),
                "maximum": self.service_max_us,
                "percentile_sample": "first 65,536 callbacks" if self.callback_count > 65536 else "all callbacks",
                "maximum_is_exact": True,
            },
            "callback_error": self.callback_error,
            "callback_pcm_sha256": self.pcm_sha256,
        }


def _status_trace(status: dict[str, object] | None, stream_start_ns: int | None = None) -> dict[str, object] | None:
    if status is None:
        return None
    fields = (
        "report_sequence", "playback_active", "current_generation", "snapshot_generation",
        "snapshot_matches_current_generation", "callback_seen", "counter_saturated",
        "indexed_frames", "wraps", "first_sequence", "last_sequence",
        "startup_prefill_exceeded_frames", "invalid_codeword_frames", "sequence_mismatch_frames",
        "missing_frames", "duplicated_frames", "reordered_frames", "callback_budget_overruns",
        "invalid_bytes", "uptime_ms", "last_callback_uptime_ms",
    )
    result = {key: status.get(key) for key in fields}
    received = int(status.get("host_received_monotonic_ns", 0))
    result["stream_offset_ms"] = (
        round((received - stream_start_ns) / 1_000_000, 3)
        if stream_start_ns is not None and received else None
    )
    return result


def _make_receipt(args) -> dict[str, object]:
    return {
        "schema": SCHEMA,
        "verdict": "INCONCLUSIVE",
        "reason": "qualification did not complete",
        "created_utc": _utc_now(),
        "firmware_provenance": {
            "profile": str(getattr(args, "firmware_profile", "")),
            "sha256": str(getattr(args, "firmware_sha256", "")),
        },
        "host_source_provenance": _source_file_provenance(),
        "evidence_scope": (
            "PortAudio callback source generation plus fresh firmware callback counters; "
            "does not prove on-wire USB OUT delivery or host acoustic output"
        ),
        "selected_output": {"index": int(args.output_device), "host_api": "WASAPI"},
        "diagnostic_hid": {"device_selected": True, "device_identity": "redacted"},
        "source": {
            "sample_rate_hz": RATE,
            "channels": CHANNELS,
            "format": "signed PCM16 little-endian stereo",
            "start_sequence": int(args.start_sequence) & utl01.SEQ_MASK,
            "requested_frames": int(round(float(args.duration) * RATE)),
            "requested_duration_seconds": float(args.duration),
            "wav_file": Path(args.source_output).name,
            "pcm_sha256": None,
        },
        "pnp_binding": {"verified": False, "method": "windows-pnp-container-id"},
        "host_callback": None,
        "firmware_callback_receipt": None,
        "firmware_queue_diagnostics": {
            "status": "NOT-AVAILABLE",
            "verdict": "INCONCLUSIVE",
            "reason": "ID 3 Feature GET_REPORT was not completed",
        },
        "hid_status": {"baseline": None, "first_active": None, "last_active": None, "final": None},
    }


def _fresh_inactive_baseline(reader, timeout: float) -> tuple[dict[str, object] | None, dict[str, object]]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        snapshot = reader.snapshot()
        reports = snapshot.get("reports", [])
        if reports and not bool(reports[-1].get("playback_active")):
            return dict(reports[-1]), snapshot
        time.sleep(0.02)
    return None, reader.snapshot()


def _safe_reader_error_type(value: object) -> str | None:
    if not value:
        return None
    prefix = str(value).split(":", 1)[0]
    return prefix if prefix.isidentifier() and len(prefix) <= 64 else "ReaderError"


def _run_callback_stream(sd, output_index: int, source: CallbackSource, *, block_frames: int,
                         latency: str, mode: str, timeout_seconds: float) -> dict[str, object]:
    extra = sd.WasapiSettings(
        exclusive=mode == "exclusive",
        auto_convert=mode == "shared",
        explicit_sample_format=mode == "exclusive",
    )
    sd.check_output_settings(
        device=output_index, channels=CHANNELS, dtype="int16", samplerate=RATE,
        extra_settings=extra,
    )
    callback_done = threading.Event()
    callback_started = False
    stream_start_ns = None
    stream_end_ns = None
    stream_latency = None
    stream_error = None
    stream = None

    def callback(outdata, frames, time_info, status):
        stop = source.render(outdata, frames, status)
        if source.callback_error:
            callback_done.set()
            raise sd.CallbackAbort()
        if stop:
            callback_done.set()
            raise sd.CallbackStop()

    try:
        stream = sd.RawOutputStream(
            device=output_index,
            samplerate=RATE,
            channels=CHANNELS,
            dtype="int16",
            blocksize=block_frames,
            latency=latency,
            extra_settings=extra,
            callback=callback,
        )
        stream_latency = float(stream.latency)
        stream_start_ns = time.perf_counter_ns()
        stream.start()
        callback_started = True
        if not callback_done.wait(timeout_seconds):
            stream_error = {"type": "TimeoutError", "detail": "callback did not finish requested source"}
            try:
                stream.abort()
            except Exception:
                pass
    except Exception as error:
        stream_error = _safe_exception(error)
    finally:
        if stream is not None:
            try:
                if getattr(stream, "active", False):
                    stream.stop()
            except Exception as error:
                stream_error = stream_error or _safe_exception(error)
            try:
                stream.close()
            except Exception as error:
                stream_error = stream_error or _safe_exception(error)
        stream_end_ns = time.perf_counter_ns()
    return {
        "started": callback_started,
        "stream_start_monotonic_ns": stream_start_ns,
        "stream_end_monotonic_ns": stream_end_ns,
        "stream_latency_seconds": stream_latency,
        "stream_error": stream_error,
        "callback_completed": callback_done.is_set() and source.generated_frames == source.requested_frames,
    }


def run_qualification(args, *, sd_module=None, hid_module=None, reader_factory=None,
                      identity_resolver=None, system_name: str | None = None) -> dict[str, object]:
    """Run output-only qualification; dependencies are injectable for offline tests."""
    receipt = _make_receipt(args)
    source_frames = int(round(float(args.duration) * RATE))
    if not math.isfinite(float(args.duration)) or float(args.duration) <= 0:
        receipt["reason"] = "duration must be finite and positive"
        return receipt
    if source_frames <= 0 or source_frames > utl01.SEQ_MODULUS:
        receipt["reason"] = "requested duration is outside the supported sequence window"
        return receipt
    if int(args.block_frames) < 1 or int(args.block_frames) > RATE:
        receipt["reason"] = "block frame count must be between 1 and 48000"
        return receipt
    if int(args.output_device) < 0:
        receipt["reason"] = "an explicit nonnegative WASAPI output-device index is required"
        return receipt
    if args.mode not in ("exclusive", "shared"):
        receipt["reason"] = "mode must be exclusive or shared"
        return receipt
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}", str(args.firmware_profile)):
        receipt["reason"] = "firmware profile must be a short identifier using letters, digits, dot, underscore, plus or dash"
        return receipt
    if not re.fullmatch(r"[0-9a-fA-F]{64}", str(args.firmware_sha256)):
        receipt["reason"] = "firmware SHA-256 must contain exactly 64 hexadecimal characters"
        return receipt
    receipt["firmware_provenance"] = {
        "profile": str(args.firmware_profile),
        "sha256": str(args.firmware_sha256).lower(),
    }

    system_name = system_name or platform.system()
    if system_name != "Windows":
        receipt["reason"] = "live WASAPI playback qualification is Windows-only"
        return receipt
    reader = None
    try:
        sd = sd_module or utl01._load_sounddevice()
        hid_api = hid_module or utl01._load_hid()
        output_info = _safe_output_info(sd, int(args.output_device))
        receipt["selected_output"] = output_info
        devices = utl01.enumerate_diagnostic_devices(hid_api)
        selected = [item for item in devices if item["serial"] == args.diagnostic_serial]
        if len(selected) != 1:
            receipt["reason"] = "exactly one selected UTL-01 diagnostic HID interface was not found"
            receipt["diagnostic_hid"] = {"device_selected": False, "device_identity": "redacted"}
            return receipt
        hid_info = selected[0]
        receipt["diagnostic_hid"] = utl01._safe_hid_device_info(hid_info)
        binding_resolver = identity_resolver or verify_output_hid_container_binding
        binding = binding_resolver(int(args.output_device), hid_info["path"], sd)
        receipt["pnp_binding"] = {
            "verified": bool(binding.get("verified")),
            "method": str(binding.get("binding_method", "windows-pnp-container-id")),
        }
        if not receipt["pnp_binding"]["verified"]:
            receipt["reason"] = "selected playback endpoint and diagnostic HID lack verified shared ContainerId"
            return receipt

        pcm_hash = utl01.write_sequence_wave(
            Path(args.source_output), source_frames,
            first_sequence=int(args.start_sequence) & utl01.SEQ_MASK,
        )
        receipt["source"]["pcm_sha256"] = pcm_hash
        receipt["source"]["start_sequence"] = int(args.start_sequence) & utl01.SEQ_MASK

        reader_type = reader_factory or utl01.HidStatusReader
        reader = reader_type(hid_info, hid_api)
        reader_start_ns = time.perf_counter_ns()
        reader.start()
        baseline, _ = _fresh_inactive_baseline(reader, float(args.baseline_timeout))
        if baseline is None:
            snap = reader.snapshot()
            reader.close()
            reader = None
            receipt["reason"] = "no fresh inactive HID baseline arrived before playback"
            receipt["hid_status"]["reports_received"] = int(snap.get("reports_received", 0))
            receipt["hid_status"]["baseline"] = _status_trace(
                snap.get("reports", [])[-1] if snap.get("reports") else None
            )
            return receipt
        # Baseline must be fresh for this reader and precede the stream boundary.
        baseline_ns = int(baseline.get("host_received_monotonic_ns", 0))
        if baseline_ns < reader_start_ns:
            reader.close()
            reader = None
            receipt["reason"] = "HID baseline timestamp predates this reader session"
            return receipt

        callback_source = CallbackSource(int(args.start_sequence), source_frames)
        stream = _run_callback_stream(
            sd, int(args.output_device), callback_source,
            block_frames=int(args.block_frames), latency=args.latency,
            mode=args.mode,
            timeout_seconds=float(args.timeout_seconds or (float(args.duration) * 2 + 5.0)),
        )
        stream_end_ns = stream["stream_end_monotonic_ns"]
        if stream_end_ns is not None:
            reader.wait_for_after(int(stream_end_ns), float(args.final_status_timeout))
        queue_diagnostics = _read_queue_diagnostics(reader)
        hid_snapshot = reader.snapshot()
        reader.close()
        reader = None
        reports = hid_snapshot.get("reports", [])
        playback_receipt = utl01.qualify_playback_callback_receipt(
            baseline,
            reports,
            source_start_sequence=int(args.start_sequence) & utl01.SEQ_MASK,
            source_frames=source_frames,
            minimum_frames=source_frames,
            stream_start_ns=stream["stream_start_monotonic_ns"],
            stream_end_ns=stream_end_ns,
            device_serial=str(args.diagnostic_serial),
            audio_hid_container_binding_verified=bool(receipt["pnp_binding"]["verified"]),
            report_overflow=bool(hid_snapshot.get("report_buffer_overflow")),
            malformed_reports=int(hid_snapshot.get("malformed_reports", 0)),
            reader_error=(
                "HID reader error (" + str(_safe_reader_error_type(hid_snapshot["reader_error"])) + ")"
                if hid_snapshot.get("reader_error") else None
            ),
        )
        metrics = callback_source.metrics()
        callback_failed = (
            not stream["callback_completed"]
            or callback_source.generated_frames != source_frames
            or callback_source.pcm_sha256 != pcm_hash
            or callback_source.callback_error is not None
            or callback_source.output_underflow_callbacks > 0
            or callback_source.deadline_misses > 0
            or stream["stream_error"] is not None
        )
        if callback_failed:
            verdict = "FAIL" if stream["started"] else "INCONCLUSIVE"
            reason = "host playback callback failed completion, timing, underflow, or source-integrity criteria"
        else:
            verdict = str(playback_receipt.get("verdict", "INCONCLUSIVE"))
            reason = str(playback_receipt.get("reason", "firmware callback receipt unavailable"))
            final_status = playback_receipt.get("generation_trace", {}).get("final")
            if verdict == "PASS" and final_status and bool(final_status.get("playback_active")):
                verdict = "INCONCLUSIVE"
                reason = "final fresh HID status still reports playback active after the host stream stopped"

        generation = playback_receipt.get("generation_trace", {})
        if queue_diagnostics.get("status") == "AVAILABLE":
            final_status = generation.get("final") or {}
            callback_generation = final_status.get("snapshot_generation")
            queue_diagnostics["callback_generation_association"] = {
                "source": "firmware_callback_receipt.generation_trace.final.snapshot_generation",
                "generation": callback_generation,
                "current_lifecycle_generation": final_status.get("current_generation"),
                "status": "ASSOCIATED" if callback_generation is not None else "INCONCLUSIVE",
                "scope": "per-generation callback count/byte/mismatch fields; queue and FIFO counters are cumulative since boot",
            }
        receipt.update({
            "verdict": verdict,
            "reason": reason,
            "source": {
                **receipt["source"],
                "generated_frames": callback_source.generated_frames,
                "pcm_sha256": pcm_hash,
            },
            "pnp_binding": {
                **receipt["pnp_binding"],
                "playback_endpoint_fingerprint": binding.get("playback_endpoint_fingerprint"),
                "container_fingerprint": binding.get("container_fingerprint"),
            },
            "stream": {
                "mode": args.mode,
                "block_frames": int(args.block_frames),
                "requested_latency": args.latency,
                "reported_portaudio_latency_seconds": stream["stream_latency_seconds"],
                "started": bool(stream["started"]),
                "callback_completed": bool(stream["callback_completed"]),
                "stream_error": stream["stream_error"],
            },
            "host_callback": metrics,
            "firmware_callback_receipt": playback_receipt,
            "firmware_queue_diagnostics": queue_diagnostics,
            "hid_status": {
                "reports_received": int(hid_snapshot.get("reports_received", len(reports))),
                "malformed_reports": int(hid_snapshot.get("malformed_reports", 0)),
                "report_buffer_overflow": bool(hid_snapshot.get("report_buffer_overflow")),
                "reader_error_type": (
                    _safe_reader_error_type(hid_snapshot.get("reader_error"))
                ),
                "baseline": _status_trace(baseline, stream["stream_start_monotonic_ns"]),
                "first_active": generation.get("first_active"),
                "last_active": generation.get("last_active"),
                "final": generation.get("final"),
                "generation_trace": generation,
            },
            "qualification_scope": {
                "source_pcm_integrity": "callback-generated bytes hash equals retained deterministic WAV PCM hash",
                "firmware_receipt": "application playback callback counters only",
                "usb_delivery": "not measured by this output-only tool",
                "acoustic_output": "not measured",
            },
        })
        return receipt
    except windows_identity.IdentityMismatch:
        receipt["reason"] = "selected WASAPI output and diagnostic HID have different PnP ContainerIds"
        return receipt
    except (windows_identity.IdentityResolutionError, OSError, RuntimeError, ValueError) as error:
        receipt["reason"] = "qualification setup or status collection failed"
        receipt["failure"] = _safe_exception(error)
        return receipt
    except Exception as error:
        receipt["reason"] = "unexpected qualification error"
        receipt["failure"] = _safe_exception(error)
        return receipt
    finally:
        if reader is not None:
            try:
                reader.close()
            except Exception:
                pass


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-device", type=int, required=True, help="explicit PortAudio WASAPI render-device index")
    parser.add_argument("--diagnostic-serial", required=True, help="exact UTL-01 HID serial; redacted in saved receipt")
    parser.add_argument("--firmware-profile", required=True, help="identifier for the image installed on the selected device")
    parser.add_argument("--firmware-sha256", required=True, help="SHA-256 of the installed application image")
    parser.add_argument("--duration", type=float, default=10.0, help="requested indexed source duration in seconds")
    parser.add_argument("--start-sequence", type=lambda value: int(value, 0), default=0)
    parser.add_argument("--block-frames", type=int, default=480)
    parser.add_argument("--mode", choices=("exclusive", "shared"), default="exclusive")
    parser.add_argument("--latency", choices=("low", "high", "default"), default="low")
    parser.add_argument("--source-output", required=True, help="retained source WAV path")
    parser.add_argument("--receipt", required=True, help="machine-readable JSON receipt path")
    parser.add_argument("--baseline-timeout", type=float, default=3.0)
    parser.add_argument("--final-status-timeout", type=float, default=2.0)
    parser.add_argument("--timeout-seconds", type=float, default=None)
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    receipt = run_qualification(args)
    receipt_path = Path(args.receipt)
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return {"PASS": 0, "FAIL": 2, "INCONCLUSIVE": 3}.get(str(receipt["verdict"]), 3)


if __name__ == "__main__":
    raise SystemExit(main())
