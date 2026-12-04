"""Wire protocol and bit-exact Python reference for CMP-01."""

from __future__ import annotations

from dataclasses import dataclass
import struct
import zlib

MAGIC = b"CMP1"
VERSION = 1
HEADER_SIZE = 24
KIND_REQUEST = 1
KIND_RESPONSE = 2
OP_INFO = 0
OP_FIR_Q15_8 = 1
MAX_SAMPLES = 128
MAX_REQUEST_PAYLOAD = 2 + 2 * MAX_SAMPLES
MAX_RESPONSE_PAYLOAD = 6 + 2 * MAX_SAMPLES
MAX_PAYLOAD = MAX_RESPONSE_PAYLOAD
MAX_FRAME = HEADER_SIZE + MAX_PAYLOAD
COEFFICIENTS_Q15 = (16384, 8192, 4096, -2048, 1024, -512, 256, -128)


class ProtocolError(ValueError):
    """A malformed, truncated, or mismatched CMP-01 frame."""


class DeviceError(RuntimeError):
    """A well-formed response with a non-success device status."""

    def __init__(self, status: int, transaction_id: int, opcode: int):
        self.status = status
        self.transaction_id = transaction_id
        self.opcode = opcode
        super().__init__(f"device status {status} for tx={transaction_id} op={opcode}")


class TransportTimeout(TimeoutError):
    """No complete response arrived before the host deadline."""


@dataclass(frozen=True)
class Frame:
    kind: int
    opcode: int
    status: int
    transaction_id: int
    payload: bytes


def crc32(data: bytes) -> int:
    """IEEE CRC-32, matching zlib and TinyUSB-era embedded implementations."""
    return zlib.crc32(data) & 0xFFFFFFFF


def encode_frame(kind: int, opcode: int, status: int, transaction_id: int,
                 payload: bytes = b"") -> bytes:
    if not 0 <= transaction_id <= 0xFFFFFFFF:
        raise ValueError("transaction_id must fit uint32")
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload exceeds the protocol maximum")
    header = bytearray(HEADER_SIZE)
    header[0:4] = MAGIC
    header[4] = VERSION
    header[5] = kind
    header[6] = opcode
    header[7] = status
    struct.pack_into("<IHHI", header, 8, transaction_id, len(payload), 0, crc32(payload))
    struct.pack_into("<I", header, 20, crc32(header[:20]))
    return bytes(header) + payload


def encode_request(opcode: int, transaction_id: int, payload: bytes = b"") -> bytes:
    return encode_frame(KIND_REQUEST, opcode, 0, transaction_id, payload)


def decode_frame(wire: bytes, *, expected_kind: int | None = None) -> Frame:
    if len(wire) < HEADER_SIZE:
        raise ProtocolError("truncated frame header")
    if wire[:4] != MAGIC:
        raise ProtocolError("bad frame magic")
    version, kind, opcode, status = wire[4:8]
    if version != VERSION:
        raise ProtocolError(f"unsupported protocol version {version}")
    if expected_kind is not None and kind != expected_kind:
        raise ProtocolError(f"unexpected frame kind {kind}")
    transaction_id, payload_length, reserved, payload_crc = struct.unpack_from("<IHHI", wire, 8)
    header_crc, = struct.unpack_from("<I", wire, 20)
    if reserved != 0:
        raise ProtocolError("reserved header field is nonzero")
    if header_crc != crc32(wire[:20]):
        raise ProtocolError("header CRC mismatch")
    if payload_length > MAX_PAYLOAD:
        raise ProtocolError("declared payload exceeds protocol maximum")
    if len(wire) != HEADER_SIZE + payload_length:
        raise ProtocolError("frame length does not match header")
    payload = wire[HEADER_SIZE:]
    if payload_crc != crc32(payload):
        raise ProtocolError("payload CRC mismatch")
    return Frame(kind, opcode, status, transaction_id, payload)


def q15_fir8(samples: list[int] | tuple[int, ...]) -> list[int]:
    """Stateless 8-tap Q15 FIR; history before each block is exactly zero."""
    if not 1 <= len(samples) <= MAX_SAMPLES:
        raise ValueError(f"sample count must be in 1..{MAX_SAMPLES}")
    if any(not -32768 <= sample <= 32767 for sample in samples):
        raise ValueError("samples must be signed int16 values")
    output: list[int] = []
    for index in range(len(samples)):
        acc = sum(samples[index - tap] * coefficient
                  for tap, coefficient in enumerate(COEFFICIENTS_Q15)
                  if index >= tap)
        rounded = ((acc + 16384) // 32768 if acc >= 0
                   else -((-acc + 16384) // 32768))
        output.append(max(-32768, min(32767, rounded)))
    return output


def fir_payload(samples: list[int] | tuple[int, ...]) -> bytes:
    result = bytearray(struct.pack("<H", len(samples)))
    result.extend(struct.pack(f"<{len(samples)}h", *samples))
    return bytes(result)


def decode_fir_result(payload: bytes) -> tuple[int, list[int]]:
    if len(payload) < 6:
        raise ProtocolError("FIR response is shorter than its timing/count prefix")
    compute_us, count = struct.unpack_from("<IH", payload)
    if not 1 <= count <= MAX_SAMPLES or len(payload) != 6 + count * 2:
        raise ProtocolError("FIR response count does not match payload")
    return compute_us, list(struct.unpack_from(f"<{count}h", payload, 6))


def info_payload() -> bytes:
    result = bytearray(b"CMP1")
    result.extend((VERSION, MAX_SAMPLES, len(COEFFICIENTS_Q15), 15))
    result.extend(struct.pack("<8h", *COEFFICIENTS_Q15))
    return bytes(result)


def validate_info(payload: bytes) -> None:
    expected = info_payload()
    if payload != expected:
        raise ProtocolError("device capability vector differs from the CMP-01 contract")
