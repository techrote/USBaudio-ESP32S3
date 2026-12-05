#!/usr/bin/env python3
"""Direct exclusive WASAPI UTL-01 playback probe and callback receipt tool.

The utility never uses a PortAudio playback stream. PortAudio is used only to
select the explicitly indexed WASAPI endpoint and obtain its Core Audio ID.
The renderer writes complete exclusive event buffers through IAudioClient.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    from . import utl01, windows_identity
except ImportError:  # direct script execution
    import utl01
    import windows_identity


RATE = utl01.RATE
CHANNELS = utl01.CHANNELS
FRAME_BYTES = utl01.FRAME_BYTES
MAX_UAC_OUT_CALLBACK_FRAMES = 196 // FRAME_BYTES
SCHEMA = "utl01-native-wasapi-playback-1"
RENDERER_PROJECT = Path(__file__).resolve().parent / "native_wasapi_renderer" / "NativeWasapiRenderer.csproj"
RENDERER_PROGRAM = RENDERER_PROJECT.with_name("Program.cs")
STAGE_RE = re.compile(r"^\[wasapi-stage\] [a-z0-9-]+(?: [a-z0-9_=-]+)*$")
HRESULT_RE = re.compile(r"^0x[0-9a-fA-F]{8}$")
FRAME_ONLY_CALLBACK_REASONS = {
    "firmware callback saw fewer indexed frames than the declared minimum",
    "firmware callback sequence bounds/count differ from the transmitted WAV",
}


def validate_pcm_payload(pcm: bytes, expected_frames: int, expected_sha256: str) -> dict[str, object]:
    """Validate an in-memory stereo PCM16 fixture's complete frames and hash."""
    if isinstance(expected_frames, bool) or not isinstance(expected_frames, int) or expected_frames <= 0:
        raise ValueError("expected frame count must be a positive integer")
    if len(pcm) != expected_frames * FRAME_BYTES:
        raise ValueError("PCM byte length does not equal the declared stereo frame count")
    digest = hashlib.sha256(pcm).hexdigest()
    if digest.lower() != str(expected_sha256).lower():
        raise ValueError("PCM SHA-256 does not match the declared source hash")
    return {"frames": expected_frames, "bytes": len(pcm), "pcm_sha256": digest}


def verify_output_hid_binding(output_index: int, hid_path: str | bytes, sounddevice_module,
                              *, audio_identity_for_index=None,
                              hid_container_for_path=None) -> dict[str, object]:
    """Require exact selected WASAPI and HID interfaces to share a ContainerId."""
    if isinstance(output_index, bool) or not isinstance(output_index, int) or output_index < 0:
        raise windows_identity.IdentityNotFound("selected playback endpoint index is invalid")
    if not isinstance(hid_path, (str, bytes)) or not hid_path:
        raise windows_identity.IdentityNotFound("selected diagnostic HID path is unavailable")
    audio_identity_for_index = audio_identity_for_index or (
        lambda index: windows_identity._portaudio_endpoint_identity(index, sounddevice_module)
    )
    hid_container_for_path = hid_container_for_path or windows_identity._setupapi_hid_container_for_path
    try:
        endpoint_id, endpoint_container = audio_identity_for_index(output_index)
        hid_container = hid_container_for_path(hid_path)
    except windows_identity.IdentityResolutionError:
        raise
    except Exception as error:
        # Never retain native exception strings, which can contain PnP IDs or paths.
        raise windows_identity.IdentityNotFound("selected endpoint identity lookup failed") from error
    if not endpoint_id:
        raise windows_identity.IdentityNotFound("selected WASAPI endpoint identity is incomplete")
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


def strict_renderer_verdict(process_exit_code: int | None,
                            receipt: dict[str, object] | None,
                            expected_frames: int,
                            expected_pcm_sha256: str,
                            expected_drain_events: int = 2,
                            expected_tail_wait_ms: int = 0) -> dict[str, str]:
    """Require both a successful process exit and internally consistent JSON."""
    if (isinstance(expected_drain_events, bool) or not isinstance(expected_drain_events, int)
            or not 2 <= expected_drain_events <= 32):
        return {"verdict": "FAIL", "reason": "requested drain-wake count is outside the supported range"}
    if (isinstance(expected_tail_wait_ms, bool) or not isinstance(expected_tail_wait_ms, int)
            or not 0 <= expected_tail_wait_ms <= 100):
        return {"verdict": "FAIL", "reason": "requested tail-wait timeout is outside the supported range"}
    if process_exit_code is None:
        return {"verdict": "FAIL", "reason": "native renderer timed out or did not return an exit code"}
    if process_exit_code != 0:
        return {"verdict": "FAIL", "reason": "native renderer process returned a nonzero exit code"}
    if not isinstance(receipt, dict):
        return {"verdict": "FAIL", "reason": "native renderer did not emit one valid JSON receipt"}
    if receipt.get("schema") != "utl01-native-wasapi-renderer-1" or receipt.get("verdict") != "PASS":
        return {"verdict": "FAIL", "reason": "native renderer JSON did not report the expected PASS schema"}
    if receipt.get("started") is not True:
        return {"verdict": "FAIL", "reason": "WASAPI Start was not confirmed"}
    if (_nonnegative_int(receipt.get("requested_frames")) != expected_frames
            or _nonnegative_int(receipt.get("submitted_frames")) != expected_frames):
        return {"verdict": "FAIL", "reason": "native renderer frame count differs from the retained source"}
    if str(receipt.get("source_pcm_sha256", "")).lower() != expected_pcm_sha256.lower():
        return {"verdict": "FAIL", "reason": "native renderer PCM hash differs from the retained source"}
    for field in ("event_timeouts", "empty_events"):
        if _nonnegative_int(receipt.get(field)) != 0:
            return {"verdict": "FAIL", "reason": f"native renderer reported {field.replace('_', ' ')}"}
    if receipt.get("native_error_hresult") is not None:
        return {"verdict": "FAIL", "reason": "native renderer reported a COM error"}
    buffer_frames = _positive_int(receipt.get("buffer_frames"))
    if buffer_frames is None or expected_frames % buffer_frames != 0:
        return {"verdict": "FAIL", "reason": "source length is not an integer number of complete negotiated buffers"}
    render_events = expected_frames // buffer_frames - 1
    tail_keys = (
        "requested_tail_wait_timeout_ms", "tail_wait_events", "tail_wait_elapsed_qpc_ticks",
        "last_required_drain_qpc_ticks", "tail_wait_start_qpc_ticks", "tail_wait_end_qpc_ticks",
    )
    present_tail_keys = [key in receipt for key in tail_keys]
    if any(present_tail_keys) and not all(present_tail_keys):
        return {"verdict": "FAIL", "reason": "native renderer tail-wait timing fields are incomplete"}
    legacy_tail_receipt = not any(present_tail_keys)
    if legacy_tail_receipt and expected_tail_wait_ms != 0:
        return {"verdict": "FAIL", "reason": "native renderer did not report the requested tail wait"}
    tail_wait_events = 0
    tail_elapsed = 0
    last_required_drain = None
    tail_wait_start = 0
    tail_wait_end = 0
    if not legacy_tail_receipt:
        if (_nonnegative_int(receipt.get("requested_tail_wait_timeout_ms")) != expected_tail_wait_ms
                or (_nonnegative_int(receipt.get("tail_wait_events")) is None)
                or (_nonnegative_int(receipt.get("tail_wait_events")) > 1)):
            return {"verdict": "FAIL", "reason": "native renderer requested or completed tail-wait count is invalid"}
        tail_wait_events = int(receipt["tail_wait_events"])
        tail_elapsed_value = _nonnegative_int(receipt.get("tail_wait_elapsed_qpc_ticks"))
        last_required_drain = _positive_int(receipt.get("last_required_drain_qpc_ticks"))
        tail_wait_start = _nonnegative_int(receipt.get("tail_wait_start_qpc_ticks")) or 0
        tail_wait_end = _nonnegative_int(receipt.get("tail_wait_end_qpc_ticks")) or 0
        if tail_elapsed_value is None:
            return {"verdict": "FAIL", "reason": "native renderer tail-wait duration is invalid"}
        tail_elapsed = tail_elapsed_value
        if expected_tail_wait_ms == 0:
            if tail_wait_events != 0 or tail_elapsed != 0 or tail_wait_start != 0 or tail_wait_end != 0:
                return {"verdict": "FAIL", "reason": "unrequested tail wait recorded events or time"}
        elif tail_elapsed == 0 or last_required_drain is None or tail_wait_start < last_required_drain \
                or tail_wait_end <= tail_wait_start or tail_wait_end - tail_wait_start != tail_elapsed:
            return {"verdict": "FAIL", "reason": "native renderer tail-wait QPC boundaries disagree"}
    expected_events = render_events + expected_drain_events + tail_wait_events
    if (_nonnegative_int(receipt.get("requested_drain_events")) != expected_drain_events
            or _nonnegative_int(receipt.get("drain_events")) != expected_drain_events
            or _nonnegative_int(receipt.get("event_count")) != expected_events):
        return {"verdict": "FAIL", "reason": "native renderer requested/completed drain wakes or event accounting disagree"}
    if not _positive_int(receipt.get("negotiated_period_100ns")):
        return {"verdict": "FAIL", "reason": "actual negotiated WASAPI period is missing"}
    frequency = _positive_int(receipt.get("qpc_frequency"))
    start = _positive_int(receipt.get("stream_start_qpc_ticks"))
    end = _positive_int(receipt.get("stream_end_qpc_ticks"))
    if frequency is None or start is None or end is None or end <= start:
        return {"verdict": "FAIL", "reason": "native renderer QPC timing boundary is invalid"}
    event_timing_fields = (
        "first_event_qpc_ticks", "last_event_qpc_ticks",
        "event_interarrival_total_qpc_ticks", "event_interarrival_mean_us",
    )
    if any(key in receipt for key in event_timing_fields):
        first = _positive_int(receipt.get("first_event_qpc_ticks"))
        last = _positive_int(receipt.get("last_event_qpc_ticks"))
        total = _nonnegative_int(receipt.get("event_interarrival_total_qpc_ticks"))
        mean = receipt.get("event_interarrival_mean_us")
        if (first is None or last is None or total is None
                or not isinstance(mean, (int, float)) or isinstance(mean, bool)
                or not math.isfinite(float(mean)) or last < first
                or first < start or last > end or last - first != total or expected_events < 2
                or not math.isclose(float(mean), total * 1_000_000 / frequency / (expected_events - 1),
                                    rel_tol=1e-9, abs_tol=1e-9)):
            return {"verdict": "FAIL", "reason": "native renderer event QPC sum, range, mean, or count disagrees"}
        if not legacy_tail_receipt:
            if last_required_drain is None or not start <= last_required_drain <= end:
                return {"verdict": "FAIL", "reason": "last required drain QPC is outside the stream interval"}
            expected_last = tail_wait_end if tail_wait_events else last_required_drain
            if last != expected_last:
                return {"verdict": "FAIL", "reason": "last event QPC does not match the final required or optional event"}
            if expected_tail_wait_ms > 0 and (tail_wait_end > end or tail_wait_start < last_required_drain):
                return {"verdict": "FAIL", "reason": "tail-wait QPC interval is outside the stream boundary"}
    for name, observations in (("render_service_us", render_events),
                               ("event_interarrival_us", expected_events - 1)):
        stats = receipt.get(name)
        if not isinstance(stats, dict) or _nonnegative_int(stats.get("observations")) != observations:
            return {"verdict": "FAIL", "reason": f"native renderer {name} accounting is incomplete"}
    return {"verdict": "PASS", "reason": "native renderer submitted the exact source through complete event buffers and completed all requested post-source waits"}


def qualify_target_prefix(full_callback: dict[str, object] | None,
                          final_report: dict[str, object] | None,
                          queue_diagnostics: dict[str, object] | None = None,
                          *, target_frames: int, source_frames: int,
                          source_start_sequence: int) -> dict[str, object]:
    """Qualify a guard-tail prefix while preserving the independent full verdict.

    The target PASS is only available when the full oracle's sole failure is a
    frame-count/bounds shortfall, when its full-source verdict passes, or when
    generation-matched ID 3 evidence localizes the first sequence error after
    the target boundary. The latter does not promote the full-stream verdict.
    """
    if (target_frames <= 0 or source_frames <= 0 or target_frames > source_frames
            or source_frames > utl01.SEQ_MODULUS):
        return {"verdict": "INCONCLUSIVE", "reason": "target/source frame bounds are invalid"}
    if not isinstance(full_callback, dict):
        return {"verdict": "INCONCLUSIVE", "reason": "full callback receipt is unavailable"}
    full_verdict = full_callback.get("verdict")
    full_reason = str(full_callback.get("reason", ""))
    if full_verdict == "INCONCLUSIVE":
        return {"verdict": "INCONCLUSIVE", "reason": "full callback oracle is inconclusive"}
    post_target_sequence_error = (
        full_verdict == "FAIL"
        and full_reason == "firmware playback callback reported sequence, alignment, or deadline errors"
    )
    if (full_verdict == "FAIL" and full_reason not in FRAME_ONLY_CALLBACK_REASONS
            and not post_target_sequence_error):
        return {"verdict": "FAIL", "reason": "full callback failure is not a source-tail-only shortfall"}
    if full_verdict not in ("PASS", "FAIL"):
        return {"verdict": "INCONCLUSIVE", "reason": "full callback receipt has an unknown disposition"}
    if target_frames == source_frames and full_verdict != "PASS":
        return {"verdict": "FAIL", "reason": "full-source target matches the failed full-stream oracle"}
    if not isinstance(final_report, dict):
        return {"verdict": "INCONCLUSIVE", "reason": "fresh final HID report is unavailable"}
    if bool(final_report.get("counter_saturated")):
        return {"verdict": "INCONCLUSIVE", "reason": "firmware callback counters saturated"}
    error_keys = (
        "startup_prefill_exceeded_frames", "invalid_codeword_frames", "sequence_mismatch_frames",
        "missing_frames", "duplicated_frames", "reordered_frames", "callback_budget_overruns", "invalid_bytes",
    )
    errors = {key: int(final_report.get(key, -1)) for key in error_keys}
    if post_target_sequence_error:
        return _qualify_prefix_before_first_discontinuity(
            full_callback, final_report, queue_diagnostics,
            target_frames=target_frames, source_frames=source_frames,
            source_start_sequence=source_start_sequence, errors=errors,
        )
    if any(value != 0 for value in errors.values()):
        return {"verdict": "FAIL", "reason": "firmware callback reported sequence, alignment or deadline errors",
                "errors": errors}
    indexed = _nonnegative_int(final_report.get("indexed_frames"))
    first = _nonnegative_int(final_report.get("first_sequence"))
    last = _nonnegative_int(final_report.get("last_sequence"))
    wraps = _nonnegative_int(final_report.get("wraps"))
    if None in (indexed, first, last, wraps):
        return {"verdict": "INCONCLUSIVE", "reason": "final HID sequence counters are incomplete"}
    expected_first = source_start_sequence & utl01.SEQ_MASK
    span = wraps * utl01.SEQ_MODULUS + last - first + 1
    if first != expected_first:
        return {"verdict": "FAIL", "reason": "firmware callback sequence did not start at the requested source index",
                "observed_first_sequence": first, "expected_first_sequence": expected_first}
    if indexed > source_frames or span != indexed:
        return {"verdict": "FAIL", "reason": "firmware callback count and sequence span disagree",
                "indexed_frames": indexed, "sequence_span_frames": span, "source_frames": source_frames}
    if indexed < target_frames or span < target_frames:
        return {"verdict": "FAIL", "reason": "firmware callback did not reach the target prefix",
                "indexed_frames": indexed, "target_frames": target_frames}
    return {
        "verdict": "PASS",
        "reason": "fresh callback counters show a continuous, error-free target prefix",
        "target_frames": target_frames,
        "indexed_frames": indexed,
        "guard_tail_frames": source_frames - target_frames,
        "full_source_verdict": full_verdict,
        "full_source_reason": full_reason,
        "evidence_scope": "application playback-callback acceptance; not USB OUT wire proof",
    }


def _qualify_prefix_before_first_discontinuity(
        full_callback: dict[str, object],
        final_report: dict[str, object],
        queue_diagnostics: dict[str, object] | None,
        *, target_frames: int, source_frames: int, source_start_sequence: int,
        errors: dict[str, int]) -> dict[str, object]:
    """Use ID 3 to isolate sequence errors that first occur beyond the prefix."""
    nonlocalizable = {
        key: errors[key] for key in (
            "startup_prefill_exceeded_frames", "invalid_codeword_frames",
            "callback_budget_overruns", "invalid_bytes",
        )
    }
    if any(value != 0 for value in nonlocalizable.values()):
        return {"verdict": "FAIL", "reason": "non-localizable callback errors prevent prefix-only qualification",
                "nonlocalizable_errors": nonlocalizable}
    sequence_errors = {key: errors[key] for key in (
        "sequence_mismatch_frames", "missing_frames", "duplicated_frames", "reordered_frames",
    )}
    if not any(value > 0 for value in sequence_errors.values()):
        return {"verdict": "FAIL", "reason": "full callback failed but sequence error counters do not explain it",
                "sequence_errors": sequence_errors}

    if not isinstance(queue_diagnostics, dict) or queue_diagnostics.get("status") != "AVAILABLE":
        return {"verdict": "FAIL", "reason": "ID 3 diagnostics are unavailable to localize the first sequence error"}
    report = queue_diagnostics.get("report")
    association = queue_diagnostics.get("callback_generation_association")
    if (not isinstance(report, dict) or report.get("first_discontinuity_available") is not True
            or report.get("counter_saturated") is not False
            or not isinstance(association, dict) or association.get("status") != "ASSOCIATED"):
        return {"verdict": "INCONCLUSIVE", "reason": "ID 3 first-discontinuity diagnostics are unavailable or saturated"}

    generation = _nonnegative_int(full_callback.get("generation"))
    report_generation = _nonnegative_int(final_report.get("snapshot_generation"))
    associated_generation = _nonnegative_int(association.get("snapshot_generation"))
    per_generation = association.get("per_generation_callback_counters")
    if (generation is None or report_generation is None or associated_generation != report_generation
            or generation != report_generation or not isinstance(per_generation, dict)):
        return {"verdict": "INCONCLUSIVE", "reason": "ID 3 callback counters do not match the failed callback generation"}

    bracket = queue_diagnostics.get("post_read_generation_bracket")
    if not isinstance(bracket, dict) or bracket.get("status") != "STABLE":
        return {"verdict": "INCONCLUSIVE", "reason": "Report 2 did not bracket the ID 3 read in a stable stopped generation"}
    before = bracket.get("before_report")
    after = bracket.get("after_report")
    id3_read_ns = _positive_int(bracket.get("id3_read_completed_monotonic_ns"))
    if not isinstance(before, dict) or not isinstance(after, dict) or id3_read_ns is None:
        return {"verdict": "INCONCLUSIVE", "reason": "Report 2 generation bracket fields are incomplete"}
    before_ns = _positive_int(before.get("host_received_monotonic_ns"))
    after_ns = _positive_int(after.get("host_received_monotonic_ns"))
    final_current_generation = _nonnegative_int(final_report.get("current_generation"))
    before_current_generation = _nonnegative_int(before.get("current_generation"))
    after_current_generation = _nonnegative_int(after.get("current_generation"))
    before_snapshot_generation = _nonnegative_int(before.get("snapshot_generation"))
    after_snapshot_generation = _nonnegative_int(after.get("snapshot_generation"))
    if (None in (before_ns, after_ns, final_current_generation,
                 before_current_generation, after_current_generation,
                 before_snapshot_generation, after_snapshot_generation)
            or before.get("playback_active") is not False
            or after.get("playback_active") is not False
            or before_ns >= id3_read_ns or after_ns <= id3_read_ns
            or before_current_generation != final_current_generation
            or after_current_generation != final_current_generation
            or before_snapshot_generation != report_generation
            or after_snapshot_generation != report_generation):
        return {"verdict": "INCONCLUSIVE", "reason": "Report 2 changed generation or was not fresh across the ID 3 read"}

    expected = _nonnegative_int(per_generation.get("first_discontinuity_expected"))
    received = _nonnegative_int(per_generation.get("first_discontinuity_received"))
    callback_count = _positive_int(per_generation.get("playback_callback_count"))
    discontinuity_callback = _positive_int(per_generation.get("first_discontinuity_callback"))
    frame_offset = _nonnegative_int(per_generation.get("first_discontinuity_frame_offset"))
    expected_first = source_start_sequence & utl01.SEQ_MASK
    observed_first = _nonnegative_int(final_report.get("first_sequence"))
    indexed = _nonnegative_int(final_report.get("indexed_frames"))
    last = _nonnegative_int(final_report.get("last_sequence"))
    wraps = _nonnegative_int(final_report.get("wraps"))
    if None in (expected, received, callback_count, discontinuity_callback, frame_offset,
                observed_first, indexed, last, wraps):
        return {"verdict": "INCONCLUSIVE", "reason": "sequence boundary or ID 3 first-discontinuity fields are incomplete"}
    if (expected == received or discontinuity_callback > callback_count
            or frame_offset >= MAX_UAC_OUT_CALLBACK_FRAMES):
        return {"verdict": "INCONCLUSIVE", "reason": "ID 3 first-discontinuity counters are internally inconsistent"}

    expected_offset = (expected - expected_first) & utl01.SEQ_MASK
    received_offset = (received - expected_first) & utl01.SEQ_MASK
    span = wraps * utl01.SEQ_MODULUS + last - observed_first + 1
    if observed_first != expected_first:
        return {"verdict": "FAIL", "reason": "firmware callback sequence did not start at the requested source index",
                "observed_first_sequence": observed_first, "expected_first_sequence": expected_first}
    if indexed < target_frames or span < target_frames:
        return {"verdict": "FAIL", "reason": "firmware callback did not reach the target prefix",
                "indexed_frames": indexed, "sequence_span_frames": span,
                "target_frames": target_frames}
    if (expected_offset < target_frames or received_offset < target_frames
            or expected_offset > source_frames or received_offset > source_frames):
        return {"verdict": "FAIL", "reason": "first sequence discontinuity is not wholly after the target prefix",
                "first_discontinuity_expected_offset": expected_offset,
                "first_discontinuity_received_offset": received_offset,
                "target_frames": target_frames, "source_frames": source_frames}
    return {
        "verdict": "PASS",
        "reason": "generation-matched ID 3 places the first sequence discontinuity after an error-free target prefix",
        "target_frames": target_frames,
        "indexed_frames": indexed,
        "sequence_span_frames": span,
        "guard_tail_frames": source_frames - target_frames,
        "full_source_verdict": "FAIL",
        "full_source_reason": str(full_callback.get("reason", "")),
        "post_target_sequence_errors": sequence_errors,
        "first_discontinuity": {
            "expected_sequence": expected,
            "received_sequence": received,
            "callback": discontinuity_callback,
            "frame_offset": frame_offset,
            "expected_offset_from_source_start": expected_offset,
            "received_offset_from_source_start": received_offset,
            "snapshot_generation": report_generation,
        },
        "evidence_scope": "application playback-callback evidence; ID 3 localizes errors after the prefix but does not prove USB OUT wire delivery",
    }


def combine_verdict(renderer: dict[str, str], callback: dict[str, object] | None) -> dict[str, str]:
    if renderer.get("verdict") == "FAIL":
        return {"verdict": "FAIL", "reason": "native WASAPI host qualification failed"}
    if renderer.get("verdict") != "PASS":
        return {"verdict": "INCONCLUSIVE", "reason": "native WASAPI host qualification is incomplete"}
    if not isinstance(callback, dict) or callback.get("verdict") == "INCONCLUSIVE":
        return {"verdict": "INCONCLUSIVE", "reason": "firmware callback qualification is incomplete"}
    if callback.get("verdict") != "PASS":
        return {"verdict": "FAIL", "reason": "firmware callback qualification failed"}
    return {"verdict": "PASS", "reason": "native host renderer and selected callback oracle passed"}


def combine_trial_verdicts(renderer: dict[str, str], full_callback: dict[str, object] | None,
                           target_callback: dict[str, object] | None
                           ) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Keep target-prefix results visible without promoting them to whole-trial PASS."""
    full_outcome = combine_verdict(renderer, full_callback)
    target_outcome = combine_verdict(renderer, target_callback)
    overall = dict(full_outcome)
    if full_outcome.get("verdict") != "PASS" and target_outcome.get("verdict") == "PASS":
        overall["reason"] = "full source/guard qualification failed; target prefix passed separately"
        overall["full_stream_verdict"] = str(full_outcome["verdict"])
        overall["target_prefix_verdict"] = "PASS"
    return full_outcome, target_outcome, overall


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _fingerprint(value: object) -> str:
    return hashlib.sha256(str(value).encode("utf-8", errors="surrogatepass")).hexdigest()[:16]


def _positive_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _nonnegative_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _safe_error(error: BaseException) -> dict[str, str]:
    return {"type": type(error).__name__, "detail": "native error text omitted to avoid PnP path or identifier leakage"}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def _validate_and_extract_wav(source_path: Path, raw_pcm_path: Path,
                              source_start_sequence: int = 0) -> dict[str, object]:
    source_path = source_path.resolve()
    if not source_path.is_file():
        raise ValueError("source WAV file does not exist")
    data_offset, data_size, declared_data_size, fmt_info, layout_errors = utl01._riff_data_layout(source_path)
    if layout_errors or data_offset is None or data_size is None or declared_data_size is None or fmt_info is None:
        raise ValueError("source WAV RIFF layout or format is invalid")
    if data_size != declared_data_size or data_size % FRAME_BYTES:
        raise ValueError("source WAV data is truncated or not aligned to complete stereo frames")
    if fmt_info.get("format") not in ("classic PCM", "WAVE_FORMAT_EXTENSIBLE"):
        raise ValueError("source WAV must contain integer PCM16")
    frames = data_size // FRAME_BYTES
    if frames <= 0 or frames > utl01.SEQ_MODULUS:
        raise ValueError("source WAV frame count is outside the UTL sequence window")
    if (fmt_info.get("channels") != CHANNELS or fmt_info.get("sample_rate_hz") != RATE
            or fmt_info.get("container_bits_per_sample") != 16 or fmt_info.get("block_align") != FRAME_BYTES):
        raise ValueError("source WAV must be uncompressed stereo PCM16 at 48 kHz")

    wav_hash_before = _sha256_file(source_path)
    pcm_digest = hashlib.sha256()
    position = 0
    with source_path.open("rb") as source, raw_pcm_path.open("wb") as raw:
        source.seek(data_offset)
        while position < data_size:
            count = min(1 << 20, data_size - position)
            count -= count % FRAME_BYTES
            block = source.read(count)
            if len(block) != count:
                raise ValueError("source WAV data became truncated during extraction")
            block_frames = count // FRAME_BYTES
            expected = utl01.pcm_block(source_start_sequence + position // FRAME_BYTES, block_frames)
            if block != expected:
                raise ValueError("source WAV samples do not match the declared deterministic UTL sequence")
            raw.write(block)
            pcm_digest.update(block)
            position += count
    wav_hash_after = _sha256_file(source_path)
    if wav_hash_before != wav_hash_after:
        raise ValueError("source WAV changed during validation")
    return {
        "frames": frames,
        "pcm_bytes": data_size,
        "pcm_sha256": pcm_digest.hexdigest(),
        "wav_bytes": source_path.stat().st_size,
        "wav_sha256": wav_hash_after,
        "sample_rate_hz": RATE,
        "channels": CHANNELS,
        "bits_per_sample": 16,
        "first_sequence": source_start_sequence & utl01.SEQ_MASK,
        "wav_format": str(fmt_info.get("format")),
    }


def _safe_output_info(sounddevice_module, output_index: int) -> dict[str, object]:
    if isinstance(output_index, bool) or not isinstance(output_index, int) or output_index < 0:
        raise windows_identity.IdentityNotFound("an explicit nonnegative WASAPI output-device index is required")
    try:
        info = sounddevice_module.query_devices(output_index)
        host_api = str(sounddevice_module.query_hostapis(info["hostapi"])["name"])
    except Exception as error:
        raise windows_identity.IdentityNotFound("selected WASAPI output-device index is unavailable") from error
    if "WASAPI" not in host_api.upper():
        raise windows_identity.IdentityNotFound("selected output-device index is not a Windows WASAPI endpoint")
    maximum = int(info.get("max_output_channels", 0))
    if maximum < CHANNELS:
        raise windows_identity.IdentityNotFound("selected WASAPI endpoint does not expose stereo output")
    return {
        "portaudio_device_index": output_index,
        "host_api": "WASAPI",
        "channels_requested": CHANNELS,
        "maximum_output_channels": maximum,
        "default_sample_rate_hz": float(info.get("default_samplerate", 0.0)),
    }


def _fresh_inactive_baseline(reader, timeout_seconds: float) -> tuple[dict[str, object] | None, dict[str, object]]:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        snapshot = reader.snapshot()
        reports = snapshot.get("reports", [])
        if reports and not bool(reports[-1].get("playback_active")):
            return dict(reports[-1]), snapshot
        if snapshot.get("reader_error"):
            return None, snapshot
        time.sleep(0.02)
    return None, reader.snapshot()


def _qpc_to_perf_ns(ticks: object, frequency: object) -> int | None:
    if (isinstance(ticks, bool) or not isinstance(ticks, int)
            or isinstance(frequency, bool) or not isinstance(frequency, int) or frequency <= 0):
        return None
    return round(ticks * 1_000_000_000 / frequency)


def _source_hashes() -> dict[str, dict[str, object]]:
    paths = {
        "native_wasapi_playback.py": Path(__file__).resolve(),
        "NativeWasapiRenderer.csproj": RENDERER_PROJECT,
        "NativeWasapiRenderer.cs": RENDERER_PROGRAM,
        "utl01.py": Path(utl01.__file__).resolve(),
        "windows_identity.py": Path(windows_identity.__file__).resolve(),
    }
    return {
        name: {"bytes": path.stat().st_size, "sha256": _sha256_file(path)}
        for name, path in paths.items()
    }


def _build_renderer(output_dir: Path) -> tuple[Path, str, str, int]:
    """Build using the project's normal obj path; only redirect final output."""
    dotnet = os.environ.get("DOTNET_HOST_PATH", "dotnet")
    output_dir.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [dotnet, "build", str(RENDERER_PROJECT), "--configuration", "Release", "--nologo",
         "--output", str(output_dir)],
        capture_output=True, text=True, check=False,
    )
    if completed.returncode != 0:
        if completed.stdout:
            sys.stderr.write(completed.stdout)
        if completed.stderr:
            sys.stderr.write(completed.stderr)
        raise RuntimeError("dotnet build failed for the native WASAPI renderer")
    dll = output_dir / "NativeWasapiRenderer.dll"
    if not dll.is_file():
        raise RuntimeError("dotnet build completed without the native renderer assembly")
    sdk = subprocess.run([dotnet, "--version"], capture_output=True, text=True, check=False)
    if sdk.returncode != 0:
        raise RuntimeError("could not identify the installed .NET SDK")
    return dll, _sha256_file(dll), sdk.stdout.strip(), dll.stat().st_size


def _parse_json_receipt(stdout: str) -> dict[str, object] | None:
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if len(lines) != 1:
        return None
    try:
        value = json.loads(lines[0])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _safe_renderer_json(receipt: dict[str, object] | None) -> dict[str, object] | None:
    if not isinstance(receipt, dict):
        return None
    safe: dict[str, object] = {}
    if receipt.get("schema") == "utl01-native-wasapi-renderer-1":
        safe["schema"] = receipt["schema"]
    if receipt.get("verdict") in ("PASS", "FAIL", "INCONCLUSIVE"):
        safe["verdict"] = receipt["verdict"]
    if isinstance(receipt.get("started"), bool):
        safe["started"] = receipt["started"]
    for key in (
        "sample_rate_hz", "channels", "bits_per_sample",
        "requested_frames", "submitted_frames", "requested_period_100ns", "effective_period_100ns",
        "negotiated_period_100ns", "default_device_period_100ns", "minimum_device_period_100ns",
        "buffer_frames", "event_count", "empty_events", "event_timeouts",
        "requested_drain_events", "drain_events",
        "requested_tail_wait_timeout_ms", "tail_wait_events", "tail_wait_elapsed_qpc_ticks",
        "last_required_drain_qpc_ticks", "tail_wait_start_qpc_ticks", "tail_wait_end_qpc_ticks",
        "stream_start_qpc_ticks", "stream_end_qpc_ticks", "qpc_frequency", "event_interarrival_us",
        "first_event_qpc_ticks", "last_event_qpc_ticks", "event_interarrival_total_qpc_ticks",
        "event_interarrival_mean_us",
        "render_service_us", "source_pcm_sha256",
    ):
        value = receipt.get(key)
        if key in ("event_interarrival_us", "render_service_us"):
            stats = _safe_stats(value)
            if stats is not None:
                safe[key] = stats
        elif key == "source_pcm_sha256":
            if isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value):
                safe[key] = value.lower()
        elif isinstance(value, int) and not isinstance(value, bool):
            safe[key] = value
        elif isinstance(value, float) and math.isfinite(value):
            safe[key] = value
    reason = receipt.get("reason")
    if reason in (
        "exclusive event-driven WASAPI submitted the exact source frame count and completed requested post-source event waits",
        "native WASAPI render failed strict frame or event criteria",
        "native render setup or service failed",
    ):
        safe["reason"] = reason
    stage = receipt.get("failure_stage")
    if isinstance(stage, str) and re.fullmatch(r"[a-z0-9-]{1,64}", stage):
        safe["failure_stage"] = stage
    hresult = receipt.get("native_error_hresult")
    if isinstance(hresult, str) and HRESULT_RE.fullmatch(hresult):
        safe["native_error_hresult"] = hresult
    return safe


def _safe_stats(value: object) -> dict[str, int] | None:
    if not isinstance(value, dict):
        return None
    fields = ("observations", "p50", "p95", "p99", "maximum")
    parsed = {field: _nonnegative_int(value.get(field)) for field in fields}
    if any(item is None for item in parsed.values()):
        return None
    return {field: int(parsed[field]) for field in fields}


def _safe_stage_lines(stderr: str) -> list[str]:
    return [line for line in stderr.splitlines() if STAGE_RE.fullmatch(line)][:1024]


def _public_hid_report(report: dict[str, object] | None) -> dict[str, object] | None:
    if report is None:
        return None
    fields = (
        "host_received_monotonic_ns", "playback_active", "current_generation", "snapshot_generation",
        "snapshot_matches_current_generation", "callback_seen", "counter_saturated", "indexed_frames",
        "wraps", "first_sequence", "last_sequence", "startup_prefill_exceeded_frames",
        "invalid_codeword_frames", "sequence_mismatch_frames", "missing_frames", "duplicated_frames",
        "reordered_frames", "callback_budget_overruns", "invalid_bytes", "report_sequence", "uptime_ms",
    )
    return {field: report[field] for field in fields if field in report}


def _reader_error_type(value: object) -> str | None:
    if not value:
        return None
    prefix = str(value).split(":", 1)[0]
    return prefix if prefix.isidentifier() and len(prefix) <= 64 else "ReaderError"


def _write_receipt(path: Path, receipt: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _same_file_or_path(left: Path, right: Path) -> bool:
    if left.resolve() == right.resolve():
        return True
    return left.exists() and right.exists() and os.path.samefile(left, right)


def _run_native_process(dll: Path, endpoint_id: str, pcm_path: Path, *, frames: int,
                        pcm_sha256: str, period_hns: int, drain_events: int = 2,
                        tail_wait_ms: int = 0,
                        timeout_seconds: float) -> tuple[
                            int | None, dict[str, object] | None, dict[str, object], list[str]
                        ]:
    environment = os.environ.copy()
    # The private Core Audio endpoint ID is passed through env rather than argv and is never retained.
    environment["UTL01_WASAPI_DEVICE_ID"] = endpoint_id
    command = [
        os.environ.get("DOTNET_HOST_PATH", "dotnet"), str(dll),
        "--pcm", str(pcm_path), "--frames", str(frames), "--sha256", pcm_sha256,
        "--sample-rate", str(RATE), "--channels", str(CHANNELS), "--bits", "16",
        "--period-hns", str(period_hns), "--drain-events", str(drain_events),
        "--tail-wait-ms", str(tail_wait_ms),
        "--timeout-seconds", str(timeout_seconds),
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, check=False,
                                   timeout=timeout_seconds + 15.0, env=environment)
    except subprocess.TimeoutExpired as error:
        stderr = error.stderr.decode(errors="replace") if isinstance(error.stderr, bytes) else (error.stderr or "")
        return None, None, {"exit_code": None, "timed_out": True, "stdout_json_valid": False}, _safe_stage_lines(stderr)
    native = _parse_json_receipt(completed.stdout)
    process = {
        "exit_code": completed.returncode,
        "timed_out": False,
        "stdout_json_valid": native is not None,
        "stderr_other_output_present": bool(completed.stderr and not _safe_stage_lines(completed.stderr)),
    }
    return completed.returncode, native, process, _safe_stage_lines(completed.stderr)


def _initial_receipt() -> dict[str, object]:
    return {
        "schema": SCHEMA,
        "created_utc": _utc_now(),
        "verdict": "INCONCLUSIVE",
        "reason": "trial did not reach adjudication",
        "evidence_scope": {
            "native_host": "exclusive event-driven IAudioClient source submissions followed by configurable post-source event waits; extra waits do not submit more source frames",
            "firmware": "fresh application playback-callback counters; not confirmed USB OUT wire delivery",
            "latency": "output-only host servicing is not USB transfer, roundtrip or acoustic latency",
            "callback_clock_boundary": "Windows QPC converted to Python perf_counter_ns for HID bracketing; no independent clock calibration",
        },
        "selected_output": None,
        "pnp_binding": {"verified": False, "binding_method": "windows-pnp-container-id"},
        "source": None,
        "implementation": None,
        "renderer_process": None,
        "renderer_stage_log": [],
        "renderer": None,
        "renderer_qualification": None,
        "firmware_full_callback": None,
        "firmware_target_callback": None,
        "firmware_queue_diagnostics": {
            "status": "NOT-AVAILABLE", "verdict": "INCONCLUSIVE",
            "reason": "post-stream HID Feature report was not read",
        },
        "hid": {"device_selected": False, "device_identity": None},
        "full_stream": None,
        "target_stream": None,
    }


def _run_trial(args: argparse.Namespace, receipt_path: Path) -> tuple[dict[str, object], int]:
    receipt = _initial_receipt()
    receipt["requested_drain_events"] = args.drain_events
    tail_wait_ms = getattr(args, "tail_wait_ms", 0)
    receipt["requested_tail_wait_timeout_ms"] = tail_wait_ms
    reader = None
    if sys.platform != "win32":
        receipt.update(verdict="INCONCLUSIVE", reason="direct WASAPI is available only on Windows")
        _write_receipt(receipt_path, receipt)
        return receipt, 2
    if args.period_hns <= 0 or args.timeout_seconds <= 0 or args.hid_timeout <= 0:
        raise ValueError("period and timeout values must be positive")
    if (isinstance(args.drain_events, bool) or not isinstance(args.drain_events, int)
            or not 2 <= args.drain_events <= 32):
        raise ValueError("drain event count must be between 2 and 32")
    if (isinstance(tail_wait_ms, bool) or not isinstance(tail_wait_ms, int)
            or not 0 <= tail_wait_ms <= 100):
        raise ValueError("tail-wait timeout must be between 0 and 100 milliseconds")
    if args.target_frames is not None and args.target_frames <= 0:
        raise ValueError("target frame count must be positive")

    with tempfile.TemporaryDirectory(prefix="utl01-native-wasapi-") as temporary:
        temp = Path(temporary)
        pcm_path = temp / "source.pcm"
        source = _validate_and_extract_wav(Path(args.source_wav), pcm_path, args.source_start_sequence)
        target_frames = args.target_frames or int(source["frames"])
        if target_frames > int(source["frames"]):
            raise ValueError("target frame count cannot exceed the validated source WAV")
        receipt["source"] = {**source, "target_frames": target_frames,
                              "guard_tail_frames": int(source["frames"]) - target_frames}
        receipt["implementation"] = {
            "source_files": _source_hashes(),
            "git_revision": _git_revision(),
            "dotnet_sdk": None,
            "renderer_assembly_sha256": None,
            "renderer_assembly_bytes": None,
        }

        try:
            import sounddevice as sd
        except ImportError as error:
            raise RuntimeError("pinned sounddevice dependency is unavailable") from error
        output_info = _safe_output_info(sd, args.output_device)
        if args.diagnostic_serial == "":
            raise windows_identity.IdentityNotFound("exact diagnostic HID serial selection is required")
        devices = utl01.enumerate_diagnostic_devices()
        hid_matches = [item for item in devices if item["serial"] == args.diagnostic_serial]
        if len(hid_matches) != 1:
            raise windows_identity.IdentityNotFound("exact selected diagnostic HID serial was not unique")
        hid_info = hid_matches[0]
        # This fail-closed PnP join occurs before any audio stream is opened.
        binding = verify_output_hid_binding(args.output_device, hid_info["path"], sd)
        audio_identity = windows_identity._portaudio_endpoint_identity(args.output_device, sd)
        endpoint_id = audio_identity.endpoint_id
        if not endpoint_id:
            raise windows_identity.IdentityNotFound("selected WASAPI endpoint identity is incomplete")
        if (_fingerprint(endpoint_id) != binding["playback_endpoint_fingerprint"]
                or _fingerprint(audio_identity.container_id) != binding["container_fingerprint"]):
            raise windows_identity.IdentityMismatch("selected endpoint identity changed during PnP binding")
        receipt["selected_output"] = output_info
        receipt["pnp_binding"] = binding

        wasapi = sd.WasapiSettings(exclusive=True, auto_convert=False, explicit_sample_format=True)
        sd.check_output_settings(device=args.output_device, channels=CHANNELS, dtype="int16",
                                 samplerate=RATE, extra_settings=wasapi)
        dll, assembly_hash, sdk_version, assembly_bytes = _build_renderer(temp / "renderer-bin")
        receipt["implementation"]["dotnet_sdk"] = sdk_version
        receipt["implementation"]["renderer_assembly_sha256"] = assembly_hash
        receipt["implementation"]["renderer_assembly_bytes"] = assembly_bytes

        reader = utl01.HidStatusReader(hid_info)
        try:
            reader.start()
        except Exception:
            try:
                reader.device.close()
            except Exception:
                pass
            raise
        if not reader.wait_for_report(args.hid_timeout):
            receipt["hid"] = {"device_selected": True, "device_identity": "redacted",
                              "reader_error_type": "NoFreshReport"}
            receipt.update(verdict="INCONCLUSIVE", reason="fresh HID status baseline was not available; audio stream was not opened")
            reader.close()
            _write_receipt(receipt_path, receipt)
            return receipt, 2
        try:
            baseline, baseline_snapshot = _fresh_inactive_baseline(reader, args.hid_timeout)
        except Exception:
            reader.close()
            raise
        if baseline is None:
            receipt["hid"] = {
                "device_selected": True, "device_identity": "redacted",
                "reader_error_type": _reader_error_type(baseline_snapshot.get("reader_error")),
                "baseline_inactive": False,
            }
            receipt.update(verdict="INCONCLUSIVE", reason="fresh inactive playback baseline unavailable; audio stream was not opened")
            reader.close()
            _write_receipt(receipt_path, receipt)
            return receipt, 2
        receipt["hid"] = {"device_selected": True, "device_identity": "redacted",
                          "baseline": _public_hid_report(baseline)}

        try:
            native_exit, native_raw, process_receipt, stage_log = _run_native_process(
                dll, endpoint_id, pcm_path, frames=int(source["frames"]),
                pcm_sha256=str(source["pcm_sha256"]), period_hns=args.period_hns,
                drain_events=args.drain_events,
                tail_wait_ms=tail_wait_ms,
                timeout_seconds=args.timeout_seconds,
            )
        except Exception as error:
            native_exit, native_raw = None, None
            process_receipt = {"exit_code": None, "timed_out": False,
                               "stdout_json_valid": False, "execution_error_type": type(error).__name__}
            stage_log = []
        native = _safe_renderer_json(native_raw)
        receipt["renderer_process"] = process_receipt
        receipt["renderer_stage_log"] = stage_log
        receipt["renderer"] = native
        renderer_verdict = strict_renderer_verdict(
            native_exit, native_raw, int(source["frames"]), str(source["pcm_sha256"]),
            expected_drain_events=args.drain_events,
            expected_tail_wait_ms=tail_wait_ms,
        )
        receipt["renderer_qualification"] = renderer_verdict

        callback_full = None
        target_callback = None
        start_ns = _qpc_to_perf_ns(
            native_raw.get("stream_start_qpc_ticks") if native_raw else None,
            native_raw.get("qpc_frequency") if native_raw else None,
        )
        end_ns = _qpc_to_perf_ns(
            native_raw.get("stream_end_qpc_ticks") if native_raw else None,
            native_raw.get("qpc_frequency") if native_raw else None,
        )
        after_ns = end_ns if end_ns is not None else time.perf_counter_ns()
        try:
            hid_snapshot, final_report, queue_diagnostics = _read_final_status_and_queue_diagnostics(
                reader, after_ns, args.hid_timeout
            )
            receipt["firmware_queue_diagnostics"] = queue_diagnostics
        finally:
            reader.close()
        reports = list(hid_snapshot.get("reports", []))
        if native_raw is not None and baseline is not None:
            callback_full = utl01.qualify_playback_callback_receipt(
                baseline, reports,
                source_start_sequence=int(source["first_sequence"]),
                source_frames=int(source["frames"]),
                minimum_frames=int(source["frames"]),
                stream_start_ns=start_ns,
                stream_end_ns=end_ns,
                device_serial=args.diagnostic_serial,
                audio_hid_container_binding_verified=bool(binding.get("verified")),
                report_overflow=bool(hid_snapshot.get("report_buffer_overflow")),
                malformed_reports=int(hid_snapshot.get("malformed_reports", 0)),
                reader_error=_reader_error_type(hid_snapshot.get("reader_error")),
            )
            target_callback = qualify_target_prefix(
                callback_full, final_report, queue_diagnostics,
                target_frames=target_frames,
                source_frames=int(source["frames"]),
                source_start_sequence=int(source["first_sequence"]),
            )
        else:
            callback_full = {
                "verdict": "INCONCLUSIVE",
                "reason": "native renderer did not return a complete QPC stream boundary",
                "evidence_scope": "fresh application playback-callback status; not on-wire USB transfer proof",
            }
            target_callback = {"verdict": "INCONCLUSIVE", "reason": "full callback result is unavailable"}

        receipt["firmware_full_callback"] = callback_full
        receipt["firmware_target_callback"] = target_callback
        receipt["hid"].update({
            "reports_received": len(reports),
            "malformed_reports": int(hid_snapshot.get("malformed_reports", 0)),
            "report_buffer_overflow": bool(hid_snapshot.get("report_buffer_overflow")),
            "reader_error_type": _reader_error_type(hid_snapshot.get("reader_error")),
            "final": _public_hid_report(final_report),
        })
        full_outcome, target_outcome, primary = combine_trial_verdicts(
            renderer_verdict, callback_full, target_callback)
        receipt["full_stream"] = full_outcome
        receipt["target_stream"] = target_outcome
        receipt.update(primary)
        _write_receipt(receipt_path, receipt)
        return receipt, {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2}[str(receipt["verdict"])]


def _read_final_status_and_queue_diagnostics(reader, after_ns: int,
                                             timeout_seconds: float) -> tuple[
                                                 dict[str, object], dict[str, object] | None,
                                                 dict[str, object]
                                             ]:
    """Wait for final interrupt status, then bracket ID 3 with control Report 2 reads."""
    try:
        reader.wait_for_after(after_ns, timeout_seconds)
    except Exception:
        pass
    try:
        snapshot = reader.snapshot()
        if not isinstance(snapshot, dict):
            snapshot = {}
    except Exception:
        snapshot = {}
    reports = snapshot.get("reports", [])
    final_report = None
    if reports and isinstance(reports[-1], dict):
        candidate = reports[-1]
        received_ns = _nonnegative_int(candidate.get("host_received_monotonic_ns"))
        if received_ns is not None and received_ns >= after_ns:
            final_report = dict(candidate)
    control_getter = getattr(reader, "read_status_control", None)
    before_report = None
    if callable(control_getter):
        try:
            before_report = control_getter()
        except Exception:
            before_report = None
    queue_result = _read_queue_diagnostics(reader, before_report or final_report)
    id3_read_ns = _positive_int(queue_result.get("host_received_monotonic_ns"))
    if queue_result.get("status") == "AVAILABLE":
        after_report = None
        try:
            if callable(control_getter):
                after_report = control_getter()
        except Exception:
            after_report = None
        before_ns = _positive_int(before_report.get("host_received_monotonic_ns")) if before_report else None
        after_control_ns = _positive_int(after_report.get("host_received_monotonic_ns")) if after_report else None
        reference_report = before_report or final_report
        if (before_report is None or after_report is None or id3_read_ns is None
                or before_ns is None or after_control_ns is None):
            queue_result["post_read_generation_bracket"] = {
                "status": "INCONCLUSIVE",
                "reason": "ordered control Report 2 reads around ID 3 were unavailable",
                "id3_read_completed_monotonic_ns": id3_read_ns,
                "before_report": _public_hid_report(before_report),
                "after_report": _public_hid_report(after_report),
            }
        else:
            before_snapshot_generation = _nonnegative_int(before_report.get("snapshot_generation"))
            after_snapshot_generation = _nonnegative_int(after_report.get("snapshot_generation"))
            before_current_generation = _nonnegative_int(before_report.get("current_generation"))
            after_current_generation = _nonnegative_int(after_report.get("current_generation"))
            reference_snapshot_generation = (
                _nonnegative_int(reference_report.get("snapshot_generation")) if reference_report else None
            )
            reference_current_generation = (
                _nonnegative_int(reference_report.get("current_generation")) if reference_report else None
            )
            stable = (
                before_ns < id3_read_ns < after_control_ns
                and before_report.get("playback_active") is False
                and after_report.get("playback_active") is False
                and before_snapshot_generation is not None
                and before_snapshot_generation == after_snapshot_generation
                and before_snapshot_generation == reference_snapshot_generation
                and before_current_generation is not None
                and before_current_generation == after_current_generation
                and before_current_generation == reference_current_generation
            )
            queue_result["post_read_generation_bracket"] = {
                "status": "STABLE" if stable else "CHANGED",
                "id3_read_completed_monotonic_ns": id3_read_ns,
                "before_report": _public_hid_report(before_report),
                "after_report": _public_hid_report(after_report),
                "transport": "ordered HID control GET_REPORT Input ID 2 / Feature ID 3 / Input ID 2 on one serialized handle",
            }
    return snapshot, final_report, queue_result


def _read_queue_diagnostics(reader, final_report: dict[str, object] | None) -> dict[str, object]:
    """Read optional ID 3 once; its observations do not enter playback verdicts."""
    getter = getattr(reader, "read_queue_diagnostics", None)
    if not callable(getter):
        return {"status": "NOT-AVAILABLE", "verdict": "INCONCLUSIVE",
                "reason": "selected HID reader does not expose Feature report ID 3"}
    try:
        result = getter()
    except Exception as error:
        return {"status": "NOT-AVAILABLE", "verdict": "INCONCLUSIVE",
                "reason_type": type(error).__name__,
                "reason": "HID Feature GET_REPORT failed"}
    if not isinstance(result, dict) or result.get("status") not in ("AVAILABLE", "NOT-AVAILABLE"):
        return {"status": "NOT-AVAILABLE", "verdict": "INCONCLUSIVE",
                "reason": "HID Feature GET_REPORT returned an invalid result shape"}
    if result.get("status") == "NOT-AVAILABLE":
        reason_type = result.get("reason_type")
        return {"status": "NOT-AVAILABLE", "verdict": "INCONCLUSIVE",
                "reason_type": reason_type if isinstance(reason_type, str)
                and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", reason_type) else None,
                "reason": "firmware or HIDAPI did not provide valid queue diagnostics"}

    report = result.get("report")
    safe_report = _safe_queue_report(report)
    if safe_report is None or safe_report.get("queue_diagnostics_available") is not True:
        return {"status": "NOT-AVAILABLE", "verdict": "INCONCLUSIVE",
                "reason": "HID Feature report ID 3 was malformed or diagnostics were unavailable"}

    callback_fields = (
        "playback_callback_count", "playback_callback_bytes", "first_discontinuity_callback",
        "first_discontinuity_expected", "first_discontinuity_received",
        "first_discontinuity_frame_offset", "last_callback_byte_length",
    )
    cumulative_fields = (
        "full_events", "stale_packets", "invalid_packets", "fifo_overflow_observations",
        "fifo_high_water_bytes", "fifo_capacity_bytes", "enqueued_packets", "dequeued_packets",
        "enqueued_bytes", "dequeued_bytes",
    )
    current_generation = _nonnegative_int(final_report.get("current_generation")) if final_report else None
    snapshot_generation = _nonnegative_int(final_report.get("snapshot_generation")) if final_report else None
    snapshot_matches = final_report.get("snapshot_matches_current_generation") if final_report else None
    association = {
        "status": "ASSOCIATED" if snapshot_generation is not None else "INCONCLUSIVE",
        "source": "pre_id3_control_report_2.snapshot_generation",
        "snapshot_generation": snapshot_generation,
        "current_generation": current_generation,
        "snapshot_matches_current_generation": (
            bool(snapshot_matches) if isinstance(snapshot_matches, bool) else None
        ),
        "per_generation_callback_counters": {key: safe_report[key] for key in callback_fields},
        "scope": "callback count, bytes, and discontinuity fields belong to snapshot_generation; current_generation is context",
    }
    return {
        "status": "AVAILABLE",
        "verdict": "OBSERVED",
        "report_id": 3,
        "transport": "HID control GET_REPORT Feature; one post-stream read",
        "host_received_monotonic_ns": _nonnegative_int(result.get("host_received_monotonic_ns")),
        "report": {
            "queue_diagnostics_available": safe_report["queue_diagnostics_available"],
            "first_discontinuity_available": safe_report["first_discontinuity_available"],
            "fifo_observation_available": safe_report["fifo_observation_available"],
            "counter_saturated": safe_report["counter_saturated"],
            "queued_packets": safe_report["queued_packets"],
            "queue_high_water_packets": safe_report["queue_high_water_packets"],
        },
        "callback_generation_association": association,
        "cumulative_since_boot": {
            "generation_association": "none; cumulative queue/FIFO counters since boot",
            "fields": {key: safe_report[key] for key in cumulative_fields},
        },
    }


def _safe_queue_report(report: object) -> dict[str, object] | None:
    if not isinstance(report, dict):
        return None
    bool_fields = (
        "queue_diagnostics_available", "first_discontinuity_available",
        "fifo_observation_available", "counter_saturated",
    )
    numeric_fields = (
        "queued_packets", "queue_high_water_packets", "full_events", "stale_packets",
        "invalid_packets", "fifo_overflow_observations", "fifo_high_water_bytes",
        "fifo_capacity_bytes", "enqueued_packets", "dequeued_packets", "enqueued_bytes",
        "dequeued_bytes", "playback_callback_count", "playback_callback_bytes",
        "first_discontinuity_callback", "first_discontinuity_expected",
        "first_discontinuity_received", "first_discontinuity_frame_offset",
        "last_callback_byte_length",
    )
    safe: dict[str, object] = {}
    for key in bool_fields:
        if not isinstance(report.get(key), bool):
            return None
        safe[key] = report[key]
    for key in numeric_fields:
        value = _nonnegative_int(report.get(key))
        if value is None:
            return None
        safe[key] = value
    return safe


def run_self_tests() -> dict[str, object]:
    """Small built-in checks used by the no-device CLI path."""
    checks = 0
    sample = bytes((1, 2, 3, 4, 5, 6, 7, 8))
    digest = hashlib.sha256(sample).hexdigest()
    validate_pcm_payload(sample, 2, digest)
    checks += 1
    try:
        validate_pcm_payload(sample[:-1], 2, digest)
        raise AssertionError("partial PCM frame accepted")
    except ValueError:
        checks += 1
    try:
        validate_pcm_payload(sample, 2, "0" * 64)
        raise AssertionError("incorrect PCM hash accepted")
    except ValueError:
        checks += 1
    good_native = _good_renderer_receipt(8, "a" * 64)
    if strict_renderer_verdict(0, good_native, 8, "a" * 64)["verdict"] != "PASS":
        raise AssertionError("valid native receipt failed")
    checks += 1
    if strict_renderer_verdict(2, good_native, 8, "a" * 64)["verdict"] != "FAIL":
        raise AssertionError("nonzero process exit was accepted")
    checks += 1
    if strict_renderer_verdict(0, {**good_native, "submitted_frames": 7}, 8, "a" * 64)["verdict"] != "FAIL":
        raise AssertionError("short render receipt was accepted")
    checks += 1
    try:
        verify_output_hid_binding(
            3, b"hid-path", object(),
            audio_identity_for_index=lambda _index: ("private-endpoint", "{00000000-0000-0000-0000-000000000001}"),
            hid_container_for_path=lambda _path: "{00000000-0000-0000-0000-000000000002}",
        )
        raise AssertionError("PnP ContainerId mismatch was accepted")
    except windows_identity.IdentityMismatch:
        checks += 1
    target_report = _target_report(indexed=8, first=10, last=17, wraps=0)
    tail_short = {
        "verdict": "FAIL",
        "reason": "firmware callback sequence bounds/count differ from the transmitted WAV",
        "generation": 5,
        "indexed_frames": 8,
    }
    target = qualify_target_prefix(tail_short, target_report, target_frames=8, source_frames=12,
                                   source_start_sequence=10)
    if target["verdict"] != "PASS":
        raise AssertionError("valid guard-tail target prefix failed")
    checks += 1
    full = qualify_target_prefix({"verdict": "PASS", "reason": "all frames"},
                                 _target_report(indexed=12, first=10, last=21, wraps=0),
                                 target_frames=12, source_frames=12, source_start_sequence=10)
    if full["verdict"] != "PASS":
        raise AssertionError("valid full-stream callback receipt failed")
    checks += 1
    return {"schema": "utl01-native-wasapi-python-self-test-1", "verdict": "PASS",
            "assertions": checks, "device_queries": 0, "audio_stream_opened": False}


def _target_report(*, indexed: int, first: int, last: int, wraps: int) -> dict[str, object]:
    return {
        "indexed_frames": indexed, "first_sequence": first, "last_sequence": last, "wraps": wraps,
        "counter_saturated": False, "startup_prefill_exceeded_frames": 0,
        "invalid_codeword_frames": 0, "sequence_mismatch_frames": 0, "missing_frames": 0,
        "duplicated_frames": 0, "reordered_frames": 0, "callback_budget_overruns": 0, "invalid_bytes": 0,
    }


def _good_renderer_receipt(frames: int, digest: str, drain_events: int = 2, *,
                           tail_wait_ms: int = 0, tail_wait_events: int = 0) -> dict[str, object]:
    buffer_frames = 4
    render_events = frames // buffer_frames - 1
    event_count = render_events + drain_events + tail_wait_events
    event_intervals = event_count - 1
    first_event = 110
    last_required_drain = first_event + (render_events + drain_events - 1) * 100
    tail_elapsed = (30_000 if tail_wait_events else 70_000) if tail_wait_ms else 0
    tail_start = last_required_drain + 10 if tail_wait_ms else 0
    tail_end = tail_start + tail_elapsed if tail_wait_ms else 0
    last_event = tail_end if tail_wait_events else last_required_drain
    interval_total = last_event - first_event
    stream_end = (tail_end + 10 if tail_wait_ms else last_event + 90)
    return {
        "schema": "utl01-native-wasapi-renderer-1", "verdict": "PASS", "started": True,
        "requested_frames": frames, "submitted_frames": frames, "source_pcm_sha256": digest,
        "event_timeouts": 0, "empty_events": 0, "buffer_frames": buffer_frames,
        "requested_drain_events": drain_events, "drain_events": drain_events,
        "requested_tail_wait_timeout_ms": tail_wait_ms,
        "tail_wait_events": tail_wait_events,
        "tail_wait_elapsed_qpc_ticks": tail_elapsed,
        "last_required_drain_qpc_ticks": last_required_drain,
        "tail_wait_start_qpc_ticks": tail_start,
        "tail_wait_end_qpc_ticks": tail_end,
        "event_count": event_count,
        "negotiated_period_100ns": 10000, "qpc_frequency": 10_000_000,
        "stream_start_qpc_ticks": 100, "stream_end_qpc_ticks": stream_end,
        "first_event_qpc_ticks": first_event, "last_event_qpc_ticks": last_event,
        "event_interarrival_total_qpc_ticks": interval_total,
        "event_interarrival_mean_us": interval_total * 1_000_000 / 10_000_000 / event_intervals,
        "render_service_us": {"observations": render_events},
        "event_interarrival_us": {"observations": event_count - 1},
        "native_error_hresult": None,
    }


def _git_revision() -> str | None:
    try:
        repo_root = Path(__file__).resolve().parents[4]
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo_root,
                                capture_output=True, text=True, timeout=5, check=False)
        value = result.stdout.strip()
        return value if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", value) else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _command_build_only() -> int:
    try:
        with tempfile.TemporaryDirectory(prefix="utl01-native-wasapi-build-") as temporary:
            dll, digest, sdk, byte_count = _build_renderer(Path(temporary) / "output")
            result = {
                "schema": "utl01-native-wasapi-build-1", "verdict": "PASS",
                "dotnet_sdk": sdk, "assembly_bytes": byte_count,
                "assembly_sha256": digest, "device_queries": 0, "audio_stream_opened": False,
            }
        print(json.dumps(result, indent=2))
        return 0
    except Exception as error:
        print(json.dumps({"schema": "utl01-native-wasapi-build-1", "verdict": "FAIL",
                          "error": _safe_error(error), "device_queries": 0,
                          "audio_stream_opened": False}, indent=2), file=sys.stderr)
        return 1


def _command_self_test() -> int:
    try:
        python_test = run_self_tests()
        with tempfile.TemporaryDirectory(prefix="utl01-native-wasapi-selftest-") as temporary:
            dll, digest, sdk, byte_count = _build_renderer(Path(temporary) / "output")
            completed = subprocess.run(
                [os.environ.get("DOTNET_HOST_PATH", "dotnet"), "--roll-forward", "Major",
                 str(dll), "--self-test"],
                capture_output=True, text=True, timeout=30, check=False,
            )
            native_test = _parse_json_receipt(completed.stdout)
            if completed.returncode != 0 or not isinstance(native_test, dict) or native_test.get("verdict") != "PASS":
                raise RuntimeError("native renderer offline self-test failed")
        print(json.dumps({
            "schema": "utl01-native-wasapi-self-test-1", "verdict": "PASS",
            "python_assertions": python_test["assertions"],
            "native_assertions": native_test.get("assertions"),
            "dotnet_sdk": sdk, "renderer_assembly_bytes": byte_count,
            "renderer_assembly_sha256": digest,
            "device_queries": 0, "audio_stream_opened": False,
        }, indent=2))
        return 0
    except Exception as error:
        print(json.dumps({"schema": "utl01-native-wasapi-self-test-1", "verdict": "FAIL",
                          "error": _safe_error(error), "device_queries": 0,
                          "audio_stream_opened": False}, indent=2), file=sys.stderr)
        return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true",
                        help="run offline wrapper tests without enumerating devices")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("build-only", help="build the C# renderer without querying or opening audio devices")
    run = sub.add_parser("run", help="play one validated deterministic source WAV to an exact WASAPI endpoint")
    run.add_argument("--output-device", type=int, required=True,
                     help="explicit PortAudio device index for the selected Windows WASAPI output endpoint")
    run.add_argument("--diagnostic-serial", required=True,
                     help="exact HID diagnostic serial selected for PnP ContainerId binding")
    run.add_argument("--source-wav", required=True, help="deterministic stereo PCM16/48 kHz UTL sequence WAV")
    run.add_argument("--source-start-sequence", type=int, default=0)
    run.add_argument("--target-frames", type=int,
                     help="optional target prefix; a longer source tail must remain valid UTL sequence audio")
    run.add_argument("--period-hns", type=int, default=100_000,
                     help="exclusive event period request in 100 ns units (default 10 ms)")
    run.add_argument("--drain-events", type=int, choices=range(2, 33), default=2,
                     help="post-source WASAPI event wakes to wait for (2..32, default 2); waits do not submit more source frames")
    run.add_argument("--tail-wait-ms", type=int, choices=range(0, 101), default=0,
                     help="optional single bounded event wait after required drains (0..100 ms, default 0); submits no audio")
    run.add_argument("--timeout-seconds", type=float, default=35.0,
                     help="bounded native stream and process timeout")
    run.add_argument("--hid-timeout", type=float, default=5.0,
                     help="time to obtain fresh pre-stream and post-stream HID reports")
    run.add_argument("--receipt", help="sanitized JSON receipt path, default beside source WAV")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.self_test:
        if args.command is not None:
            parser.error("--self-test cannot be combined with a subcommand")
        try:
            return _command_self_test()
        except Exception as error:
            print(json.dumps({"verdict": "FAIL", "error": _safe_error(error),
                              "device_queries": 0, "audio_stream_opened": False}, indent=2), file=sys.stderr)
            return 1
    if args.command == "build-only":
        return _command_build_only()
    if args.command != "run":
        parser.error("choose run, build-only, or --self-test")
    source_path = Path(args.source_wav).resolve()
    receipt_path = Path(args.receipt).resolve() if args.receipt else source_path.with_suffix(".native-wasapi.json")
    if _same_file_or_path(source_path, receipt_path):
        parser.error("source WAV and receipt paths must be distinct files")
    try:
        receipt, status = _run_trial(args, receipt_path)
    except windows_identity.IdentityResolutionError as error:
        receipt = _initial_receipt()
        receipt.update(verdict="INCONCLUSIVE",
                       reason="exact endpoint/HID identity verification failed; no audio stream was opened",
                       identity_error_type=type(error).__name__)
        try:
            _write_receipt(receipt_path, receipt)
        except OSError:
            pass
        status = 2
    except Exception as error:
        receipt = _initial_receipt()
        receipt.update(verdict="FAIL", reason="source validation, renderer build or host execution failed",
                       error=_safe_error(error))
        try:
            _write_receipt(receipt_path, receipt)
        except OSError:
            pass
        status = 1
    print(json.dumps({"verdict": receipt.get("verdict"), "reason": receipt.get("reason"),
                      "receipt": receipt_path.name}, indent=2))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
