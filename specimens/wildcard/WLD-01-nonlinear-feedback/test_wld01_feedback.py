from __future__ import annotations

import unittest
from dataclasses import replace
from math import gcd

from wld01_feedback import (
    SAFE_PEAK_Q15,
    Knotfield,
    Parameters,
    _mul_q15,
    _pluck_envelope_q15,
    _soft_saturate,
    pcm16le_bytes,
)


class KnotfieldTests(unittest.TestCase):
    def test_default_render_is_audible_and_within_safe_peak(self) -> None:
        frames = Knotfield().render(48_000)
        flattened = [sample for frame in frames for sample in frame]
        self.assertTrue(any(flattened))
        self.assertLessEqual(max(abs(sample) for sample in flattened), SAFE_PEAK_Q15)
        self.assertEqual(len(pcm16le_bytes(frames)), 48_000 * 4)

    def test_render_is_seeded_and_byte_deterministic(self) -> None:
        parameters = Parameters(seed=0x13579BDF)
        first = pcm16le_bytes(Knotfield(parameters).render(12_000))
        second = pcm16le_bytes(Knotfield(parameters).render(12_000))
        changed = pcm16le_bytes(Knotfield(replace(parameters, seed=0x13579BE0)).render(12_000))
        self.assertEqual(first, second)
        self.assertNotEqual(first, changed)

    def test_nonlinearity_changes_the_same_excitation_materially(self) -> None:
        nonlinear = Parameters(feedback_percent=98, saturation_percent=100)
        linear = replace(nonlinear, saturation_percent=0)
        wet = Knotfield(nonlinear).render(48_000)
        dry_reference = Knotfield(linear).render(48_000)
        differences = [
            abs(wet[index][channel] - dry_reference[index][channel])
            for index in range(len(wet))
            for channel in range(2)
        ]
        self.assertGreater(max(differences), 500)
        self.assertGreater(sum(value * value for value in differences) // len(differences), 10_000)

    def test_pluck_is_a_linearly_decaying_noise_burst(self) -> None:
        common = Parameters(
            sample_rate=48_000,
            feedback_percent=0,
            damping_percent=100,
            saturation_percent=0,
            output_gain_percent=0,
            excitation_gain_percent=100,
            excitation_milliseconds=1,
            seed=0x2468ACE1,
        )
        noise = Knotfield(replace(common, excitation_kind="noise"))
        pluck = Knotfield(replace(common, excitation_kind="pluck"))
        for _ in range(common.excitation_frames):
            noise.process_frame()
            pluck.process_frame()
        for frame in range(common.excitation_frames):
            envelope = _pluck_envelope_q15(frame, common.excitation_frames)
            expected = _mul_q15(noise._lines[0][frame], envelope)
            self.assertEqual(pluck._lines[0][frame], expected)
        self.assertEqual(_pluck_envelope_q15(0, 48), 32_768)
        self.assertEqual(_pluck_envelope_q15(24, 48), 16_384)
        self.assertEqual(_pluck_envelope_q15(47, 48), 683)
        self.assertEqual(_pluck_envelope_q15(48, 48), 0)

    def test_soft_saturation_is_monotone_and_bounded(self) -> None:
        values = [_soft_saturate(value) for value in range(-2 * 32_768, 2 * 32_768 + 1, 128)]
        self.assertEqual(values, sorted(values))
        self.assertGreaterEqual(min(values), -32_768)
        self.assertLessEqual(max(values), 32_767)
        for value in range(0, 2 * 32_768 + 1, 257):
            self.assertLessEqual(abs(_soft_saturate(value) + _soft_saturate(-value)), 1)

    def test_delay_lengths_do_not_share_a_sample_period_at_48khz(self) -> None:
        delays = Parameters().delay_lengths
        common = delays[0]
        for length in delays[1:]:
            common = gcd(common, length)
        self.assertEqual(common, 1)

    def test_feedback_extremes_remain_bounded(self) -> None:
        configurations = (
            Parameters(feedback_percent=0, damping_percent=1, saturation_percent=0,
                       output_gain_percent=40, excitation_gain_percent=100, seed=1),
            Parameters(feedback_percent=98, damping_percent=1, saturation_percent=100,
                       output_gain_percent=40, excitation_gain_percent=100, seed=2),
            Parameters(feedback_percent=98, damping_percent=100, saturation_percent=0,
                       output_gain_percent=40, excitation_gain_percent=100, seed=3),
            Parameters(feedback_percent=98, damping_percent=100, saturation_percent=100,
                       output_gain_percent=40, excitation_gain_percent=100, seed=0xFFFFFFFF),
        )
        for parameters in configurations:
            with self.subTest(parameters=parameters):
                frames = Knotfield(parameters).render(parameters.sample_rate)
                peak = max(abs(value) for frame in frames for value in frame)
                self.assertLessEqual(peak, SAFE_PEAK_Q15)
                self.assertGreater(peak, 0)

    def test_mute_clears_the_tail_and_trigger_starts_a_fresh_note(self) -> None:
        engine = Knotfield()
        initial = engine.render(4_000)
        self.assertTrue(any(left or right for left, right in initial))
        engine.mute()
        self.assertEqual([engine.process_frame() for _ in range(512)], [(0, 0)] * 512)
        engine.trigger()
        restarted = engine.render(4_000)
        self.assertTrue(any(left or right for left, right in restarted))
        self.assertEqual(restarted, initial)

    def test_parameter_limits_reject_unsafe_values(self) -> None:
        invalid = (
            replace(Parameters(), feedback_percent=99),
            replace(Parameters(), damping_percent=0),
            replace(Parameters(), output_gain_percent=41),
            replace(Parameters(), seed=0),
            replace(Parameters(), sample_rate=7_999),
        )
        for parameters in invalid:
            with self.subTest(parameters=parameters):
                with self.assertRaises(ValueError):
                    Knotfield(parameters)

    def test_mute_at_frame_is_exact_and_persistent(self) -> None:
        frames = Knotfield().render(4_000, mute_at_frame=2_000)
        self.assertTrue(any(left or right for left, right in frames[:2_000]))
        self.assertEqual(frames[2_000:], [(0, 0)] * 2_000)

    def test_max_feedback_tail_latches_to_declared_silence_floor(self) -> None:
        parameters = Parameters(
            sample_rate=8_000,
            feedback_percent=98,
            damping_percent=100,
            saturation_percent=0,
            output_gain_percent=40,
            excitation_gain_percent=100,
            excitation_milliseconds=1,
            excitation_kind="impulse",
        )
        engine = Knotfield(parameters)
        frames = engine.render(parameters.sample_rate * 30)
        self.assertTrue(engine.tail_silenced)
        self.assertTrue(any(left or right for left, right in frames))
        self.assertEqual(engine.process_frame(), (0, 0))
        engine.trigger()
        self.assertFalse(engine.tail_silenced)
        self.assertEqual(
            engine.render(parameters.sample_rate * 20),
            Knotfield(parameters).render(parameters.sample_rate * 20),
        )


if __name__ == "__main__":
    unittest.main()
