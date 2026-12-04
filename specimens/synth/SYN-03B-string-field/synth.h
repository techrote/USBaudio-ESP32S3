#ifndef STRING_FIELD_SYNTH_H
#define STRING_FIELD_SYNTH_H

#include <stddef.h>
#include <stdint.h>

#define SYNTH_SAMPLE_RATE 48000
#define STRING_FIELD_VOICES 6u
#define STRING_FIELD_MIN_NOTE 24u
#define STRING_FIELD_MAX_NOTE 108u

/* One independent instrument instance; fixed 48 kHz, interleaved float stereo.
 * The caller serializes event and render calls. No engine code allocates memory. */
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

#endif
