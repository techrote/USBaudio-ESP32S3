#include <cassert>
#include <cstdint>
#include <cstring>

#include "hid_queue_diagnostics.hpp"
#include "firmware/main/utl01_spk_queue_diag.h"

int main() {
    utl01_spk_queue_diag_t queue{};
    utl01_spk_queue_diag_observe_fifo(&queue, 100, 4096, true);
    utl01_spk_queue_diag_observe_fifo(&queue, 50, 2048, false);
    utl01_spk_queue_diag_note_enqueue(&queue, 196);
    utl01_spk_queue_diag_note_dequeue(&queue, 196);
    assert(queue.fifo_overflow_observations == 1);
    assert(queue.fifo_high_water_bytes == 100 && queue.fifo_capacity_bytes == 4096);
    assert(queue.enqueued_packets == 1 && queue.enqueued_bytes == 196);
    assert(queue.dequeued_packets == 1 && queue.dequeued_bytes == 196);
    queue.fifo_overflow_observations = UINT32_MAX;
    utl01_spk_queue_diag_observe_fifo(&queue, 0, 0, true);
    assert(queue.fifo_overflow_observations == UINT32_MAX);

    utl01::HidQueueDiagnostics status{};
    status.flags = utl01::kQueueDiagFlagAvailable |
                   utl01::kQueueDiagFlagFirstDiscontinuity |
                   utl01::kQueueDiagFlagFifoObservationAvailable;
    status.queued_packets = 4;
    status.queue_high_water_packets = 9;
    status.full_events = 2;
    status.stale_packets = 3;
    status.invalid_packets = 4;
    status.fifo_overflow_observations = 5;
    status.fifo_high_water_bytes = 1536;
    status.fifo_capacity_bytes = 4096;
    status.enqueued_packets = 100;
    status.dequeued_packets = 99;
    status.enqueued_bytes = 19200;
    status.dequeued_bytes = 19008;
    status.playback_callback_count = 100;
    status.playback_callback_bytes = 19200;
    status.first_discontinuity_callback = 50;
    status.first_discontinuity_expected = 1234;
    status.first_discontinuity_received = 1236;
    status.first_discontinuity_frame_offset = 7;
    status.last_callback_byte_length = 192;

    uint8_t payload[utl01::kHidQueueDiagnosticsPayloadBytes];
    std::memset(payload, 0xAA, sizeof(payload));
    utl01::encode_hid_queue_diagnostics(status, payload);
    assert(payload[0] == utl01::kHidQueueDiagnosticsVersion);
    assert(payload[1] == 0x07);
    assert(payload[2] == 4 && payload[3] == 9);
    assert(payload[4] == 2 && payload[5] == 0 && payload[6] == 0 && payload[7] == 0);
    assert(payload[16] == 5 && payload[20] == 0x00 && payload[21] == 0x06);
    assert(payload[22] == 0x00 && payload[23] == 0x10);
    assert(payload[44] == 0x00 && payload[45] == 0x4B);
    assert(payload[48] == 50 && payload[52] == 0xD2 && payload[56] == 0xD4);
    assert(payload[60] == 7 && payload[61] == 0 && payload[62] == 192);
    for (size_t i = 0; i < sizeof(payload); ++i) {
        if (i == 0 || i == 1 || i == 2 || i == 3 || i == 4 || i == 16 || i == 20 ||
            i == 21 || i == 22 || i == 23 || i == 44 || i == 45 || i == 48 || i == 52 ||
            i == 56 || i == 60 || i == 61 || i == 62) {
            continue;
        }
        // The serializer must also fully initialize every byte in the fixed report.
        assert(payload[i] != 0xAA);
    }
}
