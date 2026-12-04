#ifndef PHASE_GARDEN_SYNTH_H
#define PHASE_GARDEN_SYNTH_H
#include <stddef.h>
#include <stdint.h>
#define SYNTH_SAMPLE_RATE 48000
#define PHASE_GARDEN_VOICES 6
#define PHASE_GARDEN_OPERATORS 4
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
/* Public comparison kernel. Input cycles must be finite; arbitrary values are
 * reduced before conversion. Used by the actual four-operator engine. */
float phase_garden_sine_cycles(float cycles);
#ifdef __cplusplus
}
#endif
#endif
