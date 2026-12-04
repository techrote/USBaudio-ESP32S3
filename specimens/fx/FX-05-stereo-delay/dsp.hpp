// SPDX-License-Identifier: MIT
#pragma once

// FX-05: independent stereo feedback delay. Original implementation for this
// repository. Stereo PCM16 at 48 kHz; no dependencies beyond C++17/libm.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <type_traits>

namespace fx05 {

enum class Interpolation : unsigned { linear = 0, nearest = 1 };

struct Params {
    float left_ms = 245.0f;
    float right_ms = 367.0f;
    float feedback = 0.48f;
    float cross_feedback = 0.65f;
    float wet = 0.33f;
    float damping = 0.42f; // Feedback one-pole memory: 0 bypasses damping.
    float input_gain = 0.80f;
    float output_gain = 0.80f;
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
    // Explicit round-to-nearest, ties away from zero, followed by saturation.
    const float scaled = value * 32768.0f;
    const int rounded = static_cast<int>(scaled >= 0.0f ? scaled + 0.5f : scaled - 0.5f);
    return static_cast<int16_t>(std::max(-32768, std::min(rounded, 32767)));
}

template <typename Storage = int16_t> class BasicEngine {
    static_assert(std::is_same<Storage, int16_t>::value || std::is_same<Storage, float>::value,
                  "Only PCM16 and float delay storage are qualified");
public:
    static constexpr uint32_t sample_rate = 48000;
    static constexpr unsigned preset_count = 3;
    static constexpr std::size_t history_frames = 32768;
    static constexpr std::size_t history_bytes = 2 * history_frames * sizeof(Storage);
    static constexpr float maximum_delay_ms = (history_frames - 2) * (1000.0f / sample_rate);
    static constexpr const char* preset_name(unsigned index) {
        return index == 0 ? "Stereo echo" : index == 1 ? "Slapback" : "Evolving cross echo";
    }

    BasicEngine() { set_params(Params{}); reset(); }

    void set_params(const Params& proposed) {
        const Params defaults{};
        target_.left_ms = finite_clamp(proposed.left_ms, 1.0f / 48.0f,
                                      maximum_delay_ms, defaults.left_ms);
        target_.right_ms = finite_clamp(proposed.right_ms, 1.0f / 48.0f,
                                       maximum_delay_ms, defaults.right_ms);
        target_.feedback = finite_clamp(proposed.feedback, 0.0f, 0.86f, defaults.feedback);
        target_.cross_feedback = finite_clamp(proposed.cross_feedback, 0.0f, 1.0f,
                                              defaults.cross_feedback);
        target_.wet = finite_clamp(proposed.wet, 0.0f, 1.0f, defaults.wet);
        target_.damping = finite_clamp(proposed.damping, 0.0f, 0.98f, defaults.damping);
        target_.input_gain = finite_clamp(proposed.input_gain, 0.0f, 1.0f,
                                          defaults.input_gain);
        target_.output_gain = finite_clamp(proposed.output_gain, 0.0f, 1.0f,
                                           defaults.output_gain);
        target_.interpolation = proposed.interpolation == Interpolation::nearest
                                    ? Interpolation::nearest : Interpolation::linear;
    }

    const Params& params() const { return target_; }

    void set_preset(unsigned index) {
        Params p{};
        if (index == 1) {
            p.left_ms = 82.0f; p.right_ms = 111.0f; p.feedback = 0.17f;
            p.cross_feedback = 0.12f; p.wet = 0.25f; p.damping = 0.23f;
        } else if (index == 2) {
            p.left_ms = 517.0f; p.right_ms = 643.0f; p.feedback = 0.76f;
            p.cross_feedback = 0.84f; p.wet = 0.39f; p.damping = 0.68f;
            p.input_gain = 0.64f; p.output_gain = 0.74f;
        }
        set_params(p);
    }

    // Controls, reset, and process must be owned by the same audio task. No
    // concurrent reset is safe. Reset is bounded O(history_frames), not an ISR.
    // It retains selected controls/bypass and discards every old audio sample.
    void reset() {
        for (auto& channel : history_) channel.fill(Storage{});
        write_ = 0;
        damping_state_.fill(0.0f);
        current_ = target_;
        left_delay_ = target_.left_ms * 48.0f;
        right_delay_ = target_.right_ms * 48.0f;
    }

    // Bypass is exact PCM copy. Both transitions clear the tail, preventing
    // stale output on re-engagement; switching is intended at a block boundary.
    void set_bypass(bool enabled) {
        if (bypass_ != enabled) { bypass_ = enabled; reset(); }
    }
    bool bypass() const { return bypass_; }

    // In-place operation is supported. Partial overlap is not supported.
    void process(const int16_t* input, int16_t* output, std::size_t frames) {
        if (bypass_) {
            if (input != output) std::copy_n(input, frames * 2, output);
            return;
        }
        for (std::size_t i = 0; i < frames; ++i) {
            smooth();
            const float left = static_cast<float>(input[2 * i]) / 32768.0f;
            const float right = static_cast<float>(input[2 * i + 1]) / 32768.0f;
            const float delayed_left = read(0, left_delay_);
            const float delayed_right = read(1, right_delay_);
            damping_state_[0] = zero_tiny(current_.damping * damping_state_[0] +
                                         (1.0f - current_.damping) * delayed_left);
            damping_state_[1] = zero_tiny(current_.damping * damping_state_[1] +
                                         (1.0f - current_.damping) * delayed_right);
            const float cross = current_.cross_feedback;
            const float feedback_left = (1.0f - cross) * damping_state_[0] +
                                        cross * damping_state_[1];
            const float feedback_right = (1.0f - cross) * damping_state_[1] +
                                         cross * damping_state_[0];
            history_[0][write_] = store(current_.input_gain * left +
                                        current_.feedback * feedback_left);
            history_[1][write_] = store(current_.input_gain * right +
                                        current_.feedback * feedback_right);
            output[2 * i] = pcm16(current_.output_gain *
                                  ((1.0f - current_.wet) * left + current_.wet * delayed_left));
            output[2 * i + 1] = pcm16(current_.output_gain *
                                      ((1.0f - current_.wet) * right + current_.wet * delayed_right));
            write_ = (write_ + 1) & (history_frames - 1);
        }
    }

    // Diagnostic scan, deliberately excluded from the audio callback.
    float maximum_state() const {
        float maximum = 0.0f;
        for (const auto& channel : history_)
            for (const auto value : channel) maximum = std::max(maximum, std::fabs(load(value)));
        return maximum;
    }
    bool has_subnormal_state() const {
        const float values[] = {damping_state_[0], damping_state_[1], current_.feedback,
            current_.cross_feedback, current_.wet, current_.damping, current_.input_gain,
            current_.output_gain, left_delay_, right_delay_};
        for (float value : values) if (std::fpclassify(value) == FP_SUBNORMAL) return true;
        return false;
    }

private:
    static float load(Storage value) {
        if constexpr (std::is_same<Storage, int16_t>::value)
            return static_cast<float>(value) / 32768.0f;
        else return value;
    }
    static Storage store(float value) {
        if (!std::isfinite(value)) value = 0.0f;
        value = std::max(-0.98f, std::min(value, 0.98f));
        // Same sub-LSB deadband in both storage variants. Compact history uses
        // truncation toward zero: nearest rounding can sustain a 1--3 LSB
        // feedback limit cycle at gain .86. Output conversion remains nearest.
        if (std::fabs(value) < 1.0f / 32768.0f) value = 0.0f;
        if constexpr (std::is_same<Storage, int16_t>::value)
            return static_cast<int16_t>(static_cast<int>(value * 32768.0f));
        else return value;
    }
    float read(unsigned channel, float delay) const {
        const unsigned integer = static_cast<unsigned>(delay);
        const float fraction = delay - static_cast<float>(integer);
        const auto recent = (write_ + history_frames - integer) & (history_frames - 1);
        if (target_.interpolation == Interpolation::nearest) {
            return load(history_[channel][(recent + history_frames -
                                           (fraction >= 0.5f ? 1U : 0U)) & (history_frames - 1)]);
        }
        const float a = load(history_[channel][recent]);
        const float b = load(history_[channel][(recent + history_frames - 1) & (history_frames - 1)]);
        return a + fraction * (b - a);
    }
    void smooth() {
        // Delay slew <= 0.25 samples/frame: deliberate tape-like pitch movement.
        // Other scalar controls use a 1000-sample (~20.8 ms) one-pole transition.
        left_delay_ += std::max(-0.25f, std::min(target_.left_ms * 48.0f - left_delay_, 0.25f));
        right_delay_ += std::max(-0.25f, std::min(target_.right_ms * 48.0f - right_delay_, 0.25f));
        constexpr float speed = 0.001f;
        current_.feedback = zero_tiny(current_.feedback + speed * (target_.feedback - current_.feedback));
        current_.cross_feedback = zero_tiny(current_.cross_feedback + speed * (target_.cross_feedback - current_.cross_feedback));
        current_.wet = zero_tiny(current_.wet + speed * (target_.wet - current_.wet));
        current_.damping = zero_tiny(current_.damping + speed * (target_.damping - current_.damping));
        current_.input_gain = zero_tiny(current_.input_gain + speed * (target_.input_gain - current_.input_gain));
        current_.output_gain = zero_tiny(current_.output_gain + speed * (target_.output_gain - current_.output_gain));
    }

    std::array<std::array<Storage, history_frames>, 2> history_{};
    std::array<float, 2> damping_state_{};
    Params target_{};
    Params current_{};
    std::size_t write_ = 0;
    float left_delay_ = 0.0f;
    float right_delay_ = 0.0f;
    bool bypass_ = false;
};

using Engine = BasicEngine<int16_t>;
using FloatEngine = BasicEngine<float>;

} // namespace fx05
