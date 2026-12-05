#pragma once

#include <cstddef>
#include <cstdint>

namespace utl01 {

constexpr uint8_t kHidStatusReportId = 2;
constexpr uint8_t kHidStatusVersion = 1;
constexpr size_t kHidStatusPayloadBytes = 63;
constexpr size_t kHidStatusWireBytes = kHidStatusPayloadBytes + 1;
constexpr uint8_t kHidStatusPlaybackActive = 1u << 0;
constexpr uint8_t kHidStatusTrackerSynchronized = 1u << 1;
constexpr uint8_t kHidStatusSnapshotMatchesCurrent = 1u << 2;
constexpr uint8_t kHidStatusCallbackSeen = 1u << 3;
constexpr uint8_t kHidStatusCounterSaturated = 1u << 4;

struct HidPlaybackStatus {
    bool active = false;
    bool tracker_synchronized = false;
    bool snapshot_matches_current_generation = false;
    bool callback_seen = false;
    uint16_t report_sequence = 0;
    uint32_t current_generation = 0;
    uint32_t snapshot_generation = 0;
    uint32_t uptime_ms = 0;
    uint32_t last_callback_uptime_ms = 0;
    uint64_t indexed_frames = 0;
    uint64_t wraps = 0;
    uint32_t first_sequence = 0;
    uint32_t last_sequence = 0;
    uint64_t startup_prefill_exceeded_frames = 0;
    uint64_t invalid_codeword_frames = 0;
    uint64_t sequence_mismatch_frames = 0;
    uint64_t missing_frames = 0;
    uint64_t duplicated_frames = 0;
    uint64_t reordered_frames = 0;
    uint64_t callback_budget_overruns = 0;
    uint64_t invalid_bytes = 0;
};

inline void write_u16_le(uint8_t *destination, uint16_t value) noexcept {
    destination[0] = static_cast<uint8_t>(value);
    destination[1] = static_cast<uint8_t>(value >> 8);
}

inline void write_u32_le(uint8_t *destination, uint32_t value) noexcept {
    for (unsigned i = 0; i < 4; ++i)
        destination[i] = static_cast<uint8_t>(value >> (8u * i));
}

inline uint32_t narrow_u32(uint64_t value, bool &saturated) noexcept {
    if (value > UINT32_MAX) {
        saturated = true;
        return UINT32_MAX;
    }
    return static_cast<uint32_t>(value);
}

inline uint16_t narrow_u16(uint64_t value, bool &saturated) noexcept {
    if (value > UINT16_MAX) {
        saturated = true;
        return UINT16_MAX;
    }
    return static_cast<uint16_t>(value);
}

inline uint8_t narrow_u8(uint64_t value, bool &saturated) noexcept {
    if (value > UINT8_MAX) {
        saturated = true;
        return UINT8_MAX;
    }
    return static_cast<uint8_t>(value);
}

// Payload bytes only: TinyUSB prepends report ID 2 to the HID wire report.
inline void encode_hid_playback_status(const HidPlaybackStatus &status,
                                      uint8_t *destination) noexcept {
    bool saturated = false;
    destination[0] = kHidStatusVersion;
    destination[1] = static_cast<uint8_t>(
        (status.active ? kHidStatusPlaybackActive : 0u) |
        (status.tracker_synchronized ? kHidStatusTrackerSynchronized : 0u) |
        (status.snapshot_matches_current_generation ? kHidStatusSnapshotMatchesCurrent : 0u) |
        (status.callback_seen ? kHidStatusCallbackSeen : 0u));
    write_u16_le(destination + 2, status.report_sequence);
    write_u32_le(destination + 4, status.current_generation);
    write_u32_le(destination + 8, status.snapshot_generation);
    write_u32_le(destination + 12, status.uptime_ms);
    write_u32_le(destination + 16, status.last_callback_uptime_ms);
    write_u32_le(destination + 20, narrow_u32(status.indexed_frames, saturated));
    write_u32_le(destination + 24, narrow_u32(status.wraps, saturated));
    write_u32_le(destination + 28, status.first_sequence);
    write_u32_le(destination + 32, status.last_sequence);
    write_u32_le(destination + 36,
                  narrow_u32(status.startup_prefill_exceeded_frames, saturated));
    write_u32_le(destination + 40, narrow_u32(status.invalid_codeword_frames, saturated));
    write_u32_le(destination + 44, narrow_u32(status.sequence_mismatch_frames, saturated));
    write_u32_le(destination + 48, narrow_u32(status.missing_frames, saturated));
    write_u32_le(destination + 52, narrow_u32(status.duplicated_frames, saturated));
    write_u32_le(destination + 56, narrow_u32(status.reordered_frames, saturated));
    write_u16_le(destination + 60,
                  narrow_u16(status.callback_budget_overruns, saturated));
    destination[62] = narrow_u8(status.invalid_bytes, saturated);
    if (saturated) destination[1] |= kHidStatusCounterSaturated;
}

} // namespace utl01
