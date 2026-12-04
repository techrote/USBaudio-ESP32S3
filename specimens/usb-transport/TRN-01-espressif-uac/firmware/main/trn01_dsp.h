#pragma once

#include <stdint.h>

#define TRN01_DSP_SAMPLE_RATE 48000u
#define TRN01_DELAY_FRAMES 5760u
#define TRN01_DELAY_STORAGE_BYTES (TRN01_DELAY_FRAMES * 2u * sizeof(int16_t))

typedef struct {
    uint64_t frame_index;
    uint32_t phase_left;
    uint32_t phase_right;
} trn01_synth_state_t;

/* 256-segment fixed-point lookup approximation of a bounded rational soft clipper. */
int16_t trn01_soft_clip_sample(int16_t sample);
void trn01_soft_clip_stereo(uint8_t *pcm, uint32_t frames);

/* Fixed 120 ms stereo echo, 25% feedback and a 75/25 dry/wet output mix. */
void trn01_delay_reset(void);
void trn01_delay_stereo(uint8_t *pcm, uint32_t frames);

/* Deterministic six-note C-major arpeggio, 20 ms attack, 50 ms release, 45% peak. */
void trn01_synth_reset(trn01_synth_state_t *state);
void trn01_synth_render(trn01_synth_state_t *state, uint8_t *pcm, uint32_t frames);
