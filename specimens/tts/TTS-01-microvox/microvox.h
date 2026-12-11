#ifndef MICROVOX_H
#define MICROVOX_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "tts_frontend.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int rate_percent;
    int pitch_cents;
    int stress_percent;
    int voice;
} microvox_settings_t;

typedef struct {
    tts_plan_t plan;
    microvox_settings_t settings;
    uint32_t sample_rate;
    uint16_t unit_index;
    uint32_t unit_sample;
    uint32_t unit_total;
    float phase;
    float r_y1[3], r_y2[3];
    float r_a1[3], r_a2[3], r_gain[3];
    uint32_t noise;
    bool active;
} microvox_t;

void microvox_default_settings(microvox_settings_t *settings);
void microvox_init(microvox_t *state, uint32_t sample_rate);
bool microvox_start(microvox_t *state, const tts_plan_t *plan,
                    const microvox_settings_t *settings);
size_t microvox_render(microvox_t *state, float *mono, size_t frames);
void microvox_cancel(microvox_t *state);
bool microvox_active(const microvox_t *state);
size_t microvox_state_bytes(void);

#ifdef __cplusplus
}
#endif
#endif
