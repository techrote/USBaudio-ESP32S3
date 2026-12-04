#include "trn01_audio_core.h"
#include "trn01_dsp.h"

#include <assert.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TEST_RING_CAPACITY 16u
#define CONCURRENT_TEST_FRAMES 300000u

static void put_sample(uint8_t *pcm, size_t sample_index, int16_t sample)
{
    memcpy(&pcm[sample_index * sizeof(sample)], &sample, sizeof(sample));
}

static int16_t get_sample(const uint8_t *pcm, size_t sample_index)
{
    int16_t sample;
    memcpy(&sample, &pcm[sample_index * sizeof(sample)], sizeof(sample));
    return sample;
}

static void test_gain_and_routing(void)
{
    enum { SAMPLE_COUNT = 65536, FRAME_COUNT = SAMPLE_COUNT / 2 };
    uint8_t *samples = malloc(SAMPLE_COUNT * sizeof(int16_t));
    uint8_t *original = malloc(SAMPLE_COUNT * sizeof(int16_t));
    assert(samples != NULL && original != NULL);

    for (uint32_t i = 0; i < SAMPLE_COUNT; ++i) {
        const int16_t sample = (int16_t)((int32_t)i - 32768);
        put_sample(samples, i, sample);
    }
    memcpy(original, samples, SAMPLE_COUNT * sizeof(int16_t));
    trn01_process_stereo(samples, FRAME_COUNT, TRN01_ROUTE_IDENTITY,
                         TRN01_GAIN_UNITY_Q16, false);
    assert(memcmp(samples, original, SAMPLE_COUNT * sizeof(int16_t)) == 0);
    free(original);
    free(samples);

    assert(trn01_gain_level_to_q16(100) == TRN01_GAIN_UNITY_Q16);
    assert(trn01_gain_sample(INT16_MIN, TRN01_GAIN_UNITY_Q16) == INT16_MIN);
    assert(trn01_gain_sample(INT16_MAX, TRN01_GAIN_UNITY_Q16) == INT16_MAX);
    assert(trn01_gain_sample(1, TRN01_GAIN_UNITY_Q16) == 1);
    assert(trn01_gain_sample(-1, TRN01_GAIN_UNITY_Q16) == -1);
    assert(trn01_gain_sample(3, TRN01_GAIN_UNITY_Q16 / 2) == 2);
    assert(trn01_gain_sample(-3, TRN01_GAIN_UNITY_Q16 / 2) == -2);
    assert(trn01_gain_sample(INT16_MAX, TRN01_GAIN_UNITY_Q16 * 2u) == INT16_MAX);
    assert(trn01_gain_sample(INT16_MIN, TRN01_GAIN_UNITY_Q16 * 2u) == INT16_MIN);
    assert(trn01_gain_sample(INT16_MIN, 0) == 0);

    uint8_t frame[TRN01_FRAME_BYTES];
    put_sample(frame, 0, 1234);
    put_sample(frame, 1, -2345);
    trn01_process_stereo(frame, 1, TRN01_ROUTE_SWAP, TRN01_GAIN_UNITY_Q16, false);
    assert(get_sample(frame, 0) == -2345 && get_sample(frame, 1) == 1234);
    trn01_process_stereo(frame, 1, TRN01_ROUTE_LEFT_TO_BOTH, TRN01_GAIN_UNITY_Q16, false);
    assert(get_sample(frame, 0) == -2345 && get_sample(frame, 1) == -2345);
    trn01_process_stereo(frame, 1, TRN01_ROUTE_RIGHT_TO_BOTH, TRN01_GAIN_UNITY_Q16, false);
    assert(get_sample(frame, 0) == -2345 && get_sample(frame, 1) == -2345);

    put_sample(frame, 0, 1000);
    put_sample(frame, 1, -300);
    trn01_process_stereo(frame, 1, TRN01_ROUTE_MONO_SUM, TRN01_GAIN_UNITY_Q16, false);
    assert(get_sample(frame, 0) == 350 && get_sample(frame, 1) == 350);
    put_sample(frame, 0, INT16_MIN);
    put_sample(frame, 1, INT16_MAX);
    trn01_process_stereo(frame, 1, TRN01_ROUTE_MONO_SUM, TRN01_GAIN_UNITY_Q16, false);
    assert(get_sample(frame, 0) == 0 && get_sample(frame, 1) == 0);

    put_sample(frame, 0, 32000);
    put_sample(frame, 1, -32000);
    trn01_process_stereo(frame, 1, TRN01_ROUTE_SWAP, TRN01_GAIN_UNITY_Q16, true);
    assert(get_sample(frame, 0) == 0 && get_sample(frame, 1) == 0);
    put_sample(frame, 0, 32000);
    put_sample(frame, 1, -32000);
    trn01_process_stereo(frame, 1, TRN01_ROUTE_IDENTITY,
                         TRN01_GAIN_UNITY_Q16 / 2, false);
    assert(get_sample(frame, 0) == 16000 && get_sample(frame, 1) == -16000);
}

static void test_dsp_processors(void)
{
    int16_t previous = INT16_MIN;
    for (int32_t value = INT16_MIN; value <= INT16_MAX; ++value) {
        const int16_t shaped = trn01_soft_clip_sample((int16_t)value);
        assert(shaped >= previous);
        previous = shaped;
    }
    assert(trn01_soft_clip_sample(0) == 0);
    assert(trn01_soft_clip_sample(INT16_MAX) < INT16_MAX);
    assert(trn01_soft_clip_sample(INT16_MIN) > INT16_MIN);
    for (int32_t value = -32767; value <= 32767; value += 257) {
        const double magnitude = fabs((double)value);
        const double scale2 = 32768.0 * 32768.0;
        const double reference = copysign(magnitude * (27.0 * scale2 + magnitude * magnitude) /
            (27.0 * scale2 + 9.0 * magnitude * magnitude), (double)value);
        assert(abs((int)trn01_soft_clip_sample((int16_t)value) - (int)llround(reference)) <= 1);
    }

    enum { DELAY_TEST_FRAMES = TRN01_DELAY_FRAMES * 2u + 1u };
    uint8_t *delay_pcm = calloc(DELAY_TEST_FRAMES, TRN01_FRAME_BYTES);
    assert(delay_pcm != NULL);
    put_sample(delay_pcm, 0, 16000);
    put_sample(delay_pcm, 1, -8000);
    trn01_delay_reset();
    trn01_delay_stereo(delay_pcm, 5000);
    trn01_delay_stereo(delay_pcm + 5000u * TRN01_FRAME_BYTES,
                       DELAY_TEST_FRAMES - 5000u);
    assert(get_sample(delay_pcm, 0) == 12000);
    assert(get_sample(delay_pcm, 1) == -6000);
    assert(get_sample(delay_pcm, (TRN01_DELAY_FRAMES - 1u) * 2u) == 0);
    assert(get_sample(delay_pcm, TRN01_DELAY_FRAMES * 2u) == 4000);
    assert(get_sample(delay_pcm, TRN01_DELAY_FRAMES * 2u + 1u) == -2000);
    assert(get_sample(delay_pcm, TRN01_DELAY_FRAMES * 4u) == 1000);
    assert(get_sample(delay_pcm, TRN01_DELAY_FRAMES * 4u + 1u) == -500);
    free(delay_pcm);

    enum { SYNTH_TEST_FRAMES = TRN01_DSP_SAMPLE_RATE / 4u };
    uint8_t *synth_a = malloc(SYNTH_TEST_FRAMES * TRN01_FRAME_BYTES);
    uint8_t *synth_b = malloc(SYNTH_TEST_FRAMES * TRN01_FRAME_BYTES);
    assert(synth_a != NULL && synth_b != NULL);
    trn01_synth_state_t state_a;
    trn01_synth_state_t state_b;
    trn01_synth_reset(&state_a);
    trn01_synth_reset(&state_b);
    trn01_synth_render(&state_a, synth_a, SYNTH_TEST_FRAMES);
    trn01_synth_render(&state_b, synth_b, 5000);
    trn01_synth_render(&state_b, synth_b + 5000u * TRN01_FRAME_BYTES,
                       SYNTH_TEST_FRAMES - 5000u);
    assert(memcmp(synth_a, synth_b, SYNTH_TEST_FRAMES * TRN01_FRAME_BYTES) == 0);
    assert(get_sample(synth_a, 0) == 0 && get_sample(synth_a, 1) == 0);
    int32_t peak_left = 0;
    int32_t peak_right = 0;
    uint32_t left_crossings = 0;
    uint32_t right_crossings = 0;
    for (uint32_t frame = 0; frame < SYNTH_TEST_FRAMES; ++frame) {
        const int32_t left = get_sample(synth_a, frame * 2u);
        const int32_t right = get_sample(synth_a, frame * 2u + 1u);
        if (abs(left) > peak_left) peak_left = abs(left);
        if (abs(right) > peak_right) peak_right = abs(right);
        if (frame > 1500 && frame < 11000) {
            if ((left < 0) != (get_sample(synth_a, (frame - 1u) * 2u) < 0)) left_crossings++;
            if ((right < 0) != (get_sample(synth_a, (frame - 1u) * 2u + 1u) < 0)) right_crossings++;
        }
    }
    assert(peak_left > 14000 && peak_left < 15000);
    assert(peak_right > 14000 && peak_right < 15000);
    assert(left_crossings >= 100 && left_crossings <= 110);
    assert(right_crossings >= 146 && right_crossings <= 162);
    free(synth_b);
    free(synth_a);
}

static void test_frame_alignment_and_ring_edges(void)
{
    for (size_t length = 0; length < 16; ++length) {
        size_t remainder = SIZE_MAX;
        const size_t aligned = trn01_aligned_bytes(length, &remainder);
        assert(aligned % TRN01_FRAME_BYTES == 0);
        assert(remainder == length % TRN01_FRAME_BYTES);
        assert(aligned + remainder == length);
    }

    uint8_t storage[8 * TRN01_FRAME_BYTES];
    uint32_t epochs[8];
    uint8_t input[12 * TRN01_FRAME_BYTES];
    uint8_t output[12 * TRN01_FRAME_BYTES];
    for (uint32_t frame = 0; frame < 12; ++frame) {
        put_sample(input, frame * 2, (int16_t)(frame + 1));
        put_sample(input, frame * 2 + 1, (int16_t)(-((int32_t)frame + 1)));
    }

    trn01_frame_ring_t ring;
    assert(!trn01_frame_ring_init(NULL, storage, epochs, 7));
    assert(!trn01_frame_ring_init(&ring, storage, epochs, 0));
    assert(!trn01_frame_ring_init(&ring, storage, epochs, 7));
    assert(trn01_frame_ring_init(&ring, storage, epochs, 8));
    uint32_t stale = 99;
    assert(trn01_frame_ring_used(&ring) == 0);
    assert(trn01_frame_ring_write(&ring, NULL, 1, 1) == 0);
    assert(trn01_frame_ring_read(&ring, NULL, 1, 1, &stale) == 0);
    assert(trn01_frame_ring_read(&ring, output, 3, 1, &stale) == 0);
    assert(stale == 0 && trn01_frame_ring_used(&ring) == 0);

    assert(trn01_frame_ring_write(&ring, input, 6, 1) == 6);
    assert(trn01_frame_ring_used(&ring) == 6);
    assert(trn01_frame_ring_write(&ring, input + 6 * TRN01_FRAME_BYTES, 5, 1) == 2);
    assert(trn01_frame_ring_used(&ring) == 8);
    assert(trn01_frame_ring_write(&ring, input, 1, 1) == 0);
    assert(trn01_frame_ring_read(&ring, output, 4, 1, &stale) == 4 && stale == 0);
    assert(trn01_frame_ring_write(&ring, input + 8 * TRN01_FRAME_BYTES, 4, 1) == 4);
    assert(trn01_frame_ring_used(&ring) == 8);
    assert(trn01_frame_ring_read(&ring, output, 10, 1, &stale) == 8 && stale == 0);
    for (uint32_t i = 0; i < 8; ++i) {
        assert(get_sample(output, i * 2) == (int16_t)(i + 5));
        assert(get_sample(output, i * 2 + 1) == (int16_t)(-((int32_t)i + 5)));
    }
    assert(trn01_frame_ring_used(&ring) == 0);

    assert(trn01_frame_ring_write(&ring, input, 3, 4) == 3);
    memset(output, 0xAA, sizeof(output));
    assert(trn01_frame_ring_read(&ring, output, 5, 5, &stale) == 0);
    assert(stale == 3 && trn01_frame_ring_used(&ring) == 0);
    assert(output[0] == 0xAA);  // The caller owns underflow fill policy.

    assert(trn01_frame_ring_write(&ring, input, 3, 7) == 3);
    trn01_frame_ring_discard_all(&ring);
    assert(trn01_frame_ring_used(&ring) == 0);

    atomic_store_explicit(&ring.head, UINT32_MAX - 2u, memory_order_relaxed);
    atomic_store_explicit(&ring.tail, UINT32_MAX - 2u, memory_order_relaxed);
    assert(trn01_frame_ring_write(&ring, input, 6, 9) == 6);
    assert(trn01_frame_ring_used(&ring) == 6);
    assert(trn01_frame_ring_read(&ring, output, 6, 9, &stale) == 6);
    assert(stale == 0);
    for (uint32_t i = 0; i < 6; ++i) {
        assert(get_sample(output, i * 2) == (int16_t)(i + 1));
        assert(get_sample(output, i * 2 + 1) == (int16_t)(-((int32_t)i + 1)));
    }
    assert(trn01_frame_ring_used(&ring) == 0);
}

static uint32_t test_random(uint32_t *state)
{
    *state = *state * 1664525u + 1013904223u;
    return *state;
}

static void test_randomized_chunks(void)
{
    enum { CAPACITY = 16, ITERATIONS = 50000, MODEL_MAX = CAPACITY };
    uint8_t storage[CAPACITY * TRN01_FRAME_BYTES];
    uint32_t epochs[CAPACITY];
    uint8_t offered[32 * TRN01_FRAME_BYTES];
    uint8_t received[32 * TRN01_FRAME_BYTES];
    struct { int16_t left, right; uint32_t epoch; } model[MODEL_MAX];
    uint32_t model_count = 0;
    uint32_t rng = 0x52AB19D3u;
    trn01_frame_ring_t ring;
    assert(trn01_frame_ring_init(&ring, storage, epochs, CAPACITY));

    for (uint32_t iteration = 0; iteration < ITERATIONS; ++iteration) {
        const uint32_t frames = test_random(&rng) % 32u;
        const uint32_t epoch = (test_random(&rng) >> 8) % 3u;
        for (uint32_t i = 0; i < frames; ++i) {
            const int16_t left = (int16_t)test_random(&rng);
            const int16_t right = (int16_t)test_random(&rng);
            put_sample(offered, i * 2, left);
            put_sample(offered, i * 2 + 1, right);
        }
        const uint32_t accepted = trn01_frame_ring_write(&ring, offered, frames, epoch);
        for (uint32_t i = 0; i < accepted; ++i) {
            model[model_count].left = get_sample(offered, i * 2);
            model[model_count].right = get_sample(offered, i * 2 + 1);
            model[model_count++].epoch = epoch;
        }
        assert(model_count <= MODEL_MAX);

        const uint32_t requested = test_random(&rng) % 32u;
        const uint32_t read_epoch = (test_random(&rng) >> 12) % 3u;
        memset(received, 0, sizeof(received));
        uint32_t expected_stale = 0;
        uint32_t expected_read = 0;
        for (uint32_t i = 0; i < model_count && expected_read < requested;) {
            if (model[i].epoch == read_epoch) {
                put_sample(received, expected_read * 2, model[i].left);
                put_sample(received, expected_read * 2 + 1, model[i].right);
                expected_read++;
                i++;
            } else {
                expected_stale++;
                i++;
            }
        }
        const uint32_t removed = expected_read + expected_stale;
        memmove(model, model + removed, (model_count - removed) * sizeof(model[0]));
        model_count -= removed;

        uint32_t actual_stale = UINT32_MAX;
        const uint32_t actual_read = trn01_frame_ring_read(&ring, offered, requested,
                                                           read_epoch, &actual_stale);
        assert(actual_read == expected_read && actual_stale == expected_stale);
        assert(memcmp(offered, received, actual_read * TRN01_FRAME_BYTES) == 0);
        assert(trn01_frame_ring_used(&ring) == model_count);
    }
}

typedef struct {
    trn01_frame_ring_t *ring;
    _Atomic bool producer_done;
    _Atomic bool consumer_failed;
} concurrent_context_t;

static void *produce_frames(void *arg)
{
    concurrent_context_t *context = arg;
    uint8_t chunk[31 * TRN01_FRAME_BYTES];
    uint32_t sequence = 0;
    while (sequence < CONCURRENT_TEST_FRAMES) {
        uint32_t count = (sequence % 31u) + 1u;
        if (count > CONCURRENT_TEST_FRAMES - sequence) {
            count = CONCURRENT_TEST_FRAMES - sequence;
        }
        for (uint32_t i = 0; i < count; ++i) {
            const uint16_t value = (uint16_t)(sequence + i);
            put_sample(chunk, i * 2, (int16_t)value);
            put_sample(chunk, i * 2 + 1, (int16_t)~value);
        }
        uint32_t offset = 0;
        while (offset < count) {
            const uint32_t written = trn01_frame_ring_write(context->ring,
                &chunk[offset * TRN01_FRAME_BYTES], count - offset, 11);
            offset += written;
            if (written == 0) {
                sched_yield();
            }
        }
        sequence += count;
    }
    atomic_store_explicit(&context->producer_done, true, memory_order_release);
    return NULL;
}

static void *consume_frames(void *arg)
{
    concurrent_context_t *context = arg;
    uint8_t chunk[29 * TRN01_FRAME_BYTES];
    uint32_t sequence = 0;
    while (sequence < CONCURRENT_TEST_FRAMES) {
        uint32_t requested = (sequence % 29u) + 1u;
        if (requested > CONCURRENT_TEST_FRAMES - sequence) {
            requested = CONCURRENT_TEST_FRAMES - sequence;
        }
        const uint32_t read = trn01_frame_ring_read(context->ring, chunk,
                                                    requested, 11, NULL);
        for (uint32_t i = 0; i < read; ++i) {
            const uint16_t expected = (uint16_t)(sequence + i);
            if (get_sample(chunk, i * 2) != (int16_t)expected ||
                get_sample(chunk, i * 2 + 1) != (int16_t)~expected) {
                atomic_store_explicit(&context->consumer_failed, true, memory_order_release);
                return NULL;
            }
        }
        sequence += read;
        if (read == 0) {
            if (atomic_load_explicit(&context->producer_done, memory_order_acquire) &&
                trn01_frame_ring_used(context->ring) == 0) {
                break;
            }
            sched_yield();
        }
    }
    if (sequence != CONCURRENT_TEST_FRAMES) {
        atomic_store_explicit(&context->consumer_failed, true, memory_order_release);
    }
    return NULL;
}

static void test_concurrent_spsc(void)
{
    uint8_t storage[TEST_RING_CAPACITY * TRN01_FRAME_BYTES];
    uint32_t epochs[TEST_RING_CAPACITY];
    trn01_frame_ring_t ring;
    assert(trn01_frame_ring_init(&ring, storage, epochs, TEST_RING_CAPACITY));
    concurrent_context_t context = { .ring = &ring };
    atomic_init(&context.producer_done, false);
    atomic_init(&context.consumer_failed, false);
    pthread_t producer;
    pthread_t consumer;
    assert(pthread_create(&producer, NULL, produce_frames, &context) == 0);
    assert(pthread_create(&consumer, NULL, consume_frames, &context) == 0);
    assert(pthread_join(producer, NULL) == 0);
    assert(pthread_join(consumer, NULL) == 0);
    assert(!atomic_load_explicit(&context.consumer_failed, memory_order_acquire));
    assert(trn01_frame_ring_used(&ring) == 0);
}

static void test_stream_lifecycle(void)
{
    trn01_lifecycle_t lifecycle;
    trn01_lifecycle_init(&lifecycle);
    assert(!lifecycle.mounted && lifecycle.generation == 0);
    trn01_lifecycle_set_stream(&lifecycle, TRN01_STREAM_PLAYBACK, true);
    assert(!lifecycle.playback_active && lifecycle.generation == 0);

    trn01_lifecycle_mount(&lifecycle);
    assert(lifecycle.mounted && !lifecycle.suspended && lifecycle.generation == 1);
    trn01_lifecycle_set_stream(&lifecycle, TRN01_STREAM_PLAYBACK, true);
    assert(lifecycle.playback_active && !lifecycle.capture_active && lifecycle.generation == 2);
    trn01_lifecycle_set_stream(&lifecycle, TRN01_STREAM_CAPTURE, true);
    assert(lifecycle.playback_active && lifecycle.capture_active && lifecycle.generation == 3);
    trn01_lifecycle_set_stream(&lifecycle, TRN01_STREAM_PLAYBACK, false);
    assert(!lifecycle.playback_active && lifecycle.capture_active && lifecycle.generation == 4);
    trn01_lifecycle_set_stream(&lifecycle, TRN01_STREAM_CAPTURE, false);
    assert(!lifecycle.playback_active && !lifecycle.capture_active && lifecycle.generation == 5);

    trn01_lifecycle_set_stream(&lifecycle, TRN01_STREAM_CAPTURE, true);
    const uint32_t before_discontinuity = lifecycle.generation;
    trn01_lifecycle_discontinuity(&lifecycle); // mode change invalidates old PCM
    assert(lifecycle.generation == before_discontinuity + 1);
    trn01_lifecycle_suspend(&lifecycle);
    assert(lifecycle.suspended && !lifecycle.capture_active && lifecycle.generation == before_discontinuity + 2);
    trn01_lifecycle_set_stream(&lifecycle, TRN01_STREAM_CAPTURE, true);
    assert(!lifecycle.capture_active);
    trn01_lifecycle_resume(&lifecycle);
    assert(!lifecycle.suspended && !lifecycle.capture_active && lifecycle.generation == before_discontinuity + 3);
    trn01_lifecycle_set_stream(&lifecycle, TRN01_STREAM_CAPTURE, true);
    assert(lifecycle.capture_active);
    trn01_lifecycle_unmount(&lifecycle);
    assert(!lifecycle.mounted && !lifecycle.capture_active && lifecycle.generation == before_discontinuity + 5);
    trn01_lifecycle_mount(&lifecycle);
    assert(lifecycle.mounted && !lifecycle.capture_active);
}

int main(void)
{
    test_gain_and_routing();
    test_dsp_processors();
    test_frame_alignment_and_ring_edges();
    test_randomized_chunks();
    test_concurrent_spsc();
    test_stream_lifecycle();
    puts("TRN-01 audio core tests: PASS");
    return 0;
}
