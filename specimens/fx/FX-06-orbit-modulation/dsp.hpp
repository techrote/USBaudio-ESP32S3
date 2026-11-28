// SPDX-License-Identifier: MIT
#pragma once

// FX-06: a three-voice stereo chorus / flanger / vibrato. Independent engine.
#include "sine_table.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace fx06 {

enum class Interpolation : unsigned { linear = 0, cubic = 1 };

struct Params {
    float base_ms = 15.5f;
    float depth_ms = 4.5f;
    float rate_hz = 0.43f;
    float stereo_phase = 0.25f; // Cycles: right LFO relative to left.
    float feedback = 0.16f;
    float cross_feedback = 0.0f;
    float wet = 0.42f;
    float damping = 0.28f;
    float input_gain = 0.8f;
    float output_gain = 0.8f;
    unsigned voices = 3;
    Interpolation interpolation = Interpolation::linear;
};

inline float finite_clamp(float value, float low, float high, float fallback) {
    if (!std::isfinite(value)) return fallback;
    if (std::fabs(value) < 1.0e-20f) value = 0.0f;
    return std::max(low, std::min(value, high));
}
inline float zero_tiny(float value) { return std::fabs(value) < 1.0e-20f ? 0.0f : value; }

inline int16_t pcm16(float value) {
    if (!std::isfinite(value)) return 0;
    value = std::max(-1.0f, std::min(value, 32767.0f / 32768.0f));
    const float scaled = value * 32768.0f;
    const int rounded = static_cast<int>(scaled >= 0.0f ? scaled + 0.5f : scaled - 0.5f);
    return static_cast<int16_t>(std::max(-32768, std::min(rounded, 32767)));
}

inline float sine(uint32_t phase) {
    const unsigned index = phase >> 24;
    const float fraction = static_cast<float>(phase & 0x00ffffffU) / 16777216.0f;
    return sine_table[index] + fraction * (sine_table[index + 1] - sine_table[index]);
}

class Engine {
public:
    static constexpr uint32_t sample_rate = 48000;
    static constexpr unsigned preset_count = 3;
    static constexpr std::size_t history_frames = 2048;
    static constexpr std::size_t history_bytes = 2 * history_frames * sizeof(float);
    static constexpr const char* preset_name(unsigned index) {
        return index == 0 ? "Orbit chorus" : index == 1 ? "Metal ribbon flanger" : "Stereo drift vibrato";
    }

    Engine() { set_params(Params{}); reset(); }

    void set_params(const Params& proposed) {
        const Params defaults{};
        target_.base_ms = finite_clamp(proposed.base_ms, 0.25f, 25.0f, defaults.base_ms);
        target_.depth_ms = finite_clamp(proposed.depth_ms, 0.0f,
                                        std::min(12.0f, target_.base_ms - 0.125f),
                                        std::min(defaults.depth_ms, target_.base_ms - 0.125f));
        target_.rate_hz = finite_clamp(proposed.rate_hz, 0.0f, 8.0f, defaults.rate_hz);
        target_.stereo_phase = finite_clamp(proposed.stereo_phase, 0.0f, 0.999999f,
                                            defaults.stereo_phase);
        target_.feedback = finite_clamp(proposed.feedback, -0.72f, 0.72f, defaults.feedback);
        target_.cross_feedback = finite_clamp(proposed.cross_feedback, 0.0f, 1.0f,
                                               defaults.cross_feedback);
        target_.wet = finite_clamp(proposed.wet, 0.0f, 1.0f, defaults.wet);
        target_.damping = finite_clamp(proposed.damping, 0.0f, 0.95f, defaults.damping);
        target_.input_gain = finite_clamp(proposed.input_gain, 0.0f, 1.0f, defaults.input_gain);
        target_.output_gain = finite_clamp(proposed.output_gain, 0.0f, 1.0f, defaults.output_gain);
        target_.voices = std::max(1U, std::min(proposed.voices, 3U));
        target_.interpolation = proposed.interpolation == Interpolation::cubic
                                    ? Interpolation::cubic : Interpolation::linear;
    }

    const Params& params() const { return target_; }

    void set_preset(unsigned index) {
        Params p{};
        if (index == 1) {
            p.base_ms = 2.6f; p.depth_ms = 2.15f; p.rate_hz = 0.19f;
            p.feedback = -0.58f; p.cross_feedback = 0.12f; p.wet = 0.5f;
            p.damping = 0.12f; p.voices = 1; p.stereo_phase = 0.33f;
            p.output_gain = 0.74f;
        } else if (index == 2) {
            p.base_ms = 11.0f; p.depth_ms = 0.68f; p.rate_hz = 2.7f;
            p.feedback = 0.0f; p.wet = 1.0f; p.voices = 1;
            p.stereo_phase = 0.5f; p.interpolation = Interpolation::cubic;
        }
        set_params(p);
    }

    // Audio task ownership is required: no controls/reset racing process().
    // Reset retains controls/bypass, clears history and restarts LFO phase.
    void reset() {
        for (auto& channel : history_) channel.fill(0.0f);
        damping_state_.fill(0.0f);
        phase_ = 0;
        write_ = 0;
        current_ = target_;
    }

    void set_bypass(bool enabled) {
        if (bypass_ != enabled) { bypass_ = enabled; reset(); }
    }
    bool bypass() const { return bypass_; }

    // Stereo interleaved frames. Exact input==output is valid; partial overlap
    // is not. Fixed three-voice maximum, no allocations, locks or callback I/O.
    void process(const int16_t* input, int16_t* output, std::size_t frames) {
        if (bypass_) {
            if (input != output) std::copy_n(input, frames * 2, output);
            return;
        }
        for (std::size_t i = 0; i < frames; ++i) {
            smooth();
            const float left = static_cast<float>(input[2 * i]) / 32768.0f;
            const float right = static_cast<float>(input[2 * i + 1]) / 32768.0f;
            float wet_left = 0.0f;
            float wet_right = 0.0f;
            const uint32_t right_offset = static_cast<uint32_t>(current_.stereo_phase * 4294967296.0f);
            for (unsigned voice = 0; voice < target_.voices; ++voice) {
                // Three phases retain the same fixed positions when reducing
                // voice count. A single voice is a true modulated delay.
                const uint32_t voice_phase = phase_ + voice * 1431655765U;
                const float left_delay = 48.0f * (current_.base_ms + current_.depth_ms * sine(voice_phase));
                const float right_delay = 48.0f * (current_.base_ms + current_.depth_ms * sine(voice_phase + right_offset));
                wet_left += read(0, left_delay);
                wet_right += read(1, right_delay);
            }
            const float norm = 1.0f / static_cast<float>(target_.voices);
            wet_left *= norm; wet_right *= norm;
            damping_state_[0] = zero_tiny(current_.damping * damping_state_[0] +
                                         (1.0f - current_.damping) * wet_left);
            damping_state_[1] = zero_tiny(current_.damping * damping_state_[1] +
                                         (1.0f - current_.damping) * wet_right);
            const float cross = current_.cross_feedback;
            history_[0][write_] = bounded(current_.input_gain * left + current_.feedback *
                                          ((1.0f - cross) * damping_state_[0] + cross * damping_state_[1]));
            history_[1][write_] = bounded(current_.input_gain * right + current_.feedback *
                                          ((1.0f - cross) * damping_state_[1] + cross * damping_state_[0]));
            output[2 * i] = pcm16(current_.output_gain *
                                  ((1.0f - current_.wet) * left + current_.wet * wet_left));
            output[2 * i + 1] = pcm16(current_.output_gain *
                                      ((1.0f - current_.wet) * right + current_.wet * wet_right));
            write_ = (write_ + 1) & (history_frames - 1);
            // Defined unsigned wrap. One phase-count step is fs/2^32 Hz;
            // float conversion/rounding is bounded and never accumulates in
            // phase magnitude. No per-sample trigonometry.
            phase_ += static_cast<uint32_t>(current_.rate_hz * (4294967296.0f / 48000.0f) + 0.5f);
        }
    }

    // Diagnostic only; never called in the callback by this implementation.
    float maximum_state() const {
        float maximum = 0.0f;
        for (const auto& channel : history_)
            for (float value : channel) maximum = std::max(maximum, std::fabs(value));
        return maximum;
    }
    bool has_subnormal_state() const {
        const float values[] = {damping_state_[0], damping_state_[1], current_.base_ms,
            current_.depth_ms, current_.rate_hz, current_.stereo_phase, current_.feedback,
            current_.cross_feedback, current_.wet, current_.damping, current_.input_gain,
            current_.output_gain};
        for (float value : values) if (std::fpclassify(value) == FP_SUBNORMAL) return true;
        return false;
    }

private:
    static float bounded(float value) {
        if (!std::isfinite(value)) return 0.0f;
        if (std::fabs(value) < 1.0e-20f) return 0.0f;
        return std::max(-0.98f, std::min(value, 0.98f));
    }
    float tap(unsigned channel, std::size_t index) const {
        return history_[channel][index & (history_frames - 1)];
    }
    float read(unsigned channel, float delay) const {
        // Convex control interpolation preserves base-depth >= 6 frames.
        const unsigned integer = static_cast<unsigned>(delay);
        const float fraction = delay - static_cast<float>(integer);
        const auto recent = write_ + history_frames - integer;
        const float a = tap(channel, recent);
        const float b = tap(channel, recent + history_frames - 1);
        if (target_.interpolation == Interpolation::linear) return a + fraction * (b - a);
        const float before = tap(channel, recent + 1);
        const float after = tap(channel, recent + history_frames - 2);
        // Catmull-Rom interpolating cubic. Four reads and bounded overshoot;
        // history saturation plus |feedback|<=.72 keeps pathological states safe.
        const float c1 = 0.5f * (b - before);
        const float c2 = before - 2.5f * a + 2.0f * b - 0.5f * after;
        const float c3 = 0.5f * (after - before) + 1.5f * (a - b);
        return ((c3 * fraction + c2) * fraction + c1) * fraction + a;
    }
    void smooth() {
        constexpr float speed = 0.0015f; // ~13.9 ms one-pole constant.
        current_.base_ms += speed * (target_.base_ms - current_.base_ms);
        current_.depth_ms = zero_tiny(current_.depth_ms + speed * (target_.depth_ms - current_.depth_ms));
        current_.rate_hz = zero_tiny(current_.rate_hz + speed * (target_.rate_hz - current_.rate_hz));
        current_.stereo_phase = zero_tiny(current_.stereo_phase + speed * (target_.stereo_phase - current_.stereo_phase));
        current_.feedback = zero_tiny(current_.feedback + speed * (target_.feedback - current_.feedback));
        current_.cross_feedback = zero_tiny(current_.cross_feedback + speed * (target_.cross_feedback - current_.cross_feedback));
        current_.wet = zero_tiny(current_.wet + speed * (target_.wet - current_.wet));
        current_.damping = zero_tiny(current_.damping + speed * (target_.damping - current_.damping));
        current_.input_gain = zero_tiny(current_.input_gain + speed * (target_.input_gain - current_.input_gain));
        current_.output_gain = zero_tiny(current_.output_gain + speed * (target_.output_gain - current_.output_gain));
    }

    std::array<std::array<float, history_frames>, 2> history_{};
    std::array<float, 2> damping_state_{};
    Params target_{};
    Params current_{};
    uint32_t phase_ = 0;
    std::size_t write_ = 0;
    bool bypass_ = false;
};

} // namespace fx06
