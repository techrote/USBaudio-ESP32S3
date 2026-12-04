#ifndef MODAL_GLASS_SYNTH_H
#define MODAL_GLASS_SYNTH_H
#include <stddef.h>
#include <stdint.h>
#define SYNTH_SAMPLE_RATE 48000
#define MODAL_GLASS_VOICES 4
#define MODAL_GLASS_MODES 16
#ifdef __cplusplus
extern "C" {
#endif
void synth_init(uint32_t seed);
unsigned synth_preset_count(void);
const char *synth_preset_name(unsigned preset);
void synth_set_preset(unsigned preset);
void synth_note_on(uint8_t note, uint8_t velocity);
void synth_note_off(uint8_t note);
void synth_control(uint8_t cc, uint8_t value);
void synth_panic(void);
void synth_render(float *interleaved_stereo, size_t frames);
void synth_demo_reset(uint32_t seed);
void synth_demo_render(float *interleaved_stereo, size_t frames);
size_t synth_state_bytes(void);
unsigned synth_active_voices(void);
/* Actual recurrence and coefficient functions exposed for independent oracles.
 * T60 means amplitude falls by 60 dB after that many seconds. */
void modal_glass_coefficients(float hz, float t60, float *a, float *b);
float modal_glass_tick(float *x, float *y, float a, float b);
#ifdef __cplusplus
}
#endif
#endif
