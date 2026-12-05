#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace dsp0102 {

inline constexpr std::size_t kTaps = 64;
inline constexpr std::array<std::int16_t, kTaps> kFirQ15 = {{
    -23, 2, 29, 27, -14, -53, -35, 43, 96, 36, -103, -156, -12, 205, 222, -60,
    -359, -274, 211, 573, 282, -488, -860, -194, 987, 1275, -111, -2057, -2112,
    1271, 6864, 11172, 11172, 6864, 1271, -2112, -2057, -111, 1275, 987, -194,
    -860, -488, 282, 573, 211, -274, -359, -60, 222, 205, -12, -156, -103, 36,
    96, 43, -35, -53, -14, 27, 29, 2, -23
}};

constexpr std::int16_t saturate_pcm16(std::int64_t value) noexcept {
    return value > 32767 ? 32767 : (value < -32768 ? -32768 : static_cast<std::int16_t>(value));
}

constexpr std::int64_t round_shift_q15(std::int64_t value) noexcept {
    constexpr std::int64_t half = std::int64_t{1} << 14;
    return value >= 0 ? (value + half) >> 15 : -(((-value) + half) >> 15);
}

constexpr std::int64_t round_nearest_away(double value) noexcept {
    return value >= 0.0 ? static_cast<std::int64_t>(value + 0.5)
                        : -static_cast<std::int64_t>(-value + 0.5);
}

class FirFixedQ15 {
public:
    std::int16_t process(std::int16_t input) noexcept {
        history_[head_] = input;
        std::int64_t acc = 0;
        std::size_t sample = head_;
        for (std::size_t tap = 0; tap < kTaps; ++tap) {
            acc += static_cast<std::int32_t>(history_[sample]) * kFirQ15[tap];
            sample = sample == 0 ? kTaps - 1 : sample - 1;
        }
        head_ = (head_ + 1) % kTaps;
        return saturate_pcm16(round_shift_q15(acc));
    }

    void process_block(const std::int16_t* input, std::int16_t* output, std::size_t count) noexcept {
        for (std::size_t i = 0; i < count; ++i) output[i] = process(input[i]);
    }

    void reset() noexcept {
        history_.fill(0);
        head_ = 0;
    }

private:
    std::array<std::int16_t, kTaps> history_{};
    std::size_t head_ = 0;
};

class FirFloat32 {
public:
    std::int16_t process(std::int16_t input) noexcept {
        history_[head_] = static_cast<float>(input) * kPcmScale;
        float acc = 0.0F;
        std::size_t sample = head_;
        for (std::size_t tap = 0; tap < kTaps; ++tap) {
            const float coefficient = static_cast<float>(kFirQ15[tap]) * kPcmScale;
            acc += history_[sample] * coefficient;
            sample = sample == 0 ? kTaps - 1 : sample - 1;
        }
        head_ = (head_ + 1) % kTaps;
        const float scaled = acc * 32768.0F;
        const std::int64_t rounded = scaled >= 0.0F
            ? static_cast<std::int64_t>(scaled + 0.5F)
            : -static_cast<std::int64_t>(-scaled + 0.5F);
        return saturate_pcm16(rounded);
    }

    void process_block(const std::int16_t* input, std::int16_t* output, std::size_t count) noexcept {
        for (std::size_t i = 0; i < count; ++i) output[i] = process(input[i]);
    }

    void reset() noexcept {
        history_.fill(0.0F);
        head_ = 0;
    }

private:
    static constexpr float kPcmScale = 1.0F / 32768.0F;
    std::array<float, kTaps> history_{};
    std::size_t head_ = 0;
};

class FirDoubleReference {
public:
    std::int16_t process(std::int16_t input) noexcept {
        history_[head_] = static_cast<double>(input) / 32768.0;
        double acc = 0.0;
        std::size_t sample = head_;
        for (std::size_t tap = 0; tap < kTaps; ++tap) {
            const double coefficient = static_cast<double>(kFirQ15[tap]) / 32768.0;
            acc += history_[sample] * coefficient;
            sample = sample == 0 ? kTaps - 1 : sample - 1;
        }
        head_ = (head_ + 1) % kTaps;
        return saturate_pcm16(round_nearest_away(acc * 32768.0));
    }

    void process_block(const std::int16_t* input, std::int16_t* output, std::size_t count) noexcept {
        for (std::size_t i = 0; i < count; ++i) output[i] = process(input[i]);
    }

    void reset() noexcept {
        history_.fill(0.0);
        head_ = 0;
    }

private:
    std::array<double, kTaps> history_{};
    std::size_t head_ = 0;
};

}  // namespace dsp0102
