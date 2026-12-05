#ifndef UTL01_SPK_QUEUE_DIAG_H
#define UTL01_SPK_QUEUE_DIAG_H

#include <stdbool.h>
#include <stdint.h>

// Diagnostic-only counters for the isolated speaker-playback-queue-diag
// profile. Callers serialize access with the UAC component's existing mux.
typedef struct {
    uint32_t fifo_overflow_observations;
    uint32_t fifo_high_water_bytes;
    uint32_t fifo_capacity_bytes;
    uint32_t enqueued_packets;
    uint32_t dequeued_packets;
    uint32_t enqueued_bytes;
    uint32_t dequeued_bytes;
} utl01_spk_queue_diag_t;

static inline void utl01_spk_queue_diag_increment(uint32_t *value, uint32_t amount)
{
    if (UINT32_MAX - *value < amount) {
        *value = UINT32_MAX;
    } else {
        *value += amount;
    }
}

static inline void utl01_spk_queue_diag_observe_fifo(utl01_spk_queue_diag_t *diag,
                                                     uint32_t available_bytes,
                                                     uint32_t capacity_bytes,
                                                     bool overflowed)
{
    if (overflowed) {
        utl01_spk_queue_diag_increment(&diag->fifo_overflow_observations, 1u);
    }
    if (available_bytes > diag->fifo_high_water_bytes) {
        diag->fifo_high_water_bytes = available_bytes;
    }
    if (capacity_bytes > diag->fifo_capacity_bytes) {
        diag->fifo_capacity_bytes = capacity_bytes;
    }
}

static inline void utl01_spk_queue_diag_note_enqueue(utl01_spk_queue_diag_t *diag,
                                                     uint32_t bytes)
{
    utl01_spk_queue_diag_increment(&diag->enqueued_packets, 1u);
    utl01_spk_queue_diag_increment(&diag->enqueued_bytes, bytes);
}

static inline void utl01_spk_queue_diag_note_dequeue(utl01_spk_queue_diag_t *diag,
                                                     uint32_t bytes)
{
    utl01_spk_queue_diag_increment(&diag->dequeued_packets, 1u);
    utl01_spk_queue_diag_increment(&diag->dequeued_bytes, bytes);
}

#endif
