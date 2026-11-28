#pragma once

#include <stdbool.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdint.h>

#define TRN01_CHANNELS 2u
#define TRN01_FRAME_BYTES 4u
#define TRN01_GAIN_UNITY_Q16 65536u

typedef enum {
    TRN01_ROUTE_IDENTITY = 0,
    TRN01_ROUTE_SWAP = 1,
    TRN01_ROUTE_LEFT_TO_BOTH = 2,
    TRN01_ROUTE_RIGHT_TO_BOTH = 3,
    TRN01_ROUTE_MONO_SUM = 4,
    TRN01_ROUTE_COUNT
} trn01_route_t;

typedef struct {
    uint8_t *pcm_storage;
    uint32_t *epoch_storage;
    uint32_t capacity_frames;
    _Atomic uint32_t head;
    _Atomic uint32_t tail;
} trn01_frame_ring_t;

bool trn01_frame_ring_init(trn01_frame_ring_t *ring, uint8_t *pcm_storage,
                           uint32_t *epoch_storage, uint32_t capacity_frames);
size_t trn01_aligned_bytes(size_t byte_count, size_t *remainder_bytes);
uint32_t trn01_frame_ring_used(const trn01_frame_ring_t *ring);
uint32_t trn01_frame_ring_write(trn01_frame_ring_t *ring, const uint8_t *pcm,
                                uint32_t frames, uint32_t epoch);
uint32_t trn01_frame_ring_read(trn01_frame_ring_t *ring, uint8_t *pcm,
                               uint32_t frames, uint32_t epoch,
                               uint32_t *stale_frames);
/* Consumer-context only: do not call while a consumer or USB lifecycle callback can race it. */
void trn01_frame_ring_discard_all(trn01_frame_ring_t *ring);

uint32_t trn01_gain_level_to_q16(uint8_t level);
int16_t trn01_gain_sample(int16_t sample, uint32_t gain_q16);
void trn01_process_stereo(uint8_t *pcm, uint32_t frames, trn01_route_t route,
                          uint32_t gain_q16, bool muted);

typedef enum {
    TRN01_STREAM_PLAYBACK = 0,
    TRN01_STREAM_CAPTURE = 1
} trn01_stream_direction_t;

typedef struct {
    bool mounted;
    bool suspended;
    bool playback_active;
    bool capture_active;
    uint32_t generation;
} trn01_lifecycle_t;

void trn01_lifecycle_init(trn01_lifecycle_t *lifecycle);
void trn01_lifecycle_mount(trn01_lifecycle_t *lifecycle);
void trn01_lifecycle_unmount(trn01_lifecycle_t *lifecycle);
void trn01_lifecycle_suspend(trn01_lifecycle_t *lifecycle);
void trn01_lifecycle_resume(trn01_lifecycle_t *lifecycle);
void trn01_lifecycle_set_stream(trn01_lifecycle_t *lifecycle,
                                trn01_stream_direction_t direction, bool active);
void trn01_lifecycle_discontinuity(trn01_lifecycle_t *lifecycle);
