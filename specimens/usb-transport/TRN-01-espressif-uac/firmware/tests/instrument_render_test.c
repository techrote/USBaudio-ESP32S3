#include "trn01_instrument.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TEST_FRAMES 960u
#define TEST_BYTES (TEST_FRAMES * 4u)

typedef void (*reset_fn)(void);
typedef esp_err_t (*render_fn)(uint8_t *, size_t, size_t *, void *);

static int check_renderer(const char *name, reset_fn reset, render_fn render)
{
    uint8_t one_block[TEST_BYTES];
    uint8_t split_blocks[TEST_BYTES];
    uint8_t replay[TEST_BYTES];
    size_t rendered = 0;

    reset();
    if (render(one_block, sizeof(one_block), &rendered, NULL) != ESP_OK || rendered != sizeof(one_block)) {
        fprintf(stderr, "%s: 20 ms render did not return all requested bytes\n", name);
        return 1;
    }

    int nonzero_samples = 0;
    int peak = 0;
    for (size_t offset = 0; offset < sizeof(one_block); offset += 2u) {
        const int16_t sample = (int16_t)((uint16_t)one_block[offset] |
                                         ((uint16_t)one_block[offset + 1u] << 8u));
        const int magnitude = sample < 0 ? -(int)sample : (int)sample;
        if (magnitude > peak) peak = magnitude;
        if (sample != 0) nonzero_samples++;
    }
    if (nonzero_samples == 0 || peak == 0 || peak >= INT16_MAX) {
        fprintf(stderr, "%s: renderer output is silent or reached positive full scale (peak=%d)\n", name, peak);
        return 1;
    }

    reset();
    rendered = 0;
    if (render(split_blocks, TEST_BYTES / 2u, &rendered, NULL) != ESP_OK || rendered != TEST_BYTES / 2u) {
        fprintf(stderr, "%s: first 10 ms block failed\n", name);
        return 1;
    }
    size_t second_rendered = 0;
    if (render(split_blocks + TEST_BYTES / 2u, TEST_BYTES / 2u, &second_rendered, NULL) != ESP_OK ||
        second_rendered != TEST_BYTES / 2u) {
        fprintf(stderr, "%s: second 10 ms block failed\n", name);
        return 1;
    }
    if (memcmp(one_block, split_blocks, sizeof(one_block)) != 0) {
        fprintf(stderr, "%s: output changed with callback block partition\n", name);
        return 1;
    }

    reset();
    rendered = 0;
    if (render(replay, sizeof(replay), &rendered, NULL) != ESP_OK || rendered != sizeof(replay) ||
        memcmp(one_block, replay, sizeof(one_block)) != 0) {
        fprintf(stderr, "%s: lifecycle reset did not restore deterministic initial audio\n", name);
        return 1;
    }

    rendered = 123u;
    if (render(replay, sizeof(replay) - 1u, &rendered, NULL) != ESP_ERR_INVALID_SIZE || rendered != 0u) {
        fprintf(stderr, "%s: partial stereo frame was not rejected\n", name);
        return 1;
    }

    printf("%s: PASS frames=%u nonzero_samples=%d peak=%d reset=exact split_blocks=exact partial_frame=rejected\n",
           name, TEST_FRAMES, nonzero_samples, peak);
    return 0;
}

int main(void)
{
    int failures = 0;
    failures += check_renderer("SYN-PHY-001 R1", trn01_r1_reset, trn01_r1_render);
    failures += check_renderer("SYN-PHY-001 R2", trn01_r2_reset, trn01_r2_render);
    failures += check_renderer("SYN-PHY-001 R3", trn01_r3_reset, trn01_r3_render);
    if (failures != 0) return EXIT_FAILURE;
    puts("TRN-01 instrument renderer checks: PASS");
    return EXIT_SUCCESS;
}
