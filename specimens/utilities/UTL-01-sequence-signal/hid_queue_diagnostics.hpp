#pragma once

#include <cstddef>
#include <cstdint>

namespace utl01 {

constexpr uint8_t kHidQueueDiagnosticsReportId = 3;
constexpr uint8_t kHidQueueDiagnosticsVersion = 1;
constexpr size_t kHidQueueDiagnosticsPayloadBytes = 63;
constexpr size_t kHidQueueDiagnosticsWireBytes = kHidQueueDiagnosticsPayloadBytes + 1;

constexpr uint8_t kQueueDiagFlagAvailable = 1u << 0;
constexpr uint8_t kQueueDiagFlagFirstDiscontinuity = 1u << 1;
constexpr uint8_t kQueueDiagFlagFifoObservationAvailable = 1u << 2;
constexpr uint8_t kQueueDiagFlagCounterSaturated = 1u << 3;

struct HidQueueDiagnostics {
    uint8_t flags = 0;
    uint8_t queued_packets = 0;
    uint8_t queue_high_water_packets = 0;
    uint32_t full_events = 0;
    uint32_t stale_packets = 0;
    uint32_t invalid_packets = 0;
    uint32_t fifo_overflow_observations = 0;
    uint16_t fifo_high_water_bytes = 0;
    uint16_t fifo_capacity_bytes = 0;
    uint32_t enqueued_packets = 0;
    uint32_t dequeued_packets = 0;
    uint32_t enqueued_bytes = 0;
    uint32_t dequeued_bytes = 0;
    uint32_t playback_callback_count = 0;
    uint32_t playback_callback_bytes = 0;
    uint32_t first_discontinuity_callback = 0;
    uint32_t first_discontinuity_expected = 0;
    uint32_t first_discontinuity_received = 0;
    uint16_t first_discontinuity_frame_offset = 0;
    uint8_t last_callback_byte_length = 0;
};

inline void store_u16_le(uint8_t *out, size_t offset, uint16_t value) noexcept {
    out[offset] = static_cast<uint8_t>(value);
    out[offset + 1] = static_cast<uint8_t>(value >> 8);
}

inline void store_u32_le(uint8_t *out, size_t offset, uint32_t value) noexcept {
    out[offset] = static_cast<uint8_t>(value);
    out[offset + 1] = static_cast<uint8_t>(value >> 8);
    out[offset + 2] = static_cast<uint8_t>(value >> 16);
    out[offset + 3] = static_cast<uint8_t>(value >> 24);
}

inline void encode_hid_queue_diagnostics(
    const HidQueueDiagnostics &status,
    uint8_t (&buffer)[kHidQueueDiagnosticsPayloadBytes]) noexcept {
    for (size_t i = 0; i < kHidQueueDiagnosticsPayloadBytes; ++i) buffer[i] = 0;
    buffer[0] = kHidQueueDiagnosticsVersion;
    buffer[1] = status.flags;
    buffer[2] = status.queued_packets;
    buffer[3] = status.queue_high_water_packets;
    store_u32_le(buffer, 4, status.full_events);
    store_u32_le(buffer, 8, status.stale_packets);
    store_u32_le(buffer, 12, status.invalid_packets);
    store_u32_le(buffer, 16, status.fifo_overflow_observations);
    store_u16_le(buffer, 20, status.fifo_high_water_bytes);
    store_u16_le(buffer, 22, status.fifo_capacity_bytes);
    store_u32_le(buffer, 24, status.enqueued_packets);
    store_u32_le(buffer, 28, status.dequeued_packets);
    store_u32_le(buffer, 32, status.enqueued_bytes);
    store_u32_le(buffer, 36, status.dequeued_bytes);
    store_u32_le(buffer, 40, status.playback_callback_count);
    store_u32_le(buffer, 44, status.playback_callback_bytes);
    store_u32_le(buffer, 48, status.first_discontinuity_callback);
    store_u32_le(buffer, 52, status.first_discontinuity_expected);
    store_u32_le(buffer, 56, status.first_discontinuity_received);
    store_u16_le(buffer, 60, status.first_discontinuity_frame_offset);
    buffer[62] = status.last_callback_byte_length;
}

} // namespace utl01
