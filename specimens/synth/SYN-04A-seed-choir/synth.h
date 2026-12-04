#ifndef SEED_CHOIR_SYNTH_H
#define SEED_CHOIR_SYNTH_H

#include <stddef.h>
#include <stdint.h>

#define SYNTH_SAMPLE_RATE 48000
#define SEED_CHOIR_VOICES 8u

/* Fixed-rate, independent instrument instance. Events and rendering must be
 * serialized by its caller. This adapter is not a shared synthesis runtime. */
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

/* Observation only: useful for bounded-scheduler tests and owner diagnostics. */
uint64_t synth_generated_events(void);
uint16_t synth_cell_state(void);
uint32_t synth_grid_frames(void);

#endif
