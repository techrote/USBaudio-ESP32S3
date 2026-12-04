#pragma once

// FX-12: independent stereo-linked downward noise gate.
// One peak detector drives both channels; the processing path is bounded,
// allocation-free, and supports exact PCM16 bypass and in-place operation.
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace fx12 {

struct Params {
    float threshold_db = -42.0f;
    float hysteresis_db = 8.0f;
    float floor_db = -60.0f;
    float attack_ms = 2.0f;
    float hold_ms = 50.0f;
    float release_ms = 100.0f;
};

namespace detail {
inline float bounded(float x, float lo, float hi, float fallback) {
    return std::isfinite(x) ? std::max(lo, std::min(hi, x)) : fallback;
}

inline float db_to_gain(float db) {
    return std::pow(10.0f, db * (1.0f / 20.0f));
}

inline float one_pole_step(float milliseconds, unsigned sample_rate) {
    if (milliseconds <= 0.0f) return 1.0f;
    const float tau_samples = milliseconds * (0.001f * static_cast<float>(sample_rate));
    return 1.0f - std::exp(-1.0f / std::max(1.0f, tau_samples));
}

inline bool meets_threshold(float level, float threshold) {
    // A float one-pole detector can settle a few ULP below a constant input.
    // 1e-4 relative slack is under 0.0009 dB and makes an exact threshold-level
    // sustained PCM signal reachable without comparing raw transient peaks.
    return level >= threshold * (1.0f - 1.0e-4f);
}

inline int16_t pcm(float x) {
    if (!std::isfinite(x)) return 0;
    x = std::max(-1.0f, std::min(32767.0f / 32768.0f, x));
    const float scaled = x * 32768.0f;
    const int32_t rounded = static_cast<int32_t>(scaled >= 0.0f ? scaled + 0.5f : scaled - 0.5f);
    return static_cast<int16_t>(rounded);
}
} // namespace detail

class Engine {
public:
    static constexpr unsigned sample_rate = 48000;
    static constexpr unsigned preset_count = 3;

    Engine() { set_preset(0); reset(); }

    void set_params(Params p) {
        p.threshold_db = detail::bounded(p.threshold_db, -90.0f, 0.0f, -42.0f);
        p.hysteresis_db = detail::bounded(p.hysteresis_db, 0.0f, 24.0f, 8.0f);
        p.floor_db = detail::bounded(p.floor_db, -96.0f, 0.0f, -60.0f);
        p.attack_ms = detail::bounded(p.attack_ms, 0.0f, 100.0f, 2.0f);
        p.hold_ms = detail::bounded(p.hold_ms, 0.0f, 2000.0f, 50.0f);
        p.release_ms = detail::bounded(p.release_ms, 1.0f, 2000.0f, 100.0f);
        target_ = p;

        // Expensive transcendental work is control-rate only. process() uses
        // the cached linear thresholds, gains and one-pole step coefficients.
        open_threshold_ = detail::db_to_gain(p.threshold_db);
        close_threshold_ = detail::db_to_gain(p.threshold_db - p.hysteresis_db);
        floor_gain_ = detail::db_to_gain(p.floor_db);
        attack_step_ = detail::one_pole_step(p.attack_ms, sample_rate);
        release_step_ = detail::one_pole_step(p.release_ms, sample_rate);
        hold_frames_ = static_cast<uint32_t>(p.hold_ms * (sample_rate / 1000.0f) + 0.5f);
    }

    const Params& params() const { return target_; }

    void set_preset(unsigned index) {
        switch (index % preset_count) {
        case 0: set_params({-42.0f, 8.0f, -60.0f, 2.0f, 50.0f, 100.0f}); break;
        case 1: set_params({-55.0f, 12.0f, -72.0f, 8.0f, 180.0f, 350.0f}); break;
        default: set_params({-30.0f, 4.0f, -80.0f, 0.5f, 15.0f, 45.0f}); break;
        }
    }

    static const char* preset_name(unsigned index) {
        constexpr const char* names[preset_count] = {"studio-expander", "gentle-room", "percussive-gate"};
        return names[index % preset_count];
    }

    void reset() {
        detector_ = 0.0f;
        gain_ = floor_gain_;
        hold_remaining_ = 0;
        gate_open_ = false;
    }

    void set_bypass(bool enabled) {
        if (enabled != bypass_) reset();
        bypass_ = enabled;
    }

    bool bypass() const { return bypass_; }
    bool gate_open() const { return gate_open_; }
    float detector() const { return detector_; }
    float gain() const { return gain_; }
    uint32_t hold_remaining() const { return hold_remaining_; }

    void process(const int16_t* input, int16_t* output, size_t frames) {
        if (!output || frames == 0) return;
        if (bypass_) {
            if (input) std::memmove(output, input, frames * 2 * sizeof(int16_t));
            else std::memset(output, 0, frames * 2 * sizeof(int16_t));
            return;
        }

        for (size_t n = 0; n < frames; ++n) {
            // Read both samples before writing so exact in-place processing is safe.
            const int16_t left = input ? input[2 * n] : 0;
            const int16_t right = input ? input[2 * n + 1] : 0;
            const int32_t abs_left = left < 0 ? -int32_t(left) : int32_t(left);
            const int32_t abs_right = right < 0 ? -int32_t(right) : int32_t(right);
            const float peak = static_cast<float>(std::max(abs_left, abs_right)) * (1.0f / 32768.0f);

            // Fixed 0.5 ms detector attack and 20 ms detector release keep
            // threshold decisions stable; audible gain ramps are user controls.
            const float detector_step = peak > detector_ ? detector_attack_step_ : detector_release_step_;
            detector_ += detector_step * (peak - detector_);

            if (!gate_open_) {
                if (detail::meets_threshold(detector_, open_threshold_)) {
                    gate_open_ = true;
                    hold_remaining_ = hold_frames_;
                }
            } else if (detail::meets_threshold(detector_, close_threshold_)) {
                hold_remaining_ = hold_frames_;
            } else if (hold_remaining_ != 0) {
                --hold_remaining_;
            } else {
                gate_open_ = false;
            }

            const float target_gain = gate_open_ ? 1.0f : floor_gain_;
            const float step = gate_open_ ? attack_step_ : release_step_;
            gain_ += step * (target_gain - gain_);
            const float applied = gain_;
            output[2 * n] = detail::pcm((static_cast<float>(left) * (1.0f / 32768.0f)) * applied);
            output[2 * n + 1] = detail::pcm((static_cast<float>(right) * (1.0f / 32768.0f)) * applied);
        }
    }

private:
    static constexpr float detector_attack_step_ = 1.0f - 0.9591894571f; // 0.5 ms at 48 kHz
    static constexpr float detector_release_step_ = 1.0f - 0.9989588758f; // 20 ms at 48 kHz
    Params target_{};
    float open_threshold_ = 0.0079432823f;
    float close_threshold_ = 0.0031622776f;
    float floor_gain_ = 0.001f;
    float attack_step_ = 0.0206178f;
    float release_step_ = 0.00020831f;
    float detector_ = 0.0f;
    float gain_ = 0.001f;
    uint32_t hold_frames_ = 2400;
    uint32_t hold_remaining_ = 0;
    bool gate_open_ = false;
    bool bypass_ = false;
};

} // namespace fx12
