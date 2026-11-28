#ifndef SYN_01B_SYNTH_H
#define SYN_01B_SYNTH_H

#include <stddef.h>
#include <stdint.h>

#define SYNTH_SAMPLE_RATE 48000u
#define SYNTH_MAX_VOICES 8u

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

#ifdef SYNTH_TEST
float synth_test_lookup(unsigned shape, unsigned bank, uint32_t phase, int linear);
unsigned synth_test_bank(float frequency);
unsigned synth_test_harmonics(unsigned bank);
uint32_t synth_test_phase_increment(unsigned note);
float synth_test_morph(float morph, unsigned bank, uint32_t phase);
float synth_test_voice_output_peak(void);
#endif

#endif
