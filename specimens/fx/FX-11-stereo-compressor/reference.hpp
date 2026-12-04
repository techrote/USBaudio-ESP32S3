// SPDX-License-Identifier: MIT
// Independent double-precision sample reference for FX-11 tests.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace fx11_reference {

struct Params {
    double threshold_db = -18.0;
    double ratio = 4.0;
    double knee_db = 6.0;
    double attack_ms = 10.0;
    double release_ms = 180.0;
    double makeup_db = 3.0;
    double mix = 0.85;
    double output = 0.70;
};

inline int16_t pcm_round(double x) {
    if (!std::isfinite(x)) return 0;
    const double clipped = std::max(-1.0, std::min(32767.0 / 32768.0, x));
    const double scaled = clipped * 32768.0;
    const int32_t value = static_cast<int32_t>(scaled >= 0.0 ? std::floor(scaled + 0.5)
                                                              : std::ceil(scaled - 0.5));
    return static_cast<int16_t>(std::max<int32_t>(-32768, std::min<int32_t>(32767, value)));
}

class Renderer {
public:
    explicit Renderer(const Params& p = Params{}) : p_(p) {
        attack_memory_ = std::exp(-1000.0 / (p_.attack_ms * 48000.0));
        release_memory_ = std::exp(-1000.0 / (p_.release_ms * 48000.0));
    }

    void process(const int16_t* in, int16_t* out, std::size_t frames) {
        for (std::size_t i = 0; i < frames; ++i) {
            const double l = static_cast<double>(in[2*i]) / 32768.0;
            const double r = static_cast<double>(in[2*i+1]) / 32768.0;
            const double peak = std::max(std::abs(l), std::abs(r));
            const double memory = peak > envelope_ ? attack_memory_ : release_memory_;
            envelope_ = memory * envelope_ + (1.0 - memory) * peak;

            // Power-domain form is intentionally different from production's
            // 20*log10(amplitude) path, while remaining algebraically equivalent.
            const double power_floor = 1.0e-18;
            const double level = 10.0 * std::log10(std::max(power_floor, envelope_ * envelope_));
            const double over = level - p_.threshold_db;
            const double slope = (p_.ratio - 1.0) / p_.ratio;
            double reduction = 0.0;
            if (p_.knee_db == 0.0) {
                reduction = over > 0.0 ? slope * over : 0.0;
            } else if (over >= 0.5 * p_.knee_db) {
                reduction = slope * over;
            } else if (over > -0.5 * p_.knee_db) {
                const double d = over + 0.5 * p_.knee_db;
                reduction = slope * d * d / (2.0 * p_.knee_db);
            }
            const double gain = std::pow(10.0, (p_.makeup_db - reduction) / 20.0);
            out[2*i] = pcm_round(p_.output * (l + p_.mix * (l * gain - l)));
            out[2*i+1] = pcm_round(p_.output * (r + p_.mix * (r * gain - r)));
        }
    }

private:
    Params p_;
    double envelope_ = 0.0;
    double attack_memory_ = 0.0;
    double release_memory_ = 0.0;
};

} // namespace fx11_reference
