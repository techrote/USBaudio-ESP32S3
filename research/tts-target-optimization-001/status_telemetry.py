"""Parse PR #30 TTS STATUS telemetry without overstating what it measures."""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Iterable


_STATUS_LINE = re.compile(
    r"^\s*(?:(?P<host_ms>[0-9]+(?:\.[0-9]+)?)ms\s+)?"
    r"OK\s+id=(?P<command_id>[0-9]+)\s+STATUS\s+(?P<payload>.*?)\s*$"
)
_STATUS_SEND = re.compile(r"^\s*(?:[0-9]+(?:\.[0-9]+)?ms\s+)?SEND\s+STATUS\s*$")
_WORKLOAD_SEND = re.compile(
    r"^\s*(?:[0-9]+(?:\.[0-9]+)?ms\s+)?SEND\s+(?:SAY|PHON|RATE|PITCH|STRESS|VOICE|CANCEL)(?:\s|$)",
    re.IGNORECASE,
)
_KEY = re.compile(r"^[a-z][a-z0-9_]*$")
_STATUS_RESPONSE_HINT = re.compile(r"\b(?:OK|ERR)\b.*\bSTATUS\b")
_SUPPORTED_ENGINES = frozenset({"MICROVOX", "LPC-SPEAK"})

_COUNTER_FIELDS = (
    "packets", "underflows", "stale_audio", "busy", "line_long", "stale_cmd",
    "stale_resp", "stale_tx", "tx_partial", "tx_block", "parse_err",
    "completion_fail", "audio_push_fail", "render_calls", "render_total_us",
    "render_over_1ms", "r100", "r250", "r500", "r750", "r1000", "clips",
    "fifo_short", "cancel",
)
_V2_COUNTER_FIELDS = (
    "packet_build_calls", "packet_build_total_us", "packet_build_over_1ms",
    "say_phon_cmd_deq_to_first_app_packet_enq_calls",
    "say_phon_cmd_deq_to_first_app_packet_enq_total_us",
)
_V2_MAXIMUM_FIELDS = (
    "packet_build_max_us",
    "say_phon_cmd_deq_to_first_app_packet_enq_max_us",
    "app_queue_high_water_bound",
)
_V2_REQUIRED_FIELDS = frozenset({
    "status_version", "app_queue_depth_approx", "app_queue_high_water_bound",
    "packet_build_calls", "packet_build_total_us", "packet_build_max_us",
    "packet_build_over_1ms", "say_phon_cmd_deq_to_first_app_packet_enq_calls",
    "say_phon_cmd_deq_to_first_app_packet_enq_total_us",
    "say_phon_cmd_deq_to_first_app_packet_enq_max_us",
    "say_phon_first_packet_pending",
})
_RENDER_BUCKETS = (
    ("r100", 0, 100),
    ("r250", 101, 250),
    ("r500", 251, 500),
    ("r750", 501, 750),
    ("r1000", 751, 1000),
    ("render_over_1ms", 1001, None),
)
_REQUIRED_FIELDS = frozenset({
    "engine", "session", "generation", "active", "rate", "pitch", "stress", "voice",
    *_COUNTER_FIELDS, "render_max_us", "cancel_app_max_packets", "heap_free",
    "heap_largest", "stack_synth", "stack_usb", "state_bytes",
})
_STRING_FIELDS = frozenset({"engine"})
_SIGNED_FIELDS = frozenset({"pitch"})
_U32_FIELDS = frozenset(_REQUIRED_FIELDS - _STRING_FIELDS - _SIGNED_FIELDS) | _V2_REQUIRED_FIELDS


class StatusParseError(ValueError):
    """A line identified as STATUS did not satisfy the pinned wire schema."""


@dataclass(frozen=True)
class StatusSnapshot:
    command_id: int
    host_ms: float | None
    fields: dict[str, int | str]
    raw_line: str
    workload_control_events: int = 0


def parse_status_line(line: str) -> StatusSnapshot | None:
    """Parse one STATUS response; return None for ordinary transcript lines."""
    match = _STATUS_LINE.match(line.rstrip("\r\n"))
    if not match:
        if _STATUS_RESPONSE_HINT.search(line):
            raise StatusParseError("malformed STATUS response line")
        return None

    command_id = int(match.group("command_id"))
    if not 1 <= command_id <= 0xFFFFFFFF:
        raise StatusParseError("command id must be a non-zero uint32")

    fields: dict[str, int | str] = {}
    for token in match.group("payload").split():
        if "=" not in token:
            raise StatusParseError(f"malformed STATUS field {token!r}")
        key, value = token.split("=", 1)
        if not _KEY.fullmatch(key) or not value:
            raise StatusParseError(f"malformed STATUS field {token!r}")
        if key in fields:
            raise StatusParseError(f"duplicate STATUS field {key!r}")
        if key in _STRING_FIELDS:
            fields[key] = value
        else:
            if not re.fullmatch(r"-?[0-9]+", value):
                raise StatusParseError(f"STATUS field {key!r} is not an integer")
            number = int(value)
            if key in _U32_FIELDS and not 0 <= number <= 0xFFFFFFFF:
                raise StatusParseError(f"STATUS field {key!r} exceeds uint32")
            fields[key] = number

    missing = sorted(_REQUIRED_FIELDS - fields.keys())
    if missing:
        raise StatusParseError("missing STATUS fields: " + ", ".join(missing))
    status_version = int(fields.get("status_version", 1))
    if status_version not in (1, 2):
        raise StatusParseError("status_version must be 1 or 2")
    if status_version == 2:
        missing_v2 = sorted(_V2_REQUIRED_FIELDS - fields.keys())
        if missing_v2:
            raise StatusParseError("missing STATUS v2 fields: " + ", ".join(missing_v2))
        for name, maximum in (("app_queue_depth_approx", 8), ("app_queue_high_water_bound", 8)):
            if not 0 <= int(fields[name]) <= maximum:
                raise StatusParseError(f"{name} must be in 0..{maximum}")
        if fields["say_phon_first_packet_pending"] not in (0, 1):
            raise StatusParseError("say_phon_first_packet_pending must be 0 or 1")
    if fields["active"] not in (0, 1):
        raise StatusParseError("active must be 0 or 1")
    if fields["engine"] not in _SUPPORTED_ENGINES:
        raise StatusParseError("engine must be MICROVOX or LPC-SPEAK")
    for name, lower, upper in (
        ("rate", 50, 200),
        ("pitch", -1200, 1200),
        ("stress", 50, 200),
        ("voice", 0, 3),
    ):
        if not lower <= int(fields[name]) <= upper:
            raise StatusParseError(f"{name} must be in {lower}..{upper}")

    host_ms = float(match.group("host_ms")) if match.group("host_ms") else None
    if host_ms is not None and not math.isfinite(host_ms):
        raise StatusParseError("host timestamp is not finite")
    return StatusSnapshot(command_id, host_ms, fields, line.rstrip("\r\n"))


def _percentile_bucket(counts: dict[str, int], quantile: float) -> dict[str, int | None] | None:
    total = sum(counts.values())
    if total <= 0:
        return None
    rank = max(1, math.ceil(quantile * total))
    cumulative = 0
    for name, lower, upper in _RENDER_BUCKETS:
        cumulative += counts[name]
        if cumulative >= rank:
            return {"rank": rank, "bucket": name, "lower_us": lower, "upper_us": upper}
    raise AssertionError("render histogram rank was not covered")


def compare_status(before: StatusSnapshot, after: StatusSnapshot) -> dict[str, object]:
    """Compare cumulative counters only within the same engine/control session."""
    left, right = before.fields, after.fields
    status_version_before = int(left.get("status_version", 1))
    status_version_after = int(right.get("status_version", 1))
    if status_version_before != status_version_after:
        raise ValueError("STATUS version changed between snapshots")
    if left["engine"] != right["engine"]:
        raise ValueError("engine changed between STATUS snapshots")
    if left["session"] != right["session"]:
        raise ValueError("control session changed between STATUS snapshots")
    if after.command_id <= before.command_id:
        raise ValueError("STATUS command id did not increase within the session")
    if right["generation"] < left["generation"]:
        raise ValueError("utterance generation decreased; reset/wrap cannot be disambiguated")
    if before.host_ms is not None and after.host_ms is not None and after.host_ms < before.host_ms:
        raise ValueError("host STATUS timestamp moved backwards")

    deltas: dict[str, int] = {}
    for name in _COUNTER_FIELDS:
        old, new = int(left[name]), int(right[name])
        if new < old:
            raise ValueError(f"counter {name} decreased; reset/wrap cannot be disambiguated")
        deltas[name] = new - old
    for name in ("render_max_us", "cancel_app_max_packets"):
        if int(right[name]) < int(left[name]):
            raise ValueError(f"cumulative maximum {name} decreased; reset cannot be disambiguated")

    v2_deltas: dict[str, int] = {}
    if status_version_after == 2:
        for name in _V2_COUNTER_FIELDS:
            old, new = int(left[name]), int(right[name])
            if new < old:
                raise ValueError(f"counter {name} decreased; reset/wrap cannot be disambiguated")
            v2_deltas[name] = new - old
        for name in _V2_MAXIMUM_FIELDS:
            if int(right[name]) < int(left[name]):
                raise ValueError(f"cumulative maximum {name} decreased; reset cannot be disambiguated")

    packet_build_calls = v2_deltas.get("packet_build_calls", 0)
    packet_build_over_1ms = v2_deltas.get("packet_build_over_1ms", 0)
    first_packet_calls = v2_deltas.get(
        "say_phon_cmd_deq_to_first_app_packet_enq_calls", 0
    )
    packet_build_consistent = True
    packet_build_total_consistent = True
    packet_build_total_bounds_us: list[int] | None = None
    first_packet_total_consistent = True
    first_packet_total_bounds_us: list[int] | None = None
    first_packet_calls_within_packet_build_calls = True

    if status_version_after == 2:
        packet_build_total_us = v2_deltas["packet_build_total_us"]
        packet_build_max_before = int(left["packet_build_max_us"])
        packet_build_max_after = int(right["packet_build_max_us"])
        packet_build_max_increased = packet_build_max_after > packet_build_max_before

        # The over-1ms counter is a disjoint duration bucket (>1000 us).
        # The cumulative maximum bounds every interval sample from above.
        packet_build_bucket_consistent = (
            packet_build_over_1ms <= packet_build_calls
            and (packet_build_over_1ms == 0 or packet_build_max_after > 1000)
            and (
                not packet_build_max_increased
                or (
                    packet_build_max_after > 1000
                    and packet_build_over_1ms > 0
                )
                or (
                    packet_build_max_after <= 1000
                    and packet_build_calls > packet_build_over_1ms
                )
            )
        )
        packet_build_total_min_us = packet_build_over_1ms * 1001
        if packet_build_max_increased:
            packet_build_total_min_us += (
                packet_build_max_after - 1001
                if packet_build_max_after > 1000
                else packet_build_max_after
            )
        packet_build_non_over_calls = max(
            0, packet_build_calls - packet_build_over_1ms
        )
        packet_build_total_max_us = (
            packet_build_over_1ms * packet_build_max_after
            + packet_build_non_over_calls * min(packet_build_max_after, 1000)
        )
        packet_build_total_bounds_us = [
            packet_build_total_min_us, packet_build_total_max_us
        ]
        packet_build_total_consistent = (
            packet_build_total_min_us <= packet_build_total_us
            <= packet_build_total_max_us
        )
        packet_build_consistent = (
            packet_build_calls <= deltas["render_calls"]
            and packet_build_bucket_consistent
            and packet_build_total_consistent
        )

        first_packet_total_us = v2_deltas[
            "say_phon_cmd_deq_to_first_app_packet_enq_total_us"
        ]
        first_packet_max_before = int(
            left["say_phon_cmd_deq_to_first_app_packet_enq_max_us"]
        )
        first_packet_max_after = int(
            right["say_phon_cmd_deq_to_first_app_packet_enq_max_us"]
        )
        first_packet_max_increased = first_packet_max_after > first_packet_max_before
        first_packet_total_min_us = (
            first_packet_max_after if first_packet_max_increased else 0
        )
        first_packet_total_max_us = first_packet_calls * first_packet_max_after
        first_packet_total_bounds_us = [
            first_packet_total_min_us, first_packet_total_max_us
        ]
        first_packet_total_consistent = (
            first_packet_total_min_us <= first_packet_total_us
            <= first_packet_total_max_us
        )
        first_packet_calls_within_packet_build_calls = (
            first_packet_calls <= packet_build_calls
        )

    v2_counters_consistent = (
        packet_build_consistent
        and first_packet_total_consistent
        and first_packet_calls_within_packet_build_calls
    )

    workload_fields = ("active", "rate", "pitch", "stress", "voice")
    workload_stable = (
        left["generation"] == right["generation"]
        and all(left[name] == right[name] for name in workload_fields)
        and before.workload_control_events == after.workload_control_events
    )
    workload_state = (
        "STABLE_ENGINE_ACTIVE"
        if workload_stable and right["active"] == 1
        else "STABLE_ENGINE_IDLE"
        if workload_stable
        else "CHANGED"
    )

    histogram_calls = sum(deltas[name] for name, _, _ in _RENDER_BUCKETS)
    histogram_consistent = histogram_calls == deltas["render_calls"]
    cumulative_max_us = int(right["render_max_us"])
    maximum_increased = cumulative_max_us > int(left["render_max_us"])
    max_bucket = None
    if maximum_increased:
        max_bucket = next((
            name for name, lower, upper in _RENDER_BUCKETS
            if lower <= cumulative_max_us and (upper is None or cumulative_max_us <= upper)
        ), None)

    histogram_min_total_us = sum(
        deltas[name] * lower for name, lower, _ in _RENDER_BUCKETS
    )
    if maximum_increased and max_bucket is not None:
        max_bucket_lower = next(
            lower for name, lower, _ in _RENDER_BUCKETS if name == max_bucket
        )
        # A newly observed cumulative maximum must be one of this interval's
        # samples, so the interval total must include at least that duration.
        histogram_min_total_us += cumulative_max_us - max_bucket_lower
    histogram_maximum_duration_bound_us = sum(
        deltas[name] * min(upper if upper is not None else cumulative_max_us,
                           cumulative_max_us)
        for name, _, upper in _RENDER_BUCKETS
    )
    total_meets_histogram_minimum = deltas["render_total_us"] >= histogram_min_total_us
    total_within_maximum_bound = deltas["render_total_us"] <= histogram_maximum_duration_bound_us
    total_consistent = (
        total_meets_histogram_minimum
        and total_within_maximum_bound
        and (deltas["render_calls"] > 0 or deltas["render_total_us"] == 0)
    )
    highest_bucket_lower = max(
        (lower for name, lower, _ in _RENDER_BUCKETS if deltas[name] > 0),
        default=0,
    )
    maximum_consistent = cumulative_max_us >= highest_bucket_lower
    if deltas["render_calls"] == 0:
        maximum_consistent = (
            maximum_consistent
            and deltas["render_total_us"] == 0
            and right["render_max_us"] == left["render_max_us"]
        )
    else:
        maximum_consistent = (
            maximum_consistent
            and (deltas["render_over_1ms"] == 0 or int(right["render_max_us"]) > 1000)
        )
        if maximum_increased:
            maximum_consistent = (
                maximum_consistent
                and max_bucket is not None
                and deltas[max_bucket] > 0
            )
    render_percentiles = None
    mean_render_us = None
    if (histogram_consistent and total_consistent and maximum_consistent
            and v2_counters_consistent and workload_stable
            and right["active"] == 1 and deltas["render_calls"] > 0):
        bins = {name: deltas[name] for name, _, _ in _RENDER_BUCKETS}
        render_percentiles = {
            "p50": _percentile_bucket(bins, 0.50),
            "p95": _percentile_bucket(bins, 0.95),
            "p99": _percentile_bucket(bins, 0.99),
        }
        mean_render_us = deltas["render_total_us"] / deltas["render_calls"]

    host_interval_ms = None
    if before.host_ms is not None and after.host_ms is not None:
        host_interval_ms = after.host_ms - before.host_ms

    return {
        "status": (
            "INCONCLUSIVE_COUNTER_INCONSISTENCY"
            if not (histogram_consistent and total_consistent and maximum_consistent
                    and v2_counters_consistent)
            else "INCONCLUSIVE_WORKLOAD_CHANGE"
            if not workload_stable
            else "DELTA_VALID"
        ),
        "engine": left["engine"],
        "status_version": status_version_after,
        "session": left["session"],
        "generation_before": left["generation"],
        "generation_after": right["generation"],
        "workload_state": workload_state,
        "workload_before": {name: left[name] for name in ("active", "rate", "pitch", "stress", "voice")},
        "workload_after": {name: right[name] for name in ("active", "rate", "pitch", "stress", "voice")},
        "render_timing_summary_available": render_percentiles is not None,
        "render_timing_summary_v2_counter_gate_pass": (
            v2_counters_consistent if status_version_after == 2 else None
        ),
        "active_field_semantics": "tts_engine_binding_active; it does not indicate USB stream activity",
        "workload_control_events_before": before.workload_control_events,
        "workload_control_events_after": after.workload_control_events,
        "counter_deltas": deltas,
        "packet_pipeline_deltas": ({
            "calls": packet_build_calls,
            "total_us": v2_deltas["packet_build_total_us"],
            "mean_us": (
                v2_deltas["packet_build_total_us"] / packet_build_calls
                if packet_build_calls else None
            ),
            "max_us_after": right["packet_build_max_us"],
            "over_1ms": packet_build_over_1ms,
            "consistent_with_render_calls": packet_build_consistent,
            "total_consistent_with_maximum": packet_build_total_consistent,
            "total_bounds_us": packet_build_total_bounds_us,
        } if status_version_after == 2 else None),
        "first_app_packet_deltas": ({
            "calls": v2_deltas["say_phon_cmd_deq_to_first_app_packet_enq_calls"],
            "total_us": v2_deltas["say_phon_cmd_deq_to_first_app_packet_enq_total_us"],
            "max_us_after": right["say_phon_cmd_deq_to_first_app_packet_enq_max_us"],
            "total_consistent_with_maximum": first_packet_total_consistent,
            "total_bounds_us": first_packet_total_bounds_us,
            "calls_within_packet_build_calls": first_packet_calls_within_packet_build_calls,
            "pending_before": left["say_phon_first_packet_pending"],
            "pending_after": right["say_phon_first_packet_pending"],
            "scope": "command dequeue to first matching packet enqueued in the application queue; not USB or host latency",
        } if status_version_after == 2 else None),
        "app_queue": ({
            "depth_approx_before": left["app_queue_depth_approx"],
            "depth_approx_after": right["app_queue_depth_approx"],
            "high_water_bound": right["app_queue_high_water_bound"],
            "high_water_semantics": "producer-side upper bound; may overstate actual peak under concurrent draining",
        } if status_version_after == 2 else None),
        "render_histogram_calls": histogram_calls,
        "render_histogram_consistent_with_calls": histogram_consistent,
        "render_total_meets_histogram_minimum": total_meets_histogram_minimum,
        "render_total_within_bucket_upper_bound": total_within_maximum_bound,
        "render_total_within_histogram_and_max_bounds": total_consistent,
        "render_histogram_minimum_total_us": histogram_min_total_us,
        "render_histogram_maximum_total_us": histogram_maximum_duration_bound_us,
        "render_max_consistent_with_histogram": maximum_consistent,
        "render_mean_us": mean_render_us,
        "render_percentile_bucket_bounds_us": render_percentiles,
        "cumulative_render_max_before_us": left["render_max_us"],
        "cumulative_render_max_after_us": right["render_max_us"],
        "cumulative_cancel_max_packets_before": left["cancel_app_max_packets"],
        "cumulative_cancel_max_packets_after": right["cancel_app_max_packets"],
        "host_status_query_interval_ms": host_interval_ms,
        "scope": (
            "Firmware application counters and coarse render buckets only. "
            "Not proof of on-wire USB delivery, host capture continuity, or audible latency."
        ),
        "telemetry_gaps": [
            "STATUS does not expose audio queue occupancy or watermarks.",
            "STATUS does not timestamp first packet submission for an utterance.",
            "STATUS counters do not prove USB transfer completion or host receipt.",
        ],
    }


def summarize_resource_snapshots(snapshots: list[StatusSnapshot]) -> list[dict[str, object]]:
    """Summarize sampled STATUS resources by contiguous engine/control session.

    Heap values are point samples. Stack fields are FreeRTOS remaining-stack
    high-water values in bytes for the pinned ESP-IDF 5.5.6 build's selected
    FreeRTOS-Kernel header. These summaries describe observations only; heap
    polling may miss a shorter-lived minimum.
    """
    groups: list[tuple[list[StatusSnapshot], str]] = []
    for snapshot in snapshots:
        if not groups:
            groups.append(([snapshot], "start_of_transcript"))
            continue
        prior = groups[-1][0][-1]
        left, right = prior.fields, snapshot.fields
        boundary = None
        if left["engine"] != right["engine"]:
            boundary = "engine_changed"
        elif left["session"] != right["session"]:
            boundary = "control_session_changed"
        elif snapshot.command_id <= prior.command_id:
            boundary = "status_command_id_nonincreasing"
        elif int(right["generation"]) < int(left["generation"]):
            boundary = "utterance_generation_decreased"
        elif any(int(right[name]) < int(left[name]) for name in _COUNTER_FIELDS):
            boundary = "counter_decreased"
        elif any(int(right[name]) < int(left[name])
                 for name in ("render_max_us", "cancel_app_max_packets")):
            boundary = "cumulative_maximum_decreased"
        elif (prior.host_ms is not None and snapshot.host_ms is not None
              and snapshot.host_ms < prior.host_ms):
            boundary = "host_timestamp_moved_backwards"

        if boundary:
            groups.append(([snapshot], boundary))
        else:
            groups[-1][0].append(snapshot)

    summaries: list[dict[str, object]] = []
    for group, boundary_before in groups:
        first, last = group[0], group[-1]
        host_span_ms = None
        if first.host_ms is not None and last.host_ms is not None:
            host_span_ms = last.host_ms - first.host_ms
        summaries.append({
            "engine": first.fields["engine"],
            "session": first.fields["session"],
            "segment_boundary_before": boundary_before,
            "snapshot_count": len(group),
            "first_host_status_ms": first.host_ms,
            "last_host_status_ms": last.host_ms,
            "host_status_span_ms": host_span_ms,
            "heap_free_min_observed_bytes": min(int(item.fields["heap_free"]) for item in group),
            "heap_largest_min_observed_bytes": min(int(item.fields["heap_largest"]) for item in group),
            "synth_stack_min_remaining_bytes": min(int(item.fields["stack_synth"]) for item in group),
            "usb_stack_min_remaining_bytes": min(int(item.fields["stack_usb"]) for item in group),
            "stack_unit_basis": (
                "ESP-IDF v5.5.6 FreeRTOS-Kernel task.h selected by this build; "
                "uxTaskGetStackHighWaterMark returns bytes"
            ),
            "engine_state_bytes_observed_min": min(int(item.fields["state_bytes"]) for item in group),
            "engine_state_bytes_observed_max": max(int(item.fields["state_bytes"]) for item in group),
            "scope": (
                "Minimum/maximum among parsed STATUS query samples in this contiguous session. "
                "Heap is sampled at query time and a transient heap minimum can be missed. "
                "Stack fields are ESP-IDF FreeRTOS remaining-stack high-water values in bytes "
                "since task creation. A reboot without a visible counter/session reset remains "
                "undetectable because this firmware has no boot identifier."
            ),
        })
    return summaries


def analyze_lines(lines: Iterable[str]) -> dict[str, object]:
    """Parse a `tts_serial.py` transcript into snapshots and adjacent deltas."""
    snapshots: list[StatusSnapshot] = []
    parse_errors: list[dict[str, object]] = []
    ignored_lines = 0
    status_request_count = 0
    workload_control_events = 0
    for line_number, line in enumerate(lines, start=1):
        clean_line = line.rstrip("\r\n")
        if _STATUS_SEND.match(clean_line):
            status_request_count += 1
        if _WORKLOAD_SEND.match(clean_line):
            workload_control_events += 1
        try:
            parsed = parse_status_line(line)
        except StatusParseError as exc:
            parse_errors.append({"line": line_number, "error": str(exc), "text": line.rstrip("\r\n")})
            continue
        if parsed is None:
            ignored_lines += 1
        else:
            snapshots.append(StatusSnapshot(
                parsed.command_id,
                parsed.host_ms,
                parsed.fields,
                parsed.raw_line,
                workload_control_events,
            ))

    comparisons: list[dict[str, object]] = []
    for index, (before, after) in enumerate(zip(snapshots, snapshots[1:]), start=1):
        try:
            result = compare_status(before, after)
            result["snapshot_pair"] = [index, index + 1]
            comparisons.append(result)
        except ValueError as exc:
            comparisons.append({
                "snapshot_pair": [index, index + 1],
                "status": "INCONCLUSIVE",
                "error": str(exc),
            })

    unanswered_status_requests = max(0, status_request_count - len(snapshots))
    unmatched_status_responses = (
        max(0, len(snapshots) - status_request_count) if status_request_count else 0
    )
    status_request_response_mismatch = bool(status_request_count) and (
        status_request_count != len(snapshots)
    )
    if parse_errors:
        status = "FAIL"
    elif not snapshots or len(snapshots) == 1:
        status = "INCONCLUSIVE"
    elif status_request_response_mismatch:
        status = "INCONCLUSIVE"
    elif any(item["status"] != "DELTA_VALID" for item in comparisons):
        status = "INCONCLUSIVE"
    else:
        status = "PASS_PARSE_ONLY"

    return {
        "schema": 1,
        "status": status,
        "snapshot_count": len(snapshots),
        "status_request_count": status_request_count,
        "unanswered_status_request_count": unanswered_status_requests,
        "unmatched_status_response_count": unmatched_status_responses,
        "ignored_line_count": ignored_lines,
        "parse_errors": parse_errors,
        "resource_samples": summarize_resource_snapshots(snapshots),
        "snapshots": [
            {
                "command_id": item.command_id,
                "host_ms": item.host_ms,
                "fields": item.fields,
                "raw_line": item.raw_line,
                "workload_control_events": item.workload_control_events,
            }
            for item in snapshots
        ],
        "comparisons": comparisons,
    }
