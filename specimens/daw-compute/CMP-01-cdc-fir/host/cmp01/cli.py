"""Command line for the CMP-01 CDC bulk DSP specimen."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import struct
import sys
import time
from pathlib import Path

from .client import Cmp01Client, read_response
from .protocol import (
    DeviceError,
    KIND_RESPONSE,
    OP_FIR_Q15_8,
    OP_INFO,
    ProtocolError,
    TransportTimeout,
    decode_fir_result,
    encode_request,
    info_payload,
    q15_fir8,
    validate_info,
)

STATUS_NAMES = {
    0: "OK",
    1: "BAD_FRAME",
    2: "BAD_VERSION",
    3: "BAD_OPCODE",
    4: "BAD_LENGTH",
    5: "BAD_PAYLOAD",
    6: "BAD_CRC",
    7: "BUSY",
    8: "TIMEOUT",
    9: "QUEUE_OVERFLOW",
    10: "INTERNAL",
}


def make_vector(samples: int, seed: int) -> list[int]:
    state = seed & 0xFFFFFFFF
    if state == 0:
        state = 0x9E3779B9
    vector = []
    for _ in range(samples):
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
        value = state & 0xFFFF
        vector.append(value - 65536 if value >= 32768 else value)
    return vector


def samples_to_bytes(samples: list[int]) -> bytes:
    return struct.pack(f"<{len(samples)}h", *samples)


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return math.nan
    index = max(0, min(len(ordered) - 1, math.ceil(p * len(ordered)) - 1))
    return ordered[index]


def open_serial(port_name: str, timeout_s: float):
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError("pyserial is missing; install host/requirements.txt") from exc
    port = serial.Serial()
    port.port = port_name
    port.baudrate = 115200  # CDC line coding only; bulk USB is not UART baud limited.
    port.timeout = 0.02
    port.write_timeout = timeout_s
    port.dtr = False
    port.rts = False
    port.dsrdtr = False
    port.rtscts = False
    port.open()
    return port


def require_info(client: Cmp01Client) -> dict:
    frame, wall, cpu = client.request(OP_INFO)
    validate_info(frame.payload)
    return {
        "protocol": 1,
        "maximum_samples": 128,
        "fir_taps_q15": [16384, 8192, 4096, -2048, 1024, -512, 256, -128],
        "discovery_wall_us": round(wall * 1e6, 3),
        "host_cpu_us": round(cpu * 1e6, 3),
    }


def command_list(_args) -> int:
    try:
        from serial.tools import list_ports
    except ImportError as exc:
        raise RuntimeError("pyserial is missing; install host/requirements.txt") from exc
    ports = list(list_ports.comports())
    if not ports:
        print("No serial ports reported by pyserial.")
        return 0
    for item in ports:
        vid_pid = "" if item.vid is None or item.pid is None else f" ({item.vid:04x}:{item.pid:04x})"
        print(f"{item.device}{vid_pid}  {item.description or 'description unavailable'}")
    return 0


def command_info(args) -> int:
    with open_serial(args.port, args.timeout) as port:
        client = Cmp01Client(port, args.timeout)
        print(json.dumps(require_info(client), indent=2))
    return 0


def command_run(args) -> int:
    vector = make_vector(args.samples, args.seed)
    reference_started = time.perf_counter()
    reference = q15_fir8(vector)
    reference_wall_us = (time.perf_counter() - reference_started) * 1e6
    with open_serial(args.port, args.timeout) as port:
        client = Cmp01Client(port, args.timeout)
        device_info = require_info(client)
        response, roundtrip_s, host_cpu_s = client.request(OP_FIR_Q15_8, _fir_payload(vector))
    device_compute_us, output = decode_fir_result(response.payload)
    exact = output == reference
    if not exact:
        raise RuntimeError("device FIR output differs from the bit-exact local reference")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    input_path = output_dir / "input-q15le.raw"
    result_path = output_dir / "result-q15le.raw"
    report_path = output_dir / "run.json"
    input_path.write_bytes(samples_to_bytes(vector))
    result_path.write_bytes(samples_to_bytes(output))
    report = {
        "specimen": "CMP-01",
        "operation": "stateless 8-tap Q15 FIR, zero history per block",
        "seed_xorshift32": args.seed & 0xFFFFFFFF,
        "sample_count": args.samples,
        "reference_exact": exact,
        "device_compute_us": device_compute_us,
        "submission_to_result_us": round(roundtrip_s * 1e6, 3),
        "host_client_cpu_us": round(host_cpu_s * 1e6, 3),
        "local_reference_wall_us": round(reference_wall_us, 3),
        "offload_wall_ratio_to_local": round(roundtrip_s * 1e6 / max(reference_wall_us, 1e-9), 3),
        "usb_physical_qualification": "NOT-RUN unless this report came from an identified target",
        "device_info": device_info,
        "input_file": input_path.name,
        "result_file": result_path.name,
    }
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


def command_benchmark(args) -> int:
    rows = []
    with open_serial(args.port, args.timeout) as port:
        client = Cmp01Client(port, args.timeout)
        device_info = require_info(client)
        for count in args.sizes:
            vector = make_vector(count, args.seed ^ count)
            remote_wall = []
            remote_cpu = []
            remote_device = []
            local_wall = []
            local_cpu = []
            for _ in range(args.repeats):
                cpu_started = time.process_time()
                wall_started = time.perf_counter()
                reference = q15_fir8(vector)
                local_wall.append((time.perf_counter() - wall_started) * 1e6)
                local_cpu.append((time.process_time() - cpu_started) * 1e6)
                frame, rtt_s, client_cpu_s = client.request(OP_FIR_Q15_8, _fir_payload(vector))
                device_us, actual = decode_fir_result(frame.payload)
                if actual != reference:
                    raise RuntimeError(f"reference mismatch for block size {count}")
                remote_wall.append(rtt_s * 1e6)
                remote_cpu.append(client_cpu_s * 1e6)
                remote_device.append(float(device_us))
            rows.append({
                "sample_count": count,
                "repetitions": args.repeats,
                "exact_match_count": args.repeats,
                "local_wall_p50_us": round(statistics.median(local_wall), 3),
                "local_wall_p95_us": round(percentile(local_wall, .95), 3),
                "local_cpu_p50_us": round(statistics.median(local_cpu), 3),
                "bulk_roundtrip_p50_us": round(statistics.median(remote_wall), 3),
                "bulk_roundtrip_p95_us": round(percentile(remote_wall, .95), 3),
                "bulk_roundtrip_p99_us": round(percentile(remote_wall, .99), 3),
                "bulk_client_cpu_p50_us": round(statistics.median(remote_cpu), 3),
                "device_compute_p50_us": round(statistics.median(remote_device), 3),
                "bulk_to_local_wall_p50_ratio": round(
                    statistics.median(remote_wall) / max(statistics.median(local_wall), 1e-9), 3
                ),
            })
    report = {
        "specimen": "CMP-01",
        "seed_xorshift32": args.seed & 0xFFFFFFFF,
        "matched_operation": "stateless 8-tap Q15 FIR; same signed-int16 vector and exact output",
        "measurement_boundary": "host request write through complete checked response; local Python reference",
        "usb_bulk_has_no_realtime_deadline": True,
        "device_info": device_info,
        "rows": rows,
        "physical_status": "NOT-RUN unless recorded on an identified board with this binary hash",
    }
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


def _fir_payload(samples: list[int]) -> bytes:
    return struct.pack("<H", len(samples)) + samples_to_bytes(samples)


def _expect_error(port, wire: bytes, timeout_s: float, expected_status: int) -> None:
    port.reset_input_buffer()
    port.write(wire)
    port.flush()
    frame = read_response(port, timeout_s)
    if frame.kind != KIND_RESPONSE or frame.status != expected_status:
        raise ProtocolError(f"expected device status {expected_status}, received {frame.status}")


def command_selftest(args) -> int:
    """Physical owner check for malformed wire frames and recovery; never resets the board."""
    with open_serial(args.port, args.timeout) as port:
        client = Cmp01Client(port, args.timeout)
        info = require_info(client)
        _expect_error(port, _bad_header_request(0xC0010000), args.timeout, 1)
        _expect_error(port, _bad_crc_request(0xC0010001), args.timeout, 6)
        _expect_error(port, encode_request(99, 0xC0010002), args.timeout, 3)
        _expect_error(port, encode_request(OP_FIR_Q15_8, 0xC0010003, b"x" * 259),
                      args.timeout, 4)
        partial = encode_request(OP_FIR_Q15_8, 0xC0010004, _fir_payload([1234, -1234]))[:-1]
        port.reset_input_buffer()
        port.write(partial)
        port.flush()
        timeout_response = read_response(port, max(args.timeout, 1.0))
        if timeout_response.transaction_id != 0xC0010004 or timeout_response.status != 8:
            raise ProtocolError("truncated frame did not return the TIMEOUT status")
        recovery, _, _ = client.request(OP_INFO)
        from .protocol import validate_info
        validate_info(recovery.payload)
    print(json.dumps({
        "specimen": "CMP-01",
        "result": "PASS",
        "checks": ["bad header CRC", "bad payload CRC", "unsupported opcode", "request payload bound",
                   "250 ms partial-frame timeout", "valid request after timeout"],
        "device_info": info,
        "physical_status": "requires a manually identified device and explicitly selected CDC port",
    }, indent=2))
    return 0


def _bad_crc_request(transaction_id: int) -> bytes:
    wire = bytearray(encode_request(OP_FIR_Q15_8, transaction_id, _fir_payload([7])))
    wire[-1] ^= 0x01
    return bytes(wire)


def _bad_header_request(transaction_id: int) -> bytes:
    wire = bytearray(encode_request(OP_INFO, transaction_id))
    wire[20] ^= 0x01
    return bytes(wire)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cmpctl", description="CMP-01 CDC bulk Q15 FIR utility")
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("list", help="list serial ports; does not select or open one")

    info = subs.add_parser("info", help="read and validate the CMP-01 capability vector")
    info.add_argument("--port", required=True, help="explicit CDC serial port, for example COM12")
    info.add_argument("--timeout", type=float, default=1.0, help="complete-response deadline in seconds")
    info.set_defaults(func=command_info)

    run = subs.add_parser("run", help="run one seeded FIR block and compare exact output")
    run.add_argument("--port", required=True)
    run.add_argument("--samples", type=int, choices=range(1, 129), default=128)
    run.add_argument("--seed", type=int, default=23063)
    run.add_argument("--timeout", type=float, default=1.0)
    run.add_argument("--output-dir", default="cmp01-results")
    run.set_defaults(func=command_run)

    bench = subs.add_parser("benchmark", help="compare local reference and USB round-trip costs")
    bench.add_argument("--port", required=True)
    bench.add_argument("--sizes", type=int, nargs="+", choices=range(1, 129), default=[8, 32, 64, 128])
    bench.add_argument("--repeats", type=int, default=30)
    bench.add_argument("--seed", type=int, default=23063)
    bench.add_argument("--timeout", type=float, default=1.0)
    bench.add_argument("--output", default="cmp01-results/benchmark.json")
    bench.set_defaults(func=command_benchmark)

    selftest = subs.add_parser("selftest", help="send bounded protocol faults and check recovery")
    selftest.add_argument("--port", required=True)
    selftest.add_argument("--timeout", type=float, default=1.0)
    selftest.set_defaults(func=command_selftest)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (DeviceError, ProtocolError, TransportTimeout, OSError, RuntimeError, ValueError) as exc:
        print(f"CMP-01: {exc}", file=sys.stderr)
        return 2
