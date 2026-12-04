#include "engine_binding.h"

#include <inttypes.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>

#define SAMPLE_RATE_HZ 48000u
#define HASH_OFFSET 2166136261u
#define HASH_PRIME 16777619u

typedef struct {
    uint32_t frames;
    uint32_t blocks;
    uint32_t hash;
    uint32_t nonzero_samples;
    float peak;
} render_result_t;

static bool render_with_pattern(const tts_plan_t *plan,
                                const tts_control_settings_t *settings,
                                const size_t *pattern, size_t pattern_count,
                                uint32_t expected_frames, render_result_t *result) {
    float samples[80];
    uint32_t frames = 0;
    uint32_t nonzero = 0;
    float peak = 0.0f;
    uint32_t hash = HASH_OFFSET;
    size_t pattern_index = 0;

    tts_engine_binding_init();
    if (!tts_engine_binding_start(plan, settings)) return false;

    while (frames < expected_frames) {
        size_t chunk = pattern[pattern_index++ % pattern_count];
        uint32_t remaining = expected_frames - frames;
        if (chunk > remaining) chunk = remaining;
        if (chunk == 0 || chunk > sizeof(samples) / sizeof(samples[0])) return false;
        if (!tts_engine_binding_active()) return false;
        size_t rendered = tts_engine_binding_render(samples, chunk);
        if (rendered != chunk) return false;

        for (size_t i = 0; i < rendered; ++i) {
            float sample = samples[i];
            if (!isfinite(sample) || fabsf(sample) > 0.83f) return false;
            if (sample != 0.0f) ++nonzero;
            float magnitude = fabsf(sample);
            if (magnitude > peak) peak = magnitude;

            union { float f; uint32_t u; } bits = { .f = sample };
            hash ^= bits.u;
            hash *= HASH_PRIME;
        }
        frames += (uint32_t)rendered;
        ++result->blocks;
    }

    /* One zero tail sample advances the engine past its final unit. */
    float tail = 1.0f;
    if (tts_engine_binding_render(&tail, 1) != 1 || tail != 0.0f ||
        tts_engine_binding_active()) {
        return false;
    }

    result->frames = frames;
    result->hash = hash;
    result->nonzero_samples = nonzero;
    result->peak = peak;
    return peak > 0.0f && nonzero > 0;
}

void app_main(void) {
    static const size_t block_pattern[] = {48};
    static const size_t irregular_pattern[] = {1, 7, 13, 27, 48, 79};
    static const char text[] = "hello target";
    tts_plan_t plan;
    tts_control_settings_t settings = {100, 0, 100, 1};
    render_result_t block_result = {0};
    render_result_t irregular_result = {0};

    if (tts_plan_text(&plan, text) != TTS_PARSE_OK || plan.count == 0) {
        printf("QEMU_TTS_SMOKE FAIL stage=parse\n");
        return;
    }

    uint32_t expected_frames = 0;
    for (uint16_t i = 0; i < plan.count; ++i) {
        expected_frames += (uint32_t)plan.units[i].duration_ms * (SAMPLE_RATE_HZ / 1000u);
    }

    if (!render_with_pattern(&plan, &settings, block_pattern,
                             sizeof(block_pattern) / sizeof(block_pattern[0]),
                             expected_frames, &block_result)) {
        printf("QEMU_TTS_SMOKE FAIL engine=%s pattern=48\n", tts_engine_binding_name());
        return;
    }
    if (!render_with_pattern(&plan, &settings, irregular_pattern,
                             sizeof(irregular_pattern) / sizeof(irregular_pattern[0]),
                             expected_frames, &irregular_result)) {
        printf("QEMU_TTS_SMOKE FAIL engine=%s pattern=irregular\n", tts_engine_binding_name());
        return;
    }
    if (block_result.frames != irregular_result.frames ||
        block_result.hash != irregular_result.hash ||
        block_result.nonzero_samples != irregular_result.nonzero_samples) {
        printf("QEMU_TTS_SMOKE FAIL engine=%s chunk_invariance=0\n", tts_engine_binding_name());
        return;
    }

    printf("QEMU_TTS_SMOKE PASS engine=%s frames=%" PRIu32 " blocks48=%" PRIu32
           " blocks_irregular=%" PRIu32 " nonzero=%" PRIu32
           " peak=%.7f hash=%08" PRIx32 " chunk_invariance=1 state_bytes=%u\n",
           tts_engine_binding_name(), block_result.frames,
           (block_result.frames + 47u) / 48u, irregular_result.blocks,
           block_result.nonzero_samples, (double)block_result.peak, block_result.hash,
           (unsigned)tts_engine_binding_state_bytes());
}
