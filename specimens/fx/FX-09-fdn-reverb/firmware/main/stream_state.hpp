// Original specimen-local adapter. All State calls require the caller's short
// critical section. Engine state is owned exclusively by the capture task.
#pragma once
#include <array>
#include <cstddef>
#include <cstdint>

namespace fx_transport {
constexpr size_t capacity_frames = 2048;
constexpr size_t frame_bytes = 4;
struct Frame { int16_t l, r; };
static_assert(sizeof(Frame) == 4, "A queue item is one complete stereo frame");

inline int16_t decode(const uint8_t *p) {
    const uint32_t u = uint32_t(p[0]) | (uint32_t(p[1]) << 8);
    return int16_t(u < 32768 ? int32_t(u) : int32_t(u) - 65536);
}
inline int16_t scale_pcm(int16_t x, uint32_t gain_q15) {
    // Gain is bounded to [0,32768]. Signed division has defined C++ semantics.
    const int32_t v = int32_t(x) * int32_t(gain_q15);
    return int16_t(v >= 0 ? (v + 16384) / 32768 : -((-v + 16384) / 32768));
}
struct GainRamp {
    int32_t current = 32768, goal = 32768;
    unsigned remaining = 0;
    void target(uint32_t value) {
        const auto bounded = int32_t(value > 32768 ? 32768 : value);
        if (bounded != goal) { goal = bounded; remaining = 480; }
    }
    uint32_t next() {
        if (remaining) {
            current += (goal - current) / int32_t(remaining);
            --remaining;
        }
        return uint32_t(current);
    }
};
struct State {
    std::array<Frame, capacity_frames> frames{};
    size_t read = 0, write = 0, count = 0;
    uint32_t epoch = 1;
    uint32_t playback_frames = 0, capture_frames = 0, dropped_frames = 0;
    uint32_t underflow_frames = 0, invalid_bytes = 0, resets = 0;
    uint32_t gain_q15 = 32768, max_callback_us = 0, deadline_misses = 0;
    uint16_t high_water = 0;
    uint8_t preset = 0;
    bool bypass = false, muted = false, mounted = false, suspended = false;
    bool input_active = false, output_active = false, primed = false;
    bool ready() const { return mounted && !suspended && input_active && output_active; }
    void clear() { read = write = count = 0; primed = false; }
    void invalidate() { clear(); ++epoch; ++resets; }
    void mount(bool value) {
        mounted = value; suspended = false;
        input_active = output_active = false;
        invalidate();
    }
    void suspend(bool value) { suspended = value; invalidate(); }
    void interface_change(unsigned itf, unsigned alt) {
        if (itf == 1) output_active = alt == 1;
        else if (itf == 2) input_active = alt == 1;
        else return;
        invalidate();
    }
    void command(uint8_t command, uint8_t value) {
        if (command == 1 && value < 3) { preset = value; invalidate(); }
        else if (command == 2 && value <= 1) { bypass = value != 0; invalidate(); }
        else if (command == 3) invalidate();
    }
    void push(const uint8_t *data, size_t bytes) {
        invalid_bytes += uint32_t(bytes % frame_bytes);
        if (!ready()) return;
        const size_t requested = bytes / frame_bytes;
        const size_t available = capacity_frames - count;
        const size_t take = requested < available ? requested : available;
        for (size_t i = 0; i < take; ++i) {
            frames[write] = {decode(data + i * 4), decode(data + i * 4 + 2)};
            if (++write == capacity_frames) write = 0;
        }
        count += take;
        playback_frames += uint32_t(requested);
        dropped_frames += uint32_t(requested - take);
        if (count > high_water) high_water = uint16_t(count);
    }
    size_t pop(int16_t *dest, size_t requested) {
        const size_t take = requested < count ? requested : count;
        for (size_t i = 0; i < take; ++i) {
            dest[2*i] = frames[read].l; dest[2*i+1] = frames[read].r;
            if (++read == capacity_frames) read = 0;
        }
        count -= take;
        return take;
    }
};
} // namespace fx_transport
