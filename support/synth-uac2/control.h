#ifndef SYNTH_USB_CONTROL_H
#define SYNTH_USB_CONTROL_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct { uint8_t kind, a, b; } synth_event_t;
enum { EVENT_NOTE_ON=1, EVENT_NOTE_OFF, EVENT_CONTROL, EVENT_PRESET, EVENT_PANIC, EVENT_DEMO };
/* USB MIDI 1.0 four-byte packet, cable 0 / channel 1 only. No running status,
 * SysEx, pitch bend or multi-channel claim. False never creates an event. */
bool synth_midi_decode(const uint8_t packet[4], synth_event_t *event);
/* UAC2 master feature unit ID 2, fixed clock ID 4, AC interface 0.
 * GET returns an exact response length; zero means STALL. SET rejects wrong
 * channels, entities, lengths, ranges, and writes to the fixed clock. */
size_t synth_uac_get(uint8_t entity, uint8_t selector, uint8_t channel,
                     uint8_t request, uint16_t requested_length,
                     uint8_t mute, int16_t volume, uint8_t response[14]);
bool synth_uac_set(uint8_t entity, uint8_t selector, uint8_t channel,
                   uint8_t request, const uint8_t *data, size_t length,
                   uint8_t *mute, int16_t *volume);
#endif
