#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdatomic.h>

typedef struct {
    _Atomic uint32_t write_pos;
    _Atomic uint32_t read_pos;
    uint8_t *pcm;
    uint32_t *generation;
    uint32_t capacity_frames;
    uint8_t frame_bytes;
} top01_frame_ring_t;

typedef struct {
    _Atomic uint32_t generation;
    _Atomic bool mounted;
    _Atomic bool suspended;
    _Atomic bool playback_active;
    _Atomic bool capture_active;
} top01_lifecycle_t;

typedef struct {
    uint32_t read_frames;
    uint32_t underflow_frames;
    uint32_t stale_frames;
} top01_read_result_t;

bool top01_frame_ring_init(top01_frame_ring_t *ring, uint8_t *pcm,
                           uint32_t *generations, uint32_t capacity_frames,
                           uint8_t frame_bytes);
uint32_t top01_frame_ring_write(top01_frame_ring_t *ring, const uint8_t *src,
                                uint32_t frames, uint32_t generation);
top01_read_result_t top01_frame_ring_read(top01_frame_ring_t *ring, uint8_t *dst,
                                          uint32_t frames, uint32_t generation);
uint32_t top01_frame_ring_used(const top01_frame_ring_t *ring);

void top01_lifecycle_init(top01_lifecycle_t *state);
void top01_lifecycle_bus(top01_lifecycle_t *state, bool mounted, bool suspended);
void top01_lifecycle_stream(top01_lifecycle_t *state, bool playback, bool active);
uint32_t top01_lifecycle_generation(const top01_lifecycle_t *state);
bool top01_lifecycle_capture_ready(const top01_lifecycle_t *state);

/* TOP-01 sequence protocol: unsigned 16-bit halves in low-amplitude PCM24 slots. */
void top01_sequence_frame(uint32_t frame_index, uint8_t *dst, uint8_t slot_bytes);

int32_t top01_pcm24_read(const uint8_t *sample);
void top01_pcm24_write(uint8_t *sample, int32_t value);
int32_t top01_pcm24_slot_read(const uint8_t *slot, uint8_t slot_bytes);
void top01_pcm24_slot_write(uint8_t *slot, uint8_t slot_bytes, int32_t value);

