#ifndef UTL01_SPK_QUEUE_H
#define UTL01_SPK_QUEUE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// The pinned UTL-01 full-speed profile allows 49 stereo PCM16 frames in an
// OUT service interval. Eleven packet slots match the existing SPK FIFO's
// (SPK_INTERVAL_MS + 1) capacity at SPK_INTERVAL_MS=10.
#define UTL01_SPK_QUEUE_SLOTS 11u
#define UTL01_SPK_QUEUE_PACKET_BYTES 196u

static inline int64_t utl01_spk_new_play_interval_us(uint32_t configured_ms)
{
    return (int64_t)configured_ms * 1000LL;
}

// This helper only manages slot metadata. The component supplies the existing
// spk_buf storage, so the queue adds no audio payload allocation. Callers must
// serialize every operation with the component's existing portMUX; the
// producer is the USB RX ISR and the consumer is usb_spk_task.
typedef struct {
    uint8_t head_index;
    uint8_t tail_index;
    uint8_t count;
    uint8_t reserved;
    uint32_t high_water_packets;
    uint32_t full_events;
    uint32_t stale_packets;
    uint32_t invalid_packets;
    uint16_t lengths[UTL01_SPK_QUEUE_SLOTS];
    uint32_t generations[UTL01_SPK_QUEUE_SLOTS];
} utl01_spk_queue_t;

typedef struct {
    uint32_t queued_packets;
    uint32_t high_water_packets;
    uint32_t full_events;
    uint32_t stale_packets;
    uint32_t invalid_packets;
} utl01_spk_queue_stats_t;

static inline void utl01_spk_queue_increment(uint32_t *value)
{
    if (*value != UINT32_MAX) {
        ++*value;
    }
}

static inline uint32_t utl01_spk_queue_count(const utl01_spk_queue_t *queue)
{
    return queue->count;
}

static inline uint32_t utl01_spk_queue_free(const utl01_spk_queue_t *queue)
{
    return queue->count >= UTL01_SPK_QUEUE_SLOTS ? 0u : UTL01_SPK_QUEUE_SLOTS - queue->count;
}

static inline bool utl01_spk_queue_reserve(utl01_spk_queue_t *queue, uint8_t *slot_index)
{
    if (utl01_spk_queue_free(queue) == 0u) {
        utl01_spk_queue_increment(&queue->full_events);
        return false;
    }
    *slot_index = queue->head_index;
    return true;
}

static inline bool utl01_spk_queue_commit(utl01_spk_queue_t *queue,
                                          uint8_t slot_index,
                                          size_t bytes,
                                          size_t frame_bytes,
                                          uint32_t generation)
{
    if (bytes == 0u) {
        return false;
    }
    if (slot_index != queue->head_index || queue->count >= UTL01_SPK_QUEUE_SLOTS ||
        bytes > UTL01_SPK_QUEUE_PACKET_BYTES ||
        frame_bytes == 0u || (bytes % frame_bytes) != 0u) {
        utl01_spk_queue_increment(&queue->invalid_packets);
        return false;
    }
    queue->lengths[slot_index] = (uint16_t)bytes;
    queue->generations[slot_index] = generation;
    if (++queue->head_index == UTL01_SPK_QUEUE_SLOTS) {
        queue->head_index = 0u;
    }
    ++queue->count;
    if (queue->count > queue->high_water_packets) {
        queue->high_water_packets = queue->count;
    }
    return true;
}

static inline bool utl01_spk_queue_peek(const utl01_spk_queue_t *queue,
                                        uint8_t *slot_index,
                                        size_t *bytes,
                                        uint32_t *generation)
{
    if (queue->count == 0u) {
        return false;
    }
    const uint8_t index = queue->tail_index;
    *slot_index = index;
    *bytes = queue->lengths[index];
    *generation = queue->generations[index];
    return true;
}

// Release only after output_cb returns. Until then head-tail still includes
// this slot, preventing the ISR producer from reusing its payload storage.
static inline bool utl01_spk_queue_release(utl01_spk_queue_t *queue,
                                           uint8_t slot_index,
                                           bool stale_generation)
{
    if (queue->count == 0u || slot_index != queue->tail_index) {
        return false;
    }
    if (stale_generation) {
        utl01_spk_queue_increment(&queue->stale_packets);
    }
    if (++queue->tail_index == UTL01_SPK_QUEUE_SLOTS) {
        queue->tail_index = 0u;
    }
    --queue->count;
    return true;
}

static inline void utl01_spk_queue_note_full(utl01_spk_queue_t *queue)
{
    utl01_spk_queue_increment(&queue->full_events);
}

static inline void utl01_spk_queue_note_stale_read(utl01_spk_queue_t *queue)
{
    utl01_spk_queue_increment(&queue->stale_packets);
}

static inline void utl01_spk_queue_get_stats(const utl01_spk_queue_t *queue,
                                             utl01_spk_queue_stats_t *stats)
{
    stats->queued_packets = utl01_spk_queue_count(queue);
    stats->high_water_packets = queue->high_water_packets;
    stats->full_events = queue->full_events;
    stats->stale_packets = queue->stale_packets;
    stats->invalid_packets = queue->invalid_packets;
}

#endif
