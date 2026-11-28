#include "trn01_audio_core.h"

#include <limits.h>
#include <math.h>
#include <string.h>

static void advance_generation(trn01_lifecycle_t *lifecycle)
{
    lifecycle->generation++;
}

bool trn01_frame_ring_init(trn01_frame_ring_t *ring, uint8_t *pcm_storage,
                           uint32_t *epoch_storage, uint32_t capacity_frames)
{
    if (ring == NULL || pcm_storage == NULL || epoch_storage == NULL ||
        capacity_frames == 0 || capacity_frames > INT32_MAX ||
        (capacity_frames & (capacity_frames - 1u)) != 0) {
        return false;
    }

    ring->pcm_storage = pcm_storage;
    ring->epoch_storage = epoch_storage;
    ring->capacity_frames = capacity_frames;
    atomic_init(&ring->head, 0);
    atomic_init(&ring->tail, 0);
    return true;
}

size_t trn01_aligned_bytes(size_t byte_count, size_t *remainder_bytes)
{
    const size_t remainder = byte_count % TRN01_FRAME_BYTES;
    if (remainder_bytes != NULL) {
        *remainder_bytes = remainder;
    }
    return byte_count - remainder;
}

uint32_t trn01_frame_ring_used(const trn01_frame_ring_t *ring)
{
    if (ring == NULL || ring->capacity_frames == 0) {
        return 0;
    }
    const uint32_t tail = atomic_load_explicit(&ring->tail, memory_order_acquire);
    const uint32_t head = atomic_load_explicit(&ring->head, memory_order_acquire);
    const uint32_t used = head - tail;
    return used > ring->capacity_frames ? ring->capacity_frames : used;
}

uint32_t trn01_frame_ring_write(trn01_frame_ring_t *ring, const uint8_t *pcm,
                                uint32_t frames, uint32_t epoch)
{
    if (ring == NULL || ring->capacity_frames == 0 || (frames != 0 && pcm == NULL)) {
        return 0;
    }

    const uint32_t head = atomic_load_explicit(&ring->head, memory_order_relaxed);
    const uint32_t tail = atomic_load_explicit(&ring->tail, memory_order_acquire);
    const uint32_t used = head - tail;
    if (used > ring->capacity_frames) {
        return 0;
    }

    uint32_t admitted = ring->capacity_frames - used;
    if (admitted > frames) {
        admitted = frames;
    }

    for (uint32_t i = 0; i < admitted; ++i) {
        const uint32_t slot = (head + i) & (ring->capacity_frames - 1u);
        memcpy(&ring->pcm_storage[slot * TRN01_FRAME_BYTES],
               &pcm[i * TRN01_FRAME_BYTES], TRN01_FRAME_BYTES);
        ring->epoch_storage[slot] = epoch;
    }

    atomic_store_explicit(&ring->head, head + admitted, memory_order_release);
    return admitted;
}

uint32_t trn01_frame_ring_read(trn01_frame_ring_t *ring, uint8_t *pcm,
                               uint32_t frames, uint32_t epoch,
                               uint32_t *stale_frames)
{
    if (stale_frames != NULL) {
        *stale_frames = 0;
    }
    if (ring == NULL || ring->capacity_frames == 0 || (frames != 0 && pcm == NULL)) {
        return 0;
    }

    const uint32_t tail = atomic_load_explicit(&ring->tail, memory_order_relaxed);
    const uint32_t head = atomic_load_explicit(&ring->head, memory_order_acquire);
    uint32_t cursor = tail;
    uint32_t copied = 0;
    uint32_t stale = 0;

    while (cursor != head && copied < frames) {
        const uint32_t slot = cursor & (ring->capacity_frames - 1u);
        if (ring->epoch_storage[slot] == epoch) {
            memcpy(&pcm[copied * TRN01_FRAME_BYTES],
                   &ring->pcm_storage[slot * TRN01_FRAME_BYTES], TRN01_FRAME_BYTES);
            copied++;
        } else {
            stale++;
        }
        cursor++;
    }

    atomic_store_explicit(&ring->tail, cursor, memory_order_release);
    if (stale_frames != NULL) {
        *stale_frames = stale;
    }
    return copied;
}

void trn01_frame_ring_discard_all(trn01_frame_ring_t *ring)
{
    if (ring == NULL || ring->capacity_frames == 0) {
        return;
    }
    const uint32_t head = atomic_load_explicit(&ring->head, memory_order_acquire);
    atomic_store_explicit(&ring->tail, head, memory_order_release);
}

uint32_t trn01_gain_level_to_q16(uint8_t level)
{
    if (level >= 100) {
        return TRN01_GAIN_UNITY_Q16;
    }
    const double db = -50.0 + ((double)level * 0.5);
    return (uint32_t)llround((double)TRN01_GAIN_UNITY_Q16 * pow(10.0, db / 20.0));
}

int16_t trn01_gain_sample(int16_t sample, uint32_t gain_q16)
{
    if (gain_q16 == TRN01_GAIN_UNITY_Q16) {
        return sample;
    }

    const int64_t product = (int64_t)sample * (int64_t)gain_q16;
    const int64_t magnitude = product < 0 ? -product : product;
    int64_t scaled = (magnitude + (INT64_C(1) << 15)) >> 16;
    if (product < 0) {
        scaled = -scaled;
    }
    if (scaled > INT16_MAX) {
        scaled = INT16_MAX;
    } else if (scaled < INT16_MIN) {
        scaled = INT16_MIN;
    }
    return (int16_t)scaled;
}

static int16_t read_sample(const uint8_t *pcm, uint32_t sample_index)
{
    int16_t sample;
    memcpy(&sample, &pcm[sample_index * sizeof(sample)], sizeof(sample));
    return sample;
}

static void write_sample(uint8_t *pcm, uint32_t sample_index, int16_t sample)
{
    memcpy(&pcm[sample_index * sizeof(sample)], &sample, sizeof(sample));
}

void trn01_process_stereo(uint8_t *pcm, uint32_t frames, trn01_route_t route,
                          uint32_t gain_q16, bool muted)
{
    if (pcm == NULL || frames == 0) {
        return;
    }
    if (route < TRN01_ROUTE_IDENTITY || route >= TRN01_ROUTE_COUNT) {
        route = TRN01_ROUTE_IDENTITY;
    }
    if (muted) {
        memset(pcm, 0, (size_t)frames * TRN01_FRAME_BYTES);
        return;
    }
    if (route == TRN01_ROUTE_IDENTITY && gain_q16 == TRN01_GAIN_UNITY_Q16) {
        return;
    }

    for (uint32_t frame = 0; frame < frames; ++frame) {
        int16_t left = read_sample(pcm, frame * TRN01_CHANNELS);
        int16_t right = read_sample(pcm, frame * TRN01_CHANNELS + 1);
        switch (route) {
        case TRN01_ROUTE_SWAP: {
            const int16_t temp = left;
            left = right;
            right = temp;
            break;
        }
        case TRN01_ROUTE_LEFT_TO_BOTH:
            right = left;
            break;
        case TRN01_ROUTE_RIGHT_TO_BOTH:
            left = right;
            break;
        case TRN01_ROUTE_MONO_SUM: {
            const int32_t average = ((int32_t)left + (int32_t)right) / 2;
            left = (int16_t)average;
            right = (int16_t)average;
            break;
        }
        case TRN01_ROUTE_IDENTITY:
        default:
            break;
        }
        write_sample(pcm, frame * TRN01_CHANNELS, trn01_gain_sample(left, gain_q16));
        write_sample(pcm, frame * TRN01_CHANNELS + 1, trn01_gain_sample(right, gain_q16));
    }
}

void trn01_lifecycle_init(trn01_lifecycle_t *lifecycle)
{
    if (lifecycle != NULL) {
        memset(lifecycle, 0, sizeof(*lifecycle));
    }
}

void trn01_lifecycle_mount(trn01_lifecycle_t *lifecycle)
{
    if (lifecycle == NULL) {
        return;
    }
    if (!lifecycle->mounted || lifecycle->suspended || lifecycle->playback_active || lifecycle->capture_active) {
        lifecycle->mounted = true;
        lifecycle->suspended = false;
        lifecycle->playback_active = false;
        lifecycle->capture_active = false;
        advance_generation(lifecycle);
    }
}

void trn01_lifecycle_unmount(trn01_lifecycle_t *lifecycle)
{
    if (lifecycle == NULL) {
        return;
    }
    lifecycle->mounted = false;
    lifecycle->suspended = false;
    lifecycle->playback_active = false;
    lifecycle->capture_active = false;
    advance_generation(lifecycle);
}

void trn01_lifecycle_suspend(trn01_lifecycle_t *lifecycle)
{
    if (lifecycle == NULL || !lifecycle->mounted || lifecycle->suspended) {
        return;
    }
    lifecycle->suspended = true;
    lifecycle->playback_active = false;
    lifecycle->capture_active = false;
    advance_generation(lifecycle);
}

void trn01_lifecycle_resume(trn01_lifecycle_t *lifecycle)
{
    if (lifecycle == NULL || !lifecycle->mounted || !lifecycle->suspended) {
        return;
    }
    lifecycle->suspended = false;
    lifecycle->playback_active = false;
    lifecycle->capture_active = false;
    advance_generation(lifecycle);
}

void trn01_lifecycle_set_stream(trn01_lifecycle_t *lifecycle,
                                trn01_stream_direction_t direction, bool active)
{
    if (lifecycle == NULL || !lifecycle->mounted || lifecycle->suspended) {
        return;
    }
    bool *state = direction == TRN01_STREAM_PLAYBACK ? &lifecycle->playback_active :
                  direction == TRN01_STREAM_CAPTURE ? &lifecycle->capture_active : NULL;
    if (state != NULL && *state != active) {
        *state = active;
        advance_generation(lifecycle);
    }
}

void trn01_lifecycle_discontinuity(trn01_lifecycle_t *lifecycle)
{
    if (lifecycle != NULL) {
        advance_generation(lifecycle);
    }
}
