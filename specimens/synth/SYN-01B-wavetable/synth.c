/* SYN-01B Prismatic: independent fixed-phase, spectral-bank wavetable engine.
 * Original analytic tables, independent exponential voice envelopes, dual
 * detuned oscillators and continuous waveform morph. Fixed 48 kHz stereo PCM.
 */
#include "synth.h"
#include "wavetables.h"

#include <math.h>
#include <string.h>

#define TABLE_BITS 8u
#define TABLE_SIZE (1u << TABLE_BITS)
#define BANK_COUNT 7u
#define MORPH_SHAPES 4u
#define STEAL_FADE 96u
#define PHASE_SCALE 4294967296.0

enum { AMP_IDLE, AMP_RISE, AMP_FALL, AMP_HOLD, AMP_RELEASE };

typedef struct {
    const char *name;
    float attack, decay, sustain, release;
    float morph, sweep, lfo_depth, lfo_hz, detune_cents;
    float brightness_velocity, gain, spread;
} Patch;

static const Patch patches[] = {
    {"Glass Bloom", .006f, .85f, .08f, .65f, .12f, 1.05f, .12f, .31f, 2.0f, .25f, .11f, .70f},
    {"Hollow Reed", .018f, .24f, .72f, .22f, 2.0f, .13f, .16f, 4.2f, 0.0f, .10f, .10f, .55f},
    {"Prism Pad", .55f, .85f, .64f, 2.2f, 1.15f, .50f, .75f, .17f, 10.0f, .18f, .082f, .95f},
    {"Liquid Bass", .003f, .24f, .34f, .16f, .25f, 1.40f, .15f, .80f, 3.0f, .35f, .12f, .30f},
    {"Vowel Motion", .06f, .45f, .60f, .60f, 2.30f, .60f, .60f, .63f, 4.5f, .30f, .095f, .90f}
};

typedef struct {
    uint32_t phase_a, phase_b, increment_a, increment_b, age;
    uint32_t lfo_phase, lfo_increment;
    uint32_t envelope_left;
    float envelope, envelope_coefficient, envelope_target;
    float velocity, pan_l, pan_r, morph, tail_l, tail_r, last_l, last_r;
    unsigned stage, bank, note, held, tail_left;
} Voice;

typedef struct {
    /* Explicit writable BSS copy: 14,392 bytes in internal RAM, no PSRAM. */
    int16_t table[MORPH_SHAPES][BANK_COUNT][TABLE_SIZE + 1u];
    Voice voice[SYNTH_MAX_VOICES];
    uint32_t rng, age;
    unsigned preset, sustain, demo_running;
    float master, master_target, modulation, modulation_target, color, color_target;
    float width, width_target;
    uint32_t demo_position, demo_step;
    unsigned demo_count;
    uint8_t demo_notes[4];
} State;

static State state;

static float bound(float x, float low, float high) {
    return x < low ? low : (x > high ? high : x);
}

static uint32_t noise_step(void) {
    uint32_t x = state.rng;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    state.rng = x ? x : 0xa341316cu;
    return state.rng;
}

static unsigned harmonic_limit(unsigned bank) { return 64u >> bank; }

static unsigned select_bank(float frequency) {
    /* A 10% Nyquist guard includes lookup interpolation and conservative
     * oscillator detune. Table truncation does not eliminate interpolation
     * images or modulation sidebands; these are separately measured. */
    unsigned bank = 0;
    while (bank + 1u < BANK_COUNT &&
           frequency * (float)harmonic_limit(bank) > .45f * (float)SYNTH_SAMPLE_RATE) ++bank;
    return bank;
}

static uint32_t phase_step(double hz) {
    double bounded = hz < 1.0 ? 1.0 : (hz > 19000.0 ? 19000.0 : hz);
    return (uint32_t)(bounded * PHASE_SCALE / (double)SYNTH_SAMPLE_RATE + .5);
}

static float table_lookup(unsigned shape, unsigned bank, uint32_t phase) {
    unsigned index = phase >> (32u - TABLE_BITS);
    float fraction = (float)(phase & 0x00ffffffu) * (1.f / 16777216.f);
    float a = (float)state.table[shape][bank][index];
    float b = (float)state.table[shape][bank][index + 1u];
    return (a + fraction * (b - a)) * (1.f / 32767.f);
}

static float morph_lookup(float morph, unsigned bank, uint32_t phase) {
    morph = bound(morph, 0.f, 3.f);
    unsigned first = (unsigned)morph;
    if (first >= 3u) return table_lookup(3, bank, phase);
    float fraction = morph - (float)first;
    float a = table_lookup(first, bank, phase);
    float b = table_lookup(first + 1u, bank, phase);
    return a + fraction * (b - a);
}

static uint32_t duration(float seconds) {
    uint32_t frames = (uint32_t)(seconds * (float)SYNTH_SAMPLE_RATE + .5f);
    return frames ? frames : 1u;
}

static void envelope_segment(Voice *v, unsigned stage, float target, float seconds) {
    v->stage = stage;
    v->envelope_left = duration(seconds);
    v->envelope_target = target;
    /* Residual is 0.001 of the starting excursion at segment end. */
    v->envelope_coefficient = expf(-6.907755279f / (float)v->envelope_left);
}

static void envelope_release(Voice *v) {
    if (v->stage == AMP_IDLE || v->stage == AMP_RELEASE) return;
    envelope_segment(v, AMP_RELEASE, 0.f, patches[state.preset].release);
}

static float envelope_next(Voice *v) {
    const Patch *p = &patches[state.preset];
    if (v->stage == AMP_IDLE) return 0.f;
    if (v->stage == AMP_HOLD) return v->envelope;
    v->envelope = v->envelope_target +
                  (v->envelope - v->envelope_target) * v->envelope_coefficient;
    if (v->envelope_left && --v->envelope_left == 0u) {
        v->envelope = v->envelope_target;
        if (v->stage == AMP_RISE) envelope_segment(v, AMP_FALL, p->sustain, p->decay);
        else if (v->stage == AMP_FALL) v->stage = AMP_HOLD;
        else { v->stage = AMP_IDLE; v->envelope = 0.f; }
    }
    return v->envelope;
}

static float output_knee(float value) {
    float magnitude = fabsf(value);
    if (magnitude <= .66f) return value;
    float excess = magnitude - .66f;
    float limited = .66f + .13f * excess / (.13f + excess);
    return value < 0.f ? -limited : limited;
}

void synth_init(uint32_t seed) {
    memset(&state, 0, sizeof(state));
    memcpy(state.table, wavetable_rom, sizeof(state.table));
    state.rng = seed ? seed : 0x341e8b73u;
    state.master = state.master_target = .80f;
    state.modulation = state.modulation_target = .30f;
    state.width = state.width_target = 1.f;
}

unsigned synth_preset_count(void) { return (unsigned)(sizeof(patches) / sizeof(patches[0])); }

const char *synth_preset_name(unsigned preset) {
    return preset < synth_preset_count() ? patches[preset].name : "Invalid preset";
}

void synth_panic(void) {
    memset(state.voice, 0, sizeof(state.voice));
    state.demo_count = 0;
    state.sustain = 0;
    state.demo_running = 0;
}

void synth_set_preset(unsigned preset) {
    synth_panic();
    state.preset = preset < synth_preset_count() ? preset : 0u;
}

void synth_note_on(uint8_t note, uint8_t velocity) {
    if (note > 127u) return;
    if (!velocity) { synth_note_off(note); return; }
    if (velocity > 127u) velocity = 127u;
    unsigned chosen = SYNTH_MAX_VOICES;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
        if (state.voice[i].stage != AMP_IDLE && state.voice[i].note == note && state.voice[i].held) {
            chosen = i; break;
        }
    }
    if (chosen == SYNTH_MAX_VOICES) for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i)
        if (state.voice[i].stage == AMP_IDLE && !state.voice[i].tail_left) { chosen = i; break; }
    if (chosen == SYNTH_MAX_VOICES) {
        chosen = 0;
        for (unsigned i = 1; i < SYNTH_MAX_VOICES; ++i) {
            const Voice *v = &state.voice[i], *best = &state.voice[chosen];
            if ((!v->held && best->held) ||
                (v->held == best->held && ((!v->held && v->envelope < best->envelope) ||
                 (v->held && v->age < best->age)))) chosen = i;
        }
    }
    Voice *v = &state.voice[chosen];
    float old_l = v->last_l, old_r = v->last_r;
    memset(v, 0, sizeof(*v));
    const Patch *p = &patches[state.preset];
    double hz = 440.0 * exp2(((double)note - 69.0) / 12.0);
    double detune = exp2((double)p->detune_cents / 1200.0);
    v->increment_a = phase_step(hz / detune);
    v->increment_b = phase_step(hz * detune);
    v->phase_a = noise_step();
    v->phase_b = v->phase_a + 0x2b851eb8u;
    v->lfo_phase = noise_step();
    v->lfo_increment = (uint32_t)((double)p->lfo_hz * PHASE_SCALE /
                                 (double)SYNTH_SAMPLE_RATE + .5);
    v->bank = select_bank((float)(hz * detune));
    v->velocity = (float)velocity / 127.f;
    v->note = note; v->held = 1; v->age = ++state.age;
    v->morph = bound(p->morph + p->sweep + state.color +
                     p->brightness_velocity * (v->velocity - .5f), 0.f, 3.f);
    float pan = ((float)((note * 7u + chosen * 5u) % 19u) / 18.f - .5f) * p->spread;
    v->pan_l = sqrtf(.5f - pan); v->pan_r = sqrtf(.5f + pan);
    v->tail_l = old_l; v->tail_r = old_r;
    v->tail_left = (old_l != 0.f || old_r != 0.f) ? STEAL_FADE : 0u;
    envelope_segment(v, AMP_RISE, 1.f, p->attack);
}

void synth_note_off(uint8_t note) {
    if (note > 127u) return;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
        Voice *v = &state.voice[i];
        if (v->note == note && v->stage != AMP_IDLE && v->held) {
            v->held = 0;
            if (!state.sustain) envelope_release(v);
        }
    }
}

void synth_control(uint8_t cc, uint8_t value) {
    if (value > 127u) value = 127u;
    float unit = (float)value / 127.f;
    switch (cc) {
    case 1: state.modulation_target = unit; break;
    case 7: state.master_target = unit; break;
    case 71: state.width_target = unit; break;
    case 74: state.color_target = (unit - .5f) * 2.f; break;
    case 64:
        state.sustain = value >= 64u;
        if (!state.sustain) for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i)
            if (!state.voice[i].held) envelope_release(&state.voice[i]);
        break;
    case 120: synth_panic(); break;
    case 121:
        state.modulation_target = .30f; state.color_target = 0.f;
        state.width_target = 1.f; synth_control(64, 0); break;
    case 123:
        state.demo_running = 0;
        for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
            state.voice[i].held = 0; envelope_release(&state.voice[i]);
        }
        break;
    default: break;
    }
}

static void render_frame(float *left, float *right) {
    const Patch *p = &patches[state.preset];
    state.master += (state.master_target - state.master) * .002f;
    state.modulation += (state.modulation_target - state.modulation) * .001f;
    state.color += (state.color_target - state.color) * .0008f;
    state.width += (state.width_target - state.width) * .001f;
    float l = 0.f, r = 0.f;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
        Voice *v = &state.voice[i];
        float vl = 0.f, vr = 0.f;
        if (v->stage != AMP_IDLE) {
            float amplitude = envelope_next(v);
            float lfo = table_lookup(0, 6, v->lfo_phase);
            v->lfo_phase += v->lfo_increment;
            float target = p->morph + p->sweep * amplitude + state.color +
                           p->lfo_depth * lfo * state.modulation +
                           p->brightness_velocity * (v->velocity - .5f);
            target = bound(target, 0.f, 3.f);
            v->morph += .0015f * (target - v->morph);
            float a = morph_lookup(v->morph, v->bank, v->phase_a);
            float b = morph_lookup(v->morph, v->bank, v->phase_b);
            v->phase_a += v->increment_a; v->phase_b += v->increment_b;
            float mid = .5f * (a + b), side = .5f * (a - b) * .35f * state.width;
            float gain = amplitude * v->velocity * p->gain;
            vl = (mid + side) * gain * v->pan_l;
            vr = (mid - side) * gain * v->pan_r;
        }
        if (v->tail_left) {
            float fade = (float)v->tail_left / (float)STEAL_FADE;
            /* Convex crossfade bounds recursive retriggers by the old/new
             * signals instead of accumulating another additive held tail. */
            vl = vl * (1.f - fade) + fade * v->tail_l;
            vr = vr * (1.f - fade) + fade * v->tail_r;
            --v->tail_left;
        }
        v->last_l = vl; v->last_r = vr;
        l += vl; r += vr;
    }
    *left = output_knee(l * state.master);
    *right = output_knee(r * state.master);
}

void synth_render(float *interleaved_stereo, size_t frames) {
    if (!interleaved_stereo) return;
    for (size_t i = 0; i < frames; ++i)
        render_frame(&interleaved_stereo[2 * i], &interleaved_stereo[2 * i + 1]);
}

void synth_demo_reset(uint32_t seed) {
    unsigned preset = state.preset;
    synth_init(seed);
    synth_set_preset(preset);
    state.demo_running = 1;
}

static void demo_release(void) {
    for (unsigned i = 0; i < state.demo_count; ++i) synth_note_off(state.demo_notes[i]);
    state.demo_count = 0;
}

static void demo_events(void) {
    unsigned step = state.demo_step;
    unsigned within = state.demo_position;
    static const uint8_t root[4] = {48, 53, 44, 51};
    static const uint8_t arpeggio[8] = {0, 7, 12, 15, 19, 12, 7, 3};
    if (!within) {
        uint8_t base = root[step / 8u];
        if (state.preset == 2u) {
            if ((step % 8u) == 0u) {
                demo_release();
                state.demo_count = 4;
                static const uint8_t chord[4] = {0, 3, 7, 14};
                for (unsigned j = 0; j < 4; ++j) {
                    state.demo_notes[j] = (uint8_t)(base + chord[j]);
                    synth_note_on(state.demo_notes[j], (uint8_t)(74u + j * 6u));
                }
            }
        } else {
            demo_release();
            state.demo_count = 1;
            unsigned transpose = state.preset == 3u ? 0u : 12u;
            state.demo_notes[0] = (uint8_t)(base + arpeggio[step % 8u] + transpose);
            synth_note_on(state.demo_notes[0], (uint8_t)(72u + (step * 13u) % 52u));
        }
        synth_control(74, (uint8_t)(44u + (step % 16u) * 3u));
        synth_control(1, (uint8_t)(32u + (step % 8u) * 11u));
    }
    if (within == 11200u && (state.preset != 2u || (step % 8u) == 7u)) demo_release();
}

void synth_demo_render(float *interleaved_stereo, size_t frames) {
    if (!interleaved_stereo) return;
    if (!state.demo_running) { synth_render(interleaved_stereo, frames); return; }
    for (size_t i = 0; i < frames; ++i) {
        demo_events();
        render_frame(&interleaved_stereo[2 * i], &interleaved_stereo[2 * i + 1]);
        if (++state.demo_position == 14400u) {
            state.demo_position = 0;
            state.demo_step = (state.demo_step + 1u) & 31u;
        }
    }
}

size_t synth_state_bytes(void) { return sizeof(state); }

unsigned synth_active_voices(void) {
    unsigned count = 0;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i)
        if (state.voice[i].stage != AMP_IDLE || state.voice[i].tail_left) ++count;
    return count;
}

#ifdef SYNTH_TEST
float synth_test_lookup(unsigned shape, unsigned bank, uint32_t phase, int linear) {
    if (shape >= MORPH_SHAPES || bank >= BANK_COUNT) return 0.f;
    if (linear) return table_lookup(shape, bank, phase);
    return (float)state.table[shape][bank][phase >> (32u - TABLE_BITS)] / 32767.f;
}

unsigned synth_test_bank(float frequency) { return select_bank(frequency); }
unsigned synth_test_harmonics(unsigned bank) { return bank < BANK_COUNT ? harmonic_limit(bank) : 0u; }

uint32_t synth_test_phase_increment(unsigned note) {
    if (note > 127u) return 0u;
    return phase_step(440.0 * exp2(((double)note - 69.0) / 12.0));
}

float synth_test_morph(float morph, unsigned bank, uint32_t phase) {
    return bank < BANK_COUNT ? morph_lookup(morph, bank, phase) : 0.f;
}

float synth_test_voice_output_peak(void) {
    float peak = 0.f;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
        peak = fmaxf(peak, fabsf(state.voice[i].last_l));
        peak = fmaxf(peak, fabsf(state.voice[i].last_r));
    }
    return peak;
}
#endif
