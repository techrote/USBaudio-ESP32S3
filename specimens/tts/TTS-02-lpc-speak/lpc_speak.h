#ifndef LPC_SPEAK_H
#define LPC_SPEAK_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "tts_frontend.h"

#ifdef __cplusplus
extern "C" {
#endif

#define LPC_SPEAK_ORDER 8

typedef struct {
    int rate_percent;
    int pitch_cents;
    int stress_percent;
    int voice;
} lpc_speak_settings_t;

typedef struct {
    tts_plan_t plan;
    lpc_speak_settings_t settings;
    uint32_t sample_rate;
    uint16_t unit_index;
    uint32_t unit_sample;
    uint32_t unit_total;
    float phase;
    float history[LPC_SPEAK_ORDER];
    float a[LPC_SPEAK_ORDER+1];
    uint32_t noise;
    bool active;
} lpc_speak_t;

void lpc_speak_default_settings(lpc_speak_settings_t *settings);
void lpc_speak_init(lpc_speak_t *state, uint32_t sample_rate);
bool lpc_speak_start(lpc_speak_t *state, const tts_plan_t *plan,
                     const lpc_speak_settings_t *settings);
size_t lpc_speak_render(lpc_speak_t *state, float *mono, size_t frames);
void lpc_speak_cancel(lpc_speak_t *state);
bool lpc_speak_active(const lpc_speak_t *state);
size_t lpc_speak_state_bytes(void);

#ifdef __cplusplus
}
#endif
#endif
