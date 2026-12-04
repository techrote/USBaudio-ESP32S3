// SPDX-License-Identifier: MIT
// FX-11 is an independent, fixed-rate stereo dynamics processor.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace fx11 {

struct Params {
    float threshold_db = -18.0f; // -48 .. -3 dBFS
    float ratio = 4.0f;          // 1 .. 12, conventional dB ratio
    float knee_db = 6.0f;        // 0 .. 18 dB
    float attack_ms = 10.0f;     // 0.1 .. 100 ms
    float release_ms = 180.0f;   // 10 .. 1000 ms
    float makeup_db = 3.0f;      // 0 .. 18 dB
    float mix = 0.85f;           // 0 .. 1 compressed-path blend
    float output = 0.70f;        // 0 .. 1 linear output gain
};

inline float finite_clamp(float value, float low, float high, float fallback) noexcept {
    if (!std::isfinite(value)) return fallback;
    if (std::abs(value) < 1.0e-20f) value = 0.0f;
    return std::max(low, std::min(high, value));
}

inline float clear_tiny(float value) noexcept {
    return std::abs(value) < 1.0e-20f ? 0.0f : value;
}

class Engine {
public:
    static constexpr unsigned sample_rate = 48000;
    static constexpr unsigned preset_count = 3;

    static constexpr const char* preset_name(unsigned index) noexcept {
        return index == 1 ? "Punch bus" : index == 2 ? "Fast safety" : "Glue compressor";
    }

    Engine() noexcept { set_preset(0); reset(); }

    void set_preset(unsigned index) noexcept {
        Params p;
        if (index == 1) {
            p.threshold_db = -22.0f; p.ratio = 5.0f; p.knee_db = 3.0f;
            p.attack_ms = 35.0f; p.release_ms = 90.0f; p.makeup_db = 5.0f;
            p.mix = 1.0f; p.output = 0.54f;
        } else if (index == 2) {
            p.threshold_db = -9.0f; p.ratio = 12.0f; p.knee_db = 2.0f;
            p.attack_ms = 0.5f; p.release_ms = 60.0f; p.makeup_db = 0.0f;
            p.mix = 1.0f; p.output = 0.65f;
        }
        set_params(p);
    }

    // Control ownership belongs to the processing owner. A parameter change to
    // attack/release updates the detector coefficients immediately; the static
    // curve, makeup, mix, and output controls smooth over approximately 10 ms.
    void set_params(const Params& p, bool immediate = false) noexcept {
        target_.threshold_db = finite_clamp(p.threshold_db, -48.0f, -3.0f, -18.0f);
        target_.ratio = finite_clamp(p.ratio, 1.0f, 12.0f, 4.0f);
        target_.knee_db = finite_clamp(p.knee_db, 0.0f, 18.0f, 6.0f);
        target_.attack_ms = finite_clamp(p.attack_ms, 0.1f, 100.0f, 10.0f);
        target_.release_ms = finite_clamp(p.release_ms, 10.0f, 1000.0f, 180.0f);
        target_.makeup_db = finite_clamp(p.makeup_db, 0.0f, 18.0f, 3.0f);
        target_.mix = finite_clamp(p.mix, 0.0f, 1.0f, 0.85f);
        target_.output = finite_clamp(p.output, 0.0f, 1.0f, 0.70f);
        attack_coeff_ = coefficient(target_.attack_ms);
        release_coeff_ = coefficient(target_.release_ms);
        if (immediate) snap_controls();
    }

    Params parameters() const noexcept { return target_; }

    void set_bypass(bool enabled) noexcept {
        if (bypass_ != enabled) {
            bypass_ = enabled;
            reset();
        }
    }

    bool bypass() const noexcept { return bypass_; }

    void reset() noexcept {
        envelope_ = 0.0f;
        snap_controls();
    }

    bool finite_state() const noexcept {
        return std::isfinite(envelope_) && std::isfinite(current_.threshold_db) &&
               std::isfinite(current_.ratio) && std::isfinite(current_.knee_db) &&
               std::isfinite(current_.makeup_db) && std::isfinite(current_.mix) &&
               std::isfinite(current_.output) && std::isfinite(attack_coeff_) &&
               std::isfinite(release_coeff_);
    }

    bool has_subnormal_state() const noexcept {
        const float values[] = {envelope_, current_.threshold_db, current_.ratio,
                                current_.knee_db, current_.makeup_db,
                                current_.mix, current_.output, attack_coeff_, release_coeff_};
        for (float value : values)
            if (std::fpclassify(value) == FP_SUBNORMAL) return true;
        return false;
    }

    // Interleaved PCM16 stereo, 48 kHz. Exact in-place operation is supported;
    // partial overlap is not. Bypass preserves every input bit using memmove.
    void process(const int16_t* input, int16_t* output, std::size_t frames) noexcept {
        if (frames == 0) return;
        if (input == nullptr || output == nullptr) return;
        if (bypass_) {
            if (input != output) std::memmove(output, input, frames * 2 * sizeof(int16_t));
            return;
        }

        for (std::size_t frame = 0; frame < frames; ++frame) {
            smooth_controls();
            const float left = static_cast<float>(input[2 * frame]) * (1.0f / 32768.0f);
            const float right = static_cast<float>(input[2 * frame + 1]) * (1.0f / 32768.0f);
            const float linked_peak = std::max(std::abs(left), std::abs(right));
            const float coeff = linked_peak > envelope_ ? attack_coeff_ : release_coeff_;
            envelope_ = clear_tiny(coeff * envelope_ + (1.0f - coeff) * linked_peak);

            const float level_db = 20.0f * std::log10(std::max(envelope_, 1.0e-9f));
            const float gain_db = compression_gain_db(level_db, current_.threshold_db,
                                                       current_.ratio, current_.knee_db) +
                                  current_.makeup_db;
            const float gain = std::exp2(gain_db * 0.1660964047443681f);
            const float wet_left = left * gain;
            const float wet_right = right * gain;
            const float mixed_left = current_.output * (left + current_.mix * (wet_left - left));
            const float mixed_right = current_.output * (right + current_.mix * (wet_right - right));
            output[2 * frame] = quantize(mixed_left);
            output[2 * frame + 1] = quantize(mixed_right);
        }
    }

    static float compression_gain_db(float level_db, float threshold_db,
                                    float ratio, float knee_db) noexcept {
        const float slope = 1.0f - 1.0f / ratio;
        const float over = level_db - threshold_db;
        if (knee_db <= 0.0f) return over > 0.0f ? -slope * over : 0.0f;
        const float half = 0.5f * knee_db;
        if (over <= -half) return 0.0f;
        if (over >= half) return -slope * over;
        const float distance = over + half;
        return -slope * distance * distance / (2.0f * knee_db);
    }

    static int16_t quantize(float value) noexcept {
        if (!std::isfinite(value)) return 0;
        value = std::max(-1.0f, std::min(32767.0f / 32768.0f, value));
        const float scaled = value * 32768.0f;
        const int32_t rounded = static_cast<int32_t>(scaled >= 0.0f ? scaled + 0.5f : scaled - 0.5f);
        return static_cast<int16_t>(std::max<int32_t>(-32768, std::min<int32_t>(32767, rounded)));
    }

private:
    Params target_{};
    Params current_{};
    float envelope_ = 0.0f;
    float attack_coeff_ = 0.0f;
    float release_coeff_ = 0.0f;
    bool bypass_ = false;

    static float coefficient(float milliseconds) noexcept {
        const float samples = milliseconds * (static_cast<float>(sample_rate) / 1000.0f);
        return std::exp(-1.0f / samples);
    }

    void snap_controls() noexcept {
        current_ = target_;
    }

    void smooth_controls() noexcept {
        constexpr float alpha = 0.00208116470f; // 10 ms at 48 kHz.
        current_.threshold_db = clear_tiny(current_.threshold_db + alpha * (target_.threshold_db - current_.threshold_db));
        current_.ratio = clear_tiny(current_.ratio + alpha * (target_.ratio - current_.ratio));
        current_.knee_db = clear_tiny(current_.knee_db + alpha * (target_.knee_db - current_.knee_db));
        current_.makeup_db = clear_tiny(current_.makeup_db + alpha * (target_.makeup_db - current_.makeup_db));
        current_.mix = clear_tiny(current_.mix + alpha * (target_.mix - current_.mix));
        current_.output = clear_tiny(current_.output + alpha * (target_.output - current_.output));
    }
};

} // namespace fx11
