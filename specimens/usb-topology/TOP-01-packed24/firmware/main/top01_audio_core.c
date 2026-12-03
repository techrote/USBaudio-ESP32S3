#include "top01_audio_core.h"

#include <string.h>

static bool is_power_of_two(uint32_t value)
{
    return value != 0 && (value & (value - 1u)) == 0;
}

bool top01_frame_ring_init(top01_frame_ring_t *ring, uint8_t *pcm,
                           uint32_t *generations, uint32_t capacity_frames,
                           uint8_t frame_bytes)
{
    if (ring == NULL || pcm == NULL || generations == NULL ||
        !is_power_of_two(capacity_frames) || frame_bytes == 0) {
        return false;
    }
    ring->pcm = pcm;
    ring->generation = generations;
    ring->capacity_frames = capacity_frames;
    ring->frame_bytes = frame_bytes;
    atomic_init(&ring->write_pos, 0);
    atomic_init(&ring->read_pos, 0);
    return true;
}

uint32_t top01_frame_ring_write(top01_frame_ring_t *ring, const uint8_t *src,
                                uint32_t frames, uint32_t generation)
{
    if (ring == NULL || src == NULL || ring->capacity_frames == 0) {
        return 0;
    }
    uint32_t write_pos = atomic_load_explicit(&ring->write_pos, memory_order_relaxed);
    const uint32_t read_pos = atomic_load_explicit(&ring->read_pos, memory_order_acquire);
    const uint32_t used = write_pos - read_pos;
    if (used >= ring->capacity_frames) {
        return 0;
    }
    uint32_t admitted = ring->capacity_frames - used;
    if (admitted > frames) {
        admitted = frames;
    }
    for (uint32_t i = 0; i < admitted; ++i) {
        const uint32_t slot = write_pos & (ring->capacity_frames - 1u);
        memcpy(ring->pcm + (size_t)slot * ring->frame_bytes,
               src + (size_t)i * ring->frame_bytes, ring->frame_bytes);
        ring->generation[slot] = generation;
        ++write_pos;
    }
    atomic_store_explicit(&ring->write_pos, write_pos, memory_order_release);
    return admitted;
}

top01_read_result_t top01_frame_ring_read(top01_frame_ring_t *ring, uint8_t *dst,
                                          uint32_t frames, uint32_t generation)
{
    top01_read_result_t result = {0};
    if (ring == NULL || dst == NULL || ring->capacity_frames == 0) {
        if (dst != NULL && ring != NULL && ring->frame_bytes != 0) {
            memset(dst, 0, (size_t)frames * ring->frame_bytes);
        }
        result.underflow_frames = frames;
        return result;
    }

    uint32_t read_pos = atomic_load_explicit(&ring->read_pos, memory_order_relaxed);
    const uint32_t write_pos = atomic_load_explicit(&ring->write_pos, memory_order_acquire);
    uint32_t remaining = write_pos - read_pos;
    if (remaining > ring->capacity_frames) {
        remaining = ring->capacity_frames;
    }
    uint32_t copied = 0;
    while (copied < frames && remaining > 0) {
        const uint32_t slot = read_pos & (ring->capacity_frames - 1u);
        if (ring->generation[slot] == generation) {
            memcpy(dst + (size_t)copied * ring->frame_bytes,
                   ring->pcm + (size_t)slot * ring->frame_bytes, ring->frame_bytes);
            ++copied;
        } else {
            ++result.stale_frames;
        }
        ++read_pos;
        --remaining;
    }
    atomic_store_explicit(&ring->read_pos, read_pos, memory_order_release);
    result.read_frames = copied;
    result.underflow_frames = frames - copied;
    if (copied < frames) {
        memset(dst + (size_t)copied * ring->frame_bytes, 0,
               (size_t)(frames - copied) * ring->frame_bytes);
    }
    return result;
}

uint32_t top01_frame_ring_used(const top01_frame_ring_t *ring)
{
    if (ring == NULL || ring->capacity_frames == 0) {
        return 0;
    }
    /* The consumer owns read_pos. Bracket write_pos with two reads of that
       counter so a moving consumer cannot make a stale write snapshot appear
       to underflow and falsely clamp the diagnostic to a full ring. */
    for (;;) {
        const uint32_t read_before = atomic_load_explicit(&ring->read_pos, memory_order_acquire);
        const uint32_t write_pos = atomic_load_explicit(&ring->write_pos, memory_order_acquire);
        const uint32_t read_after = atomic_load_explicit(&ring->read_pos, memory_order_acquire);
        if (read_before == read_after) {
            const uint32_t used = write_pos - read_after;
            return used > ring->capacity_frames ? ring->capacity_frames : used;
        }
    }
}

void top01_lifecycle_init(top01_lifecycle_t *state)
{
    atomic_init(&state->generation, 1);
    atomic_init(&state->mounted, false);
    atomic_init(&state->suspended, false);
    atomic_init(&state->playback_active, false);
    atomic_init(&state->capture_active, false);
}

static void bump_generation(top01_lifecycle_t *state)
{
    (void)atomic_fetch_add_explicit(&state->generation, 1u, memory_order_acq_rel);
}

void top01_lifecycle_bus(top01_lifecycle_t *state, bool mounted, bool suspended)
{
    if (state == NULL) {
        return;
    }
    const bool old_mounted = atomic_exchange_explicit(&state->mounted, mounted, memory_order_acq_rel);
    const bool old_suspended = atomic_exchange_explicit(&state->suspended,
                                                        mounted && suspended,
                                                        memory_order_acq_rel);
    if (old_mounted != mounted || old_suspended != (mounted && suspended)) {
        atomic_store_explicit(&state->playback_active, false, memory_order_release);
        atomic_store_explicit(&state->capture_active, false, memory_order_release);
        bump_generation(state);
    }
}

void top01_lifecycle_stream(top01_lifecycle_t *state, bool playback, bool active)
{
    if (state == NULL) {
        return;
    }
    const bool enabled = active &&
        atomic_load_explicit(&state->mounted, memory_order_acquire) &&
        !atomic_load_explicit(&state->suspended, memory_order_acquire);
    _Atomic bool *stream = playback ? &state->playback_active : &state->capture_active;
    const bool old = atomic_exchange_explicit(stream, enabled, memory_order_acq_rel);
    if (old != enabled) {
        bump_generation(state);
    }
}

uint32_t top01_lifecycle_generation(const top01_lifecycle_t *state)
{
    return state == NULL ? 0 : atomic_load_explicit(&state->generation, memory_order_acquire);
}

bool top01_lifecycle_capture_ready(const top01_lifecycle_t *state)
{
    return state != NULL &&
        atomic_load_explicit(&state->mounted, memory_order_acquire) &&
        !atomic_load_explicit(&state->suspended, memory_order_acquire) &&
        atomic_load_explicit(&state->capture_active, memory_order_acquire);
}

void top01_sequence_frame(uint32_t frame_index, uint8_t *dst, uint8_t slot_bytes)
{
    const uint16_t left = (uint16_t)frame_index;
    const uint16_t right = (uint16_t)((frame_index >> 16) ^ 0xA5A5u);
    if (slot_bytes == 3 || slot_bytes == 4) {
        const uint8_t pad = slot_bytes == 4 ? 1 : 0;
        uint8_t *left_slot = dst + pad;
        uint8_t *right_slot = dst + slot_bytes + pad;
        left_slot[0] = (uint8_t)(left & 0xffu);
        left_slot[1] = (uint8_t)(left >> 8);
        left_slot[2] = 0;
        right_slot[0] = (uint8_t)(right & 0xffu);
        right_slot[1] = (uint8_t)(right >> 8);
        right_slot[2] = 0;
        if (pad != 0) {
            dst[0] = 0;
            dst[slot_bytes] = 0;
        }
    }
}

int32_t top01_pcm24_read(const uint8_t *sample)
{
    uint32_t raw = (uint32_t)sample[0] | ((uint32_t)sample[1] << 8) |
                   ((uint32_t)sample[2] << 16);
    if ((raw & 0x00800000u) != 0) {
        raw |= 0xff000000u;
    }
    return (int32_t)raw;
}

void top01_pcm24_write(uint8_t *sample, int32_t value)
{
    if (value > 0x7fffff) {
        value = 0x7fffff;
    } else if (value < -0x800000) {
        value = -0x800000;
    }
    const uint32_t raw = (uint32_t)value & 0x00ffffffu;
    sample[0] = (uint8_t)raw;
    sample[1] = (uint8_t)(raw >> 8);
    sample[2] = (uint8_t)(raw >> 16);
}

int32_t top01_pcm24_slot_read(const uint8_t *slot, uint8_t slot_bytes)
{
    /* Type-I PCM is left-justified; a 24-in-32 subslot starts at byte 1. */
    if (slot_bytes == 3) {
        return top01_pcm24_read(slot);
    }
    if (slot_bytes == 4) {
        return top01_pcm24_read(slot + 1);
    }
    return 0;
}

void top01_pcm24_slot_write(uint8_t *slot, uint8_t slot_bytes, int32_t value)
{
    if (slot_bytes == 3) {
        top01_pcm24_write(slot, value);
    } else if (slot_bytes == 4) {
        slot[0] = 0;
        top01_pcm24_write(slot + 1, value);
    }
}

