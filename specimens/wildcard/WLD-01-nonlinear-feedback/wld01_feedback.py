"""Knotfield: a deterministic, bounded nonlinear feedback instrument.

All signal-path arithmetic uses signed Q15 integers. No host libm, external
audio package, or platform-dependent floating-point calculation is used.
"""

from __future__ import annotations

from dataclasses import dataclass


Q15 = 1 << 15
PCM16_MIN = -(1 << 15)
PCM16_MAX = (1 << 15) - 1
SAFE_PEAK_Q15 = 26214  # 80 percent of positive PCM16 full scale.
TAIL_STATE_FLOOR_Q15 = 64
DELAY_SAMPLES_AT_48K = (1783, 2267, 2837, 3433)


def _clamp(value: int, low: int, high: int) -> int:
    return low if value < low else high if value > high else value


def _round_div(numerator: int, denominator: int) -> int:
    """Round to nearest with ties away from zero."""
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    if numerator < 0:
        return -((-numerator + denominator // 2) // denominator)
    return (numerator + denominator // 2) // denominator


def _mul_q15(left: int, right: int) -> int:
    return _round_div(left * right, Q15)


def _percent_q15(percent: int) -> int:
    return _round_div(percent * Q15, 100)


def _pluck_envelope_q15(frame_index: int, frame_count: int) -> int:
    """Linearly decay a deterministic noise burst from full scale to zero."""
    if frame_count <= 0 or not 0 <= frame_index < frame_count:
        return 0
    return Q15 - (frame_index * Q15 // frame_count)


def _soft_saturate(value_q15: int) -> int:
    """Monotone rational soft clip, evaluated over a bounded +/-2.0 domain."""
    x = _clamp(value_q15, -2 * Q15, 2 * Q15)
    x_squared_q15 = _round_div(x * x, Q15)
    numerator = x * (27 * Q15 + x_squared_q15)
    denominator = 27 * Q15 + 9 * x_squared_q15
    return _clamp(_round_div(numerator, denominator), PCM16_MIN, PCM16_MAX)


@dataclass(frozen=True)
class Parameters:
    sample_rate: int = 48_000
    feedback_percent: int = 98
    damping_percent: int = 72
    saturation_percent: int = 100
    output_gain_percent: int = 40
    excitation_gain_percent: int = 100
    excitation_milliseconds: int = 100
    excitation_kind: str = "pluck"
    seed: int = 42

    def validate(self) -> None:
        if not 8_000 <= self.sample_rate <= 96_000:
            raise ValueError("sample_rate must be in [8000, 96000]")
        if not 0 <= self.feedback_percent <= 98:
            raise ValueError("feedback_percent must be in [0, 98]")
        if not 1 <= self.damping_percent <= 100:
            raise ValueError("damping_percent must be in [1, 100]")
        if not 0 <= self.saturation_percent <= 100:
            raise ValueError("saturation_percent must be in [0, 100]")
        if not 0 <= self.output_gain_percent <= 40:
            raise ValueError("output_gain_percent must be in [0, 40]")
        if not 0 <= self.excitation_gain_percent <= 100:
            raise ValueError("excitation_gain_percent must be in [0, 100]")
        if not 1 <= self.excitation_milliseconds <= 100:
            raise ValueError("excitation_milliseconds must be in [1, 100]")
        if self.excitation_kind not in ("noise", "impulse", "pluck"):
            raise ValueError("excitation_kind must be noise, impulse, or pluck")
        if not 1 <= self.seed <= 0xFFFFFFFF:
            raise ValueError("seed must be a nonzero unsigned 32-bit integer")

    @property
    def delay_lengths(self) -> tuple[int, int, int, int]:
        self.validate()
        return tuple(
            (self.sample_rate * samples + 24_000) // 48_000
            for samples in DELAY_SAMPLES_AT_48K
        )  # type: ignore[return-value]

    @property
    def excitation_frames(self) -> int:
        self.validate()
        return max(1, (self.sample_rate * self.excitation_milliseconds) // 1000)


def _xorshift32(state: int) -> int:
    state ^= (state << 13) & 0xFFFFFFFF
    state ^= state >> 17
    state ^= (state << 5) & 0xFFFFFFFF
    return state & 0xFFFFFFFF


def _hadamard(values: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    a, b, c, d = values
    return (
        _round_div(a + b + c + d, 2),
        _round_div(a - b + c - d, 2),
        _round_div(a + b - c - d, 2),
        _round_div(a - b - c + d, 2),
    )


class Knotfield:
    """Four incommensurate delay loops with Hadamard cross-coupling."""

    def __init__(self, parameters: Parameters = Parameters()) -> None:
        parameters.validate()
        self.parameters = parameters
        self._lengths = parameters.delay_lengths
        self._lines = [[0] * length for length in self._lengths]
        self._indices = [0, 0, 0, 0]
        self._lowpass = [0, 0, 0, 0]
        self._rng = parameters.seed
        self._frame_index = 0
        self._muted = False
        self._tail_silenced = False

    @property
    def frame_index(self) -> int:
        return self._frame_index

    @property
    def tail_silenced(self) -> bool:
        return self._tail_silenced

    @property
    def tail_silence_floor_q15(self) -> int:
        return TAIL_STATE_FLOOR_Q15

    def _clear_state(self) -> None:
        for line in self._lines:
            line[:] = [0] * len(line)
        self._indices[:] = [0, 0, 0, 0]
        self._lowpass[:] = [0, 0, 0, 0]

    def mute(self) -> None:
        """Hard stop: clear feedback history immediately and output exact zero."""
        self._clear_state()
        self._muted = True

    def trigger(self) -> None:
        """Start a fresh deterministic excitation and clear all old loop state."""
        self._clear_state()
        self._rng = self.parameters.seed
        self._frame_index = 0
        self._muted = False
        self._tail_silenced = False

    def process_frame(self) -> tuple[int, int]:
        if self._muted or self._tail_silenced:
            self._frame_index += 1
            return 0, 0

        delayed = tuple(
            self._lines[index][self._indices[index]]
            for index in range(4)
        )
        excitation_active = self._frame_index < self.parameters.excitation_frames
        pluck_envelope_q15 = (
            _pluck_envelope_q15(self._frame_index, self.parameters.excitation_frames)
            if excitation_active and self.parameters.excitation_kind == "pluck"
            else Q15
        )
        damping_q15 = _percent_q15(self.parameters.damping_percent)
        for index in range(4):
            difference = delayed[index] - self._lowpass[index]
            self._lowpass[index] += _mul_q15(difference, damping_q15)

        if (
            not excitation_active
            and self._frame_index % min(self._lengths) == 0
        ):
            state_peak = max(
                (abs(value) for line in self._lines for value in line),
                default=0,
            )
            state_peak = max(state_peak, *(abs(value) for value in self._lowpass))
            if state_peak <= TAIL_STATE_FLOOR_Q15:
                self._clear_state()
                self._tail_silenced = True
                self._frame_index += 1
                return 0, 0

        coupled = _hadamard(tuple(self._lowpass))
        feedback_q15 = _percent_q15(self.parameters.feedback_percent)
        saturation_q15 = _percent_q15(self.parameters.saturation_percent)
        excitation_q15 = _percent_q15(self.parameters.excitation_gain_percent)

        for index in range(4):
            excitation = 0
            if excitation_active:
                self._rng = _xorshift32(self._rng)
                noise_q15 = (self._rng >> 16) - Q15
                if self.parameters.excitation_kind == "impulse":
                    noise_q15 = Q15 - 1 if self._frame_index == 0 and index in (0, 2) else (
                        -Q15 if self._frame_index == 0 else 0
                    )
                elif self.parameters.excitation_kind == "pluck":
                    noise_q15 = _mul_q15(noise_q15, pluck_envelope_q15)
                if self.parameters.excitation_kind == "impulse" and self._frame_index > 0:
                    noise_q15 = 0
                excitation = _mul_q15(noise_q15, excitation_q15)

            loop_input = excitation + _mul_q15(coupled[index], feedback_q15)
            linear_q15 = _clamp(loop_input, PCM16_MIN, PCM16_MAX)
            curved_q15 = _soft_saturate(loop_input)
            shaped_q15 = _clamp(
                linear_q15 + _mul_q15(curved_q15 - linear_q15, saturation_q15),
                PCM16_MIN,
                PCM16_MAX,
            )

            position = self._indices[index]
            self._lines[index][position] = shaped_q15
            self._indices[index] = (position + 1) % self._lengths[index]

        left_bus = _round_div(
            self._lowpass[0] + self._lowpass[1] - self._lowpass[2] - self._lowpass[3],
            2,
        )
        right_bus = _round_div(
            self._lowpass[0] - self._lowpass[1] + self._lowpass[2] - self._lowpass[3],
            2,
        )
        output_gain_q15 = _percent_q15(self.parameters.output_gain_percent)
        left = _clamp(_mul_q15(left_bus, output_gain_q15), -SAFE_PEAK_Q15, SAFE_PEAK_Q15)
        right = _clamp(_mul_q15(right_bus, output_gain_q15), -SAFE_PEAK_Q15, SAFE_PEAK_Q15)
        self._frame_index += 1
        return left, right

    def render(self, frames: int, mute_at_frame: int | None = None) -> list[tuple[int, int]]:
        if frames < 0:
            raise ValueError("frames must be nonnegative")
        if mute_at_frame is not None and not 0 <= mute_at_frame <= frames:
            raise ValueError("mute_at_frame must be within the render")
        rendered: list[tuple[int, int]] = []
        for frame in range(frames):
            if mute_at_frame == frame:
                self.mute()
            rendered.append(self.process_frame())
        if mute_at_frame == frames:
            self.mute()
        return rendered


def pcm16le_bytes(frames: list[tuple[int, int]]) -> bytes:
    """Serialize interleaved stereo PCM16 without platform-endian assumptions."""
    import struct

    pcm = bytearray(len(frames) * 4)
    for index, (left, right) in enumerate(frames):
        if not PCM16_MIN <= left <= PCM16_MAX or not PCM16_MIN <= right <= PCM16_MAX:
            raise ValueError("sample outside PCM16")
        struct.pack_into("<hh", pcm, index * 4, left, right)
    return bytes(pcm)
