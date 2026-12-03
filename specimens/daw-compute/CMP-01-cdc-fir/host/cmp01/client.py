"""CDC-ACM transaction client. USB access is explicit and never auto-selected."""

from __future__ import annotations

import secrets
import time

from .protocol import (
    DeviceError,
    Frame,
    KIND_RESPONSE,
    ProtocolError,
    TransportTimeout,
    decode_frame,
    encode_request,
)


def read_exact(port, size: int, deadline: float) -> bytes:
    result = bytearray()
    while len(result) < size:
        if time.monotonic() >= deadline:
            raise TransportTimeout(f"response stopped after {len(result)} of {size} bytes")
        part = port.read(size - len(result))
        if part:
            result.extend(part)
    return bytes(result)


def read_response(port, timeout_s: float) -> Frame:
    deadline = time.monotonic() + timeout_s
    header = read_exact(port, 24, deadline)
    if header[:4] != b"CMP1":
        raise ProtocolError("response stream is not aligned to a CMP1 frame")
    payload_length = int.from_bytes(header[12:14], "little")
    if payload_length > 262:
        raise ProtocolError("response declares payload beyond the 262-byte limit")
    payload = read_exact(port, payload_length, deadline) if payload_length else b""
    return decode_frame(header + payload, expected_kind=KIND_RESPONSE)


class Cmp01Client:
    """Single-outstanding-request client; each response must echo its transaction ID."""

    def __init__(self, port, timeout_s: float = 1.0, initial_transaction_id: int | None = None):
        if timeout_s <= 0:
            raise ValueError("timeout must be positive")
        self.port = port
        self.timeout_s = timeout_s
        self._transaction_id = (
            secrets.randbits(32) if initial_transaction_id is None else initial_transaction_id
        )

    def next_transaction_id(self) -> int:
        value = self._transaction_id
        self._transaction_id = (self._transaction_id + 1) & 0xFFFFFFFF
        return value

    def request(self, opcode: int, payload: bytes = b"") -> tuple[Frame, float, float]:
        transaction_id = self.next_transaction_id()
        wire = encode_request(opcode, transaction_id, payload)
        reset = getattr(self.port, "reset_input_buffer", None)
        if reset is not None:
            reset()
        started_wall = time.perf_counter()
        started_cpu = time.process_time()
        written = self.port.write(wire)
        if written != len(wire):
            raise OSError(f"short CDC write: {written} of {len(wire)} bytes")
        flush = getattr(self.port, "flush", None)
        if flush is not None:
            flush()
        frame = read_response(self.port, self.timeout_s)
        wall_s = time.perf_counter() - started_wall
        cpu_s = time.process_time() - started_cpu
        if frame.transaction_id != transaction_id:
            raise ProtocolError(
                f"response transaction {frame.transaction_id} does not match {transaction_id}"
            )
        if frame.opcode != opcode:
            raise ProtocolError(f"response opcode {frame.opcode} does not match {opcode}")
        if frame.status != 0:
            raise DeviceError(frame.status, frame.transaction_id, frame.opcode)
        return frame, wall_s, cpu_s
