#!/usr/bin/env python3
"""Publish selected PCM and metrics from a private Windows trial directory.

The original result.json can contain local file paths and endpoint identity.
This publisher copies only raw PCM and callback positions, then emits a compact
allow-listed result record without host paths or device identifiers.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any


def get(data: dict[str, Any], path: str, default: Any = None) -> Any:
    value: Any = data
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return default
        value = value[part]
    return value


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def require_hash(path: Path, expected: str, label: str) -> str:
    actual = sha256(path)
    if actual != expected:
        raise ValueError(f"{label} SHA-256 does not match the private run record")
    return actual


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-directory", required=True, type=Path)
    parser.add_argument("--output-directory", required=True, type=Path)
    parser.add_argument("--trial-id", required=True)
    parser.add_argument("--current-disposition", choices=("FAIL", "INCONCLUSIVE"), required=True)
    parser.add_argument("--disposition-reason", required=True)
    parser.add_argument("--firmware-profile", default="baseline")
    parser.add_argument("--firmware-sha256", required=True)
    parser.add_argument("--counter-attribution-caveat", required=True)
    parser.add_argument("--replace-existing", action="store_true")
    args = parser.parse_args()

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,79}", args.trial_id):
        raise ValueError("trial-id must use lowercase ASCII letters, digits, and hyphens")
    source = args.source_directory.resolve(strict=True)
    output = args.output_directory.resolve()
    if output.exists() and any(output.iterdir()):
        existing = {item.name for item in output.iterdir()}
        known_previous = {
            "playback-source.pcm", "recording-capture.pcm", "capture-blocks.json",
            "capture-blocks.json.gz", "qualification-record.json",
        }
        if (not args.replace_existing or any(item.is_dir() for item in output.iterdir()) or
                not existing.issubset(known_previous)):
            raise ValueError("refusing to overwrite an existing, non-empty evidence directory")
        for name in existing:
            (output / name).unlink()

    required = {
        name: source / name
        for name in ("result.json", "capture-blocks.json", "playback-source.raw", "recording-capture.raw")
    }
    for name, path in required.items():
        if not path.is_file():
            raise ValueError(f"required private trial artifact is missing: {name}")

    result = json.loads(required["result.json"].read_text(encoding="utf-8-sig"))
    blocks = json.loads(required["capture-blocks.json"].read_text(encoding="utf-8-sig"))
    if get(result, "schema") != "trn01-qualification-v2":
        raise ValueError("unsupported private trial result schema")
    if get(blocks, "sampleRate") != 48000 or get(blocks, "channels") != 2 or get(blocks, "blockAlign") != 4:
        raise ValueError("capture block metadata is not stereo PCM16 at 48 kHz")

    source_hash = require_hash(required["playback-source.raw"],
                               get(result, "artifacts.playbackPcmSha256", ""), "playback PCM")
    capture_hash = require_hash(required["recording-capture.raw"],
                                get(result, "artifacts.captureSha256", ""), "capture PCM")
    block_hash = sha256(required["capture-blocks.json"])

    source_bytes = required["playback-source.raw"].stat().st_size
    source_frames = source_bytes // 4
    expected_active_frames = max(0, int(get(result, "requestedDurationSeconds", 0)) * 48000 - 24000)
    if source_bytes % 4 != 0 or source_frames < expected_active_frames:
        raise ValueError("playback PCM is not frame-aligned or is shorter than the requested active signal")

    output.mkdir(parents=True, exist_ok=True)
    public_files = {
        "playback-source.pcm": required["playback-source.raw"],
        "recording-capture.pcm": required["recording-capture.raw"],
    }
    for name, path in public_files.items():
        shutil.copyfile(path, output / name)
    compressed_blocks = output / "capture-blocks.json.gz"
    compressed_blocks.write_bytes(gzip.compress(required["capture-blocks.json"].read_bytes(), compresslevel=9, mtime=0))
    public_files["capture-blocks.json.gz"] = compressed_blocks

    selected = {
        "deviceAssociation": {
            "outcome": get(result, "deviceAssociation.outcome"),
            "renderAndHidSameContainer": get(result, "deviceAssociation.renderAndHidSameContainer"),
            "captureAndHidSameContainer": get(result, "deviceAssociation.captureAndHidSameContainer"),
            "renderAndCaptureSameContainer": get(result, "deviceAssociation.renderAndCaptureSameContainer"),
        },
        "checks": {
            "exactRequestedFormat": get(result, "checks.exactRequestedFormat"),
            "captureIntegrity": get(result, "checks.captureIntegrity"),
            "finalHidStatusFresh": get(result, "checks.finalHidStatusFresh"),
        },
        "renderFormat": get(result, "render.streamFormat"),
        "captureFormat": get(result, "capture.streamFormat"),
        "capture": {
            key: get(result, f"capture.{key}")
            for key in (
                "frames", "alignedPcmBytes", "rawCaptureBytes", "unalignedBytes", "devicePositionGaps",
                "devicePositionOverlaps", "blocks", "minimumComparedFrames", "enoughFramesForRequestedComparison",
                "alignedComparedDurationSeconds",
            )
        },
        "comparison": {
            key: get(result, f"alignment.digitalIdentitySampleIntegrity.{key}")
            for key in (
                "comparedFrames", "comparedSamples", "exactSamples", "mismatchSamples", "maxAbsErrorLsb",
                "rmsErrorLsb", "unmatchedSourceFrames", "unalignedCaptureFrames", "alignedCaptureBlocks",
                "unalignedCaptureBlocks",
            )
        },
        "alignment": {
            "method": get(result, "alignment.method"),
            "state": get(result, "alignment.state"),
            "capturedFrameOffset": get(result, "alignment.capturedFrameOffset"),
            "correlation": get(result, "alignment.correlation"),
            "clockDrift": get(result, "alignment.clockDrift"),
        },
        "firmwareCounters": {
            "armed": {
                "underflowFrames": get(result, "usbHid.armed.loopbackUnderflowFrames"),
                "playbackDroppedFrames": get(result, "usbHid.armed.playbackDroppedFrames"),
                "staleFrames": get(result, "usbHid.armed.staleFrames"),
            },
            "final": {
                "underflowFrames": get(result, "usbHid.final.loopbackUnderflowFrames"),
                "playbackDroppedFrames": get(result, "usbHid.final.playbackDroppedFrames"),
                "staleFrames": get(result, "usbHid.final.staleFrames"),
            },
            "timing": get(result, "usbHid.counterTiming"),
            "discontinuities": get(result, "discontinuities"),
        },
        "hostLatencyEstimate": {
            "state": get(result, "alignment.hostSideLatencyEstimate.state"),
            "estimatedRoundtripMs": get(result, "alignment.hostSideLatencyEstimate.estimatedRoundtripMs"),
            "source": get(result, "alignment.hostSideLatencyEstimate.source"),
            "limitations": get(result, "alignment.hostSideLatencyEstimate.limitations"),
            "interpretation": "Host-side estimate only; not a calibrated USB, firmware, or hardware roundtrip measurement.",
        },
    }
    record = {
        "schema": "trn01-physical-audio-trial-v1",
        "evidenceClass": "PHYSICAL-WINDOWS-WASAPI-AUDIO",
        "trialId": args.trial_id,
        "firmwareProfile": args.firmware_profile,
        "firmwareApplicationSha256": args.firmware_sha256,
        "originalEvaluator": {
            "schema": get(result, "schema"),
            "outcome": get(result, "outcome"),
            "reasons": get(result, "reasons"),
            "startedUtc": get(result, "startedUtc"),
            "operation": get(result, "operation"),
            "requestedDurationSeconds": get(result, "requestedDurationSeconds"),
            "windowsShareMode": get(result, "windowsShareMode"),
            "requestedBufferMs": get(result, "requestedBufferMs"),
            "captureSynchronization": get(result, "windowsAudio.captureSynchronization"),
            "exclusiveCaptureEventWaitTimeouts": get(result, "windowsAudio.exclusiveCaptureEventWaitTimeouts"),
        },
        "currentDisposition": args.current_disposition,
        "dispositionReason": args.disposition_reason,
        "counterAttributionCaveat": args.counter_attribution_caveat,
        "format": {"encoding": "PCM", "containerBits": 16, "channels": 2, "sampleRateHz": 48000,
                   "byteOrder": "little-endian", "blockAlignBytes": 4},
        "playbackSourceFrames": source_frames,
        "comparisonScope": "Exact digital comparison after the documented 500 ms startup warmup; source/capture frame coverage and every PCM16 sample are reported.",
        "measurement": selected,
        "artifacts": {
            name: {"path": name, "sizeBytes": (output / name).stat().st_size,
                   "sha256": sha256(output / name)}
            for name in public_files
        },
        "originalPrivateArtifactHashes": {
            "playbackPcmSha256": source_hash,
            "capturePcmSha256": capture_hash,
            "captureBlocksSha256": block_hash,
        },
        "redaction": "Original endpoint identifiers, container GUIDs, HID paths, user paths, and machine-specific identifiers are omitted.",
        "captureBlockMetadataEncoding": "gzip-compressed UTF-8 JSON; decompress capture-blocks.json.gz to recover the exact private capture-blocks.json bytes.",
    }
    (output / "qualification-record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise SystemExit(f"evidence package failed: {error}")
