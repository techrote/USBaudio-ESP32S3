#ifndef SYN_01A_SYNTH_H
#define SYN_01A_SYNTH_H

#include <stddef.h>
#include <stdint.h>

#define SYNTH_SAMPLE_RATE 48000u
#define SYNTH_MAX_VOICES 8u

/* PCM adapter only. This specimen owns all voice, envelope and patch state. */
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
float synth_test_oscillator(unsigned waveform, float phase, float increment,
                           float pulse_width, int corrected);
void synth_test_filter_impulse(float cutoff, float q, float *output, size_t count);
void synth_test_envelope(float attack, float decay, float sustain, float release,
                         size_t off_frame, float *output, size_t count);
float synth_test_voice_output_peak(void);
#endif

#endif
