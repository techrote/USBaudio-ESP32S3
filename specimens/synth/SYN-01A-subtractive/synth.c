/* SYN-01A Copperline: independent polyBLEP subtractive synthesizer.
 * Original implementation for USB-SYNTH-POPULATION-001; no license is asserted.
 * Fixed 48 kHz; no allocation, host synthesis, radio, or optional RAM required.
 */
#include "synth.h"

#include <math.h>
#include <string.h>

#define PI_F 3.14159265358979323846f
#define CONTROL_PERIOD 16u
#define STEAL_FADE 96u

enum { ENV_IDLE, ENV_ATTACK, ENV_DECAY, ENV_SUSTAIN, ENV_RELEASE };
enum { WAVE_SAW, WAVE_PULSE, WAVE_SINE, WAVE_TRIANGLE };

typedef struct {
    float value, attack_step, decay_step, sustain, release_step;
    uint32_t release_frames;
    unsigned stage;
} Envelope;

typedef struct { float a1, a2, a3, ic1, ic2; } Filter;

typedef struct {
    const char *name;
    unsigned wave_a, wave_b;
    float blend, detune_cents, pulse_width, noise;
    float attack, decay, sustain, release;
    float filter_attack, filter_decay, filter_sustain, filter_release;
    float cutoff, keytrack, filter_depth, q, lfo_hz, lfo_cents, lfo_filter;
    float gain, spread;
} Patch;

static const Patch patches[] = {
    {"Copper Bass", WAVE_SAW, WAVE_PULSE, .30f, 3.0f, .46f, 0.0f,
     .004f, .17f, .48f, .12f, .002f, .25f, .10f, .10f,
     180.f, .50f, 4200.f, 1.6f, 4.8f, 2.f, 120.f, .090f, .28f},
    {"Glasswire Lead", WAVE_PULSE, WAVE_SAW, .40f, 7.0f, .31f, 0.0f,
     .014f, .28f, .70f, .24f, .008f, .36f, .24f, .24f,
     1050.f, .70f, 6800.f, 1.0f, 5.2f, 12.f, 700.f, .082f, .60f},
    {"Slow Orbit Pad", WAVE_SAW, WAVE_SAW, .50f, 9.0f, .50f, 0.0f,
     .42f, .90f, .68f, 1.80f, .65f, 1.20f, .60f, 1.60f,
     1100.f, .35f, 3300.f, .72f, .28f, 7.f, 900.f, .073f, .95f},
    {"Plectrum Keys", WAVE_SAW, WAVE_TRIANGLE, .58f, 1.8f, .50f, .05f,
     .002f, .24f, .03f, .25f, .001f, .19f, .01f, .20f,
     900.f, .80f, 9500.f, 1.10f, 3.6f, 1.f, 0.f, .088f, .80f},
    {"Hollow Lantern", WAVE_SINE, WAVE_PULSE, .25f, 0.0f, .50f, 0.0f,
     .025f, .30f, .62f, .50f, .020f, .35f, .40f, .50f,
     1600.f, .50f, 1700.f, .65f, 4.0f, 3.f, 220.f, .10f, .65f}
};

typedef struct {
    uint8_t note, held;
    uint32_t age, rng;
    float phase_a, phase_b, step_a, step_b, pitch, velocity;
    float pan_l, pan_r, last_l, last_r, tail_l, tail_r;
    unsigned tail_frames, control_count;
    Envelope amp, brightness;
    Filter filter;
} Voice;

typedef struct {
    Voice voice[SYNTH_MAX_VOICES];
    uint32_t age, rng;
    unsigned preset, sustain, demo_running;
    float volume, volume_target, mod, mod_target;
    float cutoff, cutoff_target, resonance, resonance_target;
    float lfo_phase;
    uint32_t demo_position, demo_step;
    uint8_t demo_notes[3];
    unsigned demo_note_count;
} State;

static State state;

static float clip(float x, float lo, float hi) {
    return x < lo ? lo : (x > hi ? hi : x);
}

static uint32_t random_next(uint32_t *s) {
    uint32_t x = *s;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    *s = x ? x : 0x9e3779b9u;
    return *s;
}

static float polyblep(float phase, float step) {
    if (phase < step) {
        float x = phase / step;
        return x + x - x * x - 1.f;
    }
    if (phase > 1.f - step) {
        float x = (phase - 1.f) / step;
        return x * x + x + x + 1.f;
    }
    return 0.f;
}

static float oscillator(unsigned wave, float phase, float step, float width,
                        int corrected) {
    if (wave == WAVE_SAW) {
        return 2.f * phase - 1.f - (corrected ? polyblep(phase, step) : 0.f);
    }
    if (wave == WAVE_PULSE) {
        /* Keep separated BLEP transitions at very high MIDI pitches. */
        width = clip(width, step, 1.f - step);
        float pulse = phase < width ? 1.f : -1.f;
        float displaced = phase - width;
        if (displaced < 0.f) displaced += 1.f;
        if (corrected) pulse += polyblep(phase, step) - polyblep(displaced, step);
        return pulse - (2.f * width - 1.f);
    }
    if (wave == WAVE_TRIANGLE) return 1.f - 4.f * fabsf(phase - .5f);
    return sinf(2.f * PI_F * phase);
}

static uint32_t frames_for(float seconds) {
    uint32_t n = (uint32_t)(seconds * (float)SYNTH_SAMPLE_RATE + .5f);
    return n ? n : 1u;
}

static void env_start(Envelope *e, float a, float d, float s, float r) {
    e->value = 0.f;
    e->sustain = clip(s, 0.f, 1.f);
    e->attack_step = 1.f / (float)frames_for(a);
    e->decay_step = (1.f - e->sustain) / (float)frames_for(d);
    e->release_frames = frames_for(r);
    e->release_step = 0.f;
    e->stage = ENV_ATTACK;
}

static void env_release(Envelope *e) {
    if (e->stage == ENV_IDLE || e->stage == ENV_RELEASE) return;
    e->release_step = e->value / (float)e->release_frames;
    e->stage = ENV_RELEASE;
}

static float env_next(Envelope *e) {
    switch (e->stage) {
    case ENV_ATTACK:
        e->value += e->attack_step;
        if (e->value >= 1.f) { e->value = 1.f; e->stage = ENV_DECAY; }
        break;
    case ENV_DECAY:
        e->value -= e->decay_step;
        if (e->value <= e->sustain) { e->value = e->sustain; e->stage = ENV_SUSTAIN; }
        break;
    case ENV_RELEASE:
        e->value -= e->release_step;
        if (e->value <= 1e-7f || e->release_step == 0.f) {
            e->value = 0.f; e->stage = ENV_IDLE;
        }
        break;
    default: break;
    }
    return e->value;
}

static void filter_coefficients(Filter *f, float cutoff, float q) {
    float g = tanf(PI_F * clip(cutoff, 35.f, 14000.f) / (float)SYNTH_SAMPLE_RATE);
    float k = 1.f / clip(q, .5f, 3.f);
    f->a1 = 1.f / (1.f + g * (g + k));
    f->a2 = g * f->a1;
    f->a3 = g * f->a2;
}

static float filter_next(Filter *f, float input) {
    float v3 = input - f->ic2;
    float v1 = f->a1 * f->ic1 + f->a2 * v3;
    float v2 = f->ic2 + f->a2 * f->ic1 + f->a3 * v3;
    f->ic1 = 2.f * v1 - f->ic1;
    f->ic2 = 2.f * v2 - f->ic2;
    return v2;
}

static void release_voice(Voice *v) {
    env_release(&v->amp);
    env_release(&v->brightness);
}

static float safe_output(float sample) {
    /* Unity below 0.65 FS, continuous soft knee bounded strictly below 0.79. */
    float magnitude = fabsf(sample);
    if (magnitude <= .65f) return sample;
    float excess = magnitude - .65f;
    float knee = .65f + .14f * excess / (.14f + excess);
    return sample < 0.f ? -knee : knee;
}

void synth_init(uint32_t seed) {
    memset(&state, 0, sizeof(state));
    state.rng = seed ? seed : 0x43a9b51du;
    state.volume = state.volume_target = .80f;
    state.cutoff = state.cutoff_target = 1.f;
    state.resonance = state.resonance_target = 1.f;
}

unsigned synth_preset_count(void) { return (unsigned)(sizeof(patches) / sizeof(patches[0])); }

const char *synth_preset_name(unsigned preset) {
    return preset < synth_preset_count() ? patches[preset].name : "Invalid preset";
}

void synth_panic(void) {
    memset(state.voice, 0, sizeof(state.voice));
    state.demo_note_count = 0;
    state.sustain = 0;
    state.demo_running = 0;
}

void synth_set_preset(unsigned preset) {
    synth_panic();
    state.preset = preset < synth_preset_count() ? preset : 0u;
    state.lfo_phase = 0.f;
}

void synth_note_on(uint8_t note, uint8_t velocity) {
    if (note > 127u) return;
    if (!velocity) { synth_note_off(note); return; }
    if (velocity > 127u) velocity = 127u;
    const Patch *p = &patches[state.preset];
    unsigned chosen = SYNTH_MAX_VOICES;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
        if (state.voice[i].amp.stage != ENV_IDLE && state.voice[i].held &&
            state.voice[i].note == note) { chosen = i; break; }
    }
    if (chosen == SYNTH_MAX_VOICES) {
        for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
            if (state.voice[i].amp.stage == ENV_IDLE && !state.voice[i].tail_frames) {
                chosen = i; break;
            }
        }
    }
    if (chosen == SYNTH_MAX_VOICES) {
        /* Release-first, then quietest; age breaks equal-level ties. */
        chosen = 0;
        float best = 10.f;
        for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
            const Voice *v = &state.voice[i];
            float score = v->amp.value + (v->held ? 2.f : 0.f);
            if (score < best || (score == best && v->age < state.voice[chosen].age)) {
                chosen = i; best = score;
            }
        }
    }
    Voice *v = &state.voice[chosen];
    float old_l = v->last_l, old_r = v->last_r;
    memset(v, 0, sizeof(*v));
    v->tail_l = old_l; v->tail_r = old_r;
    v->tail_frames = (old_l != 0.f || old_r != 0.f) ? STEAL_FADE : 0u;
    v->note = note; v->held = 1;
    v->age = ++state.age;
    v->rng = random_next(&state.rng);
    v->velocity = (float)velocity / 127.f;
    v->velocity *= sqrtf(v->velocity);
    v->pitch = 440.f * exp2f(((float)note - 69.f) / 12.f);
    v->step_a = v->pitch / (float)SYNTH_SAMPLE_RATE;
    v->step_b = v->step_a * exp2f(p->detune_cents / 1200.f);
    v->phase_b = .23f;
    float pan = ((float)((note * 5u + chosen * 3u) % 17u) / 16.f - .5f) * p->spread;
    v->pan_l = sqrtf(.5f - pan);
    v->pan_r = sqrtf(.5f + pan);
    env_start(&v->amp, p->attack, p->decay, p->sustain, p->release);
    env_start(&v->brightness, p->filter_attack, p->filter_decay,
              p->filter_sustain, p->filter_release);
    filter_coefficients(&v->filter, p->cutoff + p->keytrack * v->pitch, p->q);
}

void synth_note_off(uint8_t note) {
    if (note > 127u) return;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
        Voice *v = &state.voice[i];
        if (v->note == note && v->amp.stage != ENV_IDLE && v->held) {
            v->held = 0;
            if (!state.sustain) release_voice(v);
        }
    }
}

void synth_control(uint8_t cc, uint8_t value) {
    if (value > 127u) value = 127u;
    float unit = (float)value / 127.f;
    switch (cc) {
    case 1: state.mod_target = unit; break;
    case 7: state.volume_target = unit; break;
    case 64:
        state.sustain = value >= 64u;
        if (!state.sustain) for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i)
            if (!state.voice[i].held) release_voice(&state.voice[i]);
        break;
    case 71: state.resonance_target = .60f + unit * 1.4f; break;
    case 74: state.cutoff_target = exp2f((unit - .5f) * 4.f); break;
    case 120: synth_panic(); break;
    case 121:
        state.mod_target = 0.f; state.cutoff_target = state.resonance_target = 1.f;
        synth_control(64, 0); break;
    case 123:
        state.demo_running = 0;
        for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
            state.voice[i].held = 0;
            release_voice(&state.voice[i]);
        }
        break;
    default: break;
    }
}

static void render_frame(float *left, float *right) {
    const Patch *p = &patches[state.preset];
    state.volume += (state.volume_target - state.volume) * .002f;
    state.mod += (state.mod_target - state.mod) * .001f;
    state.cutoff += (state.cutoff_target - state.cutoff) * .001f;
    state.resonance += (state.resonance_target - state.resonance) * .001f;
    /* The triangle LFO avoids transcendental work per sample for modulation. */
    float lfo = 1.f - 4.f * fabsf(state.lfo_phase - .5f);
    state.lfo_phase += p->lfo_hz / (float)SYNTH_SAMPLE_RATE;
    if (state.lfo_phase >= 1.f) state.lfo_phase -= 1.f;
    float pitch_factor = 1.f + .00057762265f * p->lfo_cents * state.mod * lfo;
    float l = 0.f, r = 0.f;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i) {
        Voice *v = &state.voice[i];
        float vl = 0.f, vr = 0.f;
        if (v->amp.stage != ENV_IDLE) {
            float amp = env_next(&v->amp);
            float bright = env_next(&v->brightness);
            if (!v->control_count) {
                float cutoff = (p->cutoff + p->keytrack * v->pitch +
                                p->filter_depth * bright +
                                p->lfo_filter * lfo * state.mod) * state.cutoff;
                filter_coefficients(&v->filter, cutoff, p->q * state.resonance);
            }
            v->control_count = (v->control_count + 1u) % CONTROL_PERIOD;
            float da = clip(v->step_a * pitch_factor, .00001f, .40f);
            float db = clip(v->step_b * pitch_factor, .00001f, .40f);
            float width = p->pulse_width + .14f * lfo * state.mod;
            float a = oscillator(p->wave_a, v->phase_a, da, width, 1);
            float b = oscillator(p->wave_b, v->phase_b, db, width, 1);
            float input = a + (b - a) * p->blend;
            if (p->noise > 0.f) {
                float noise = (float)(random_next(&v->rng) >> 8) / 8388608.f - 1.f;
                input += noise * p->noise * bright;
            }
            float sample = filter_next(&v->filter, input) * amp * v->velocity * p->gain;
            v->phase_a += da; if (v->phase_a >= 1.f) v->phase_a -= 1.f;
            v->phase_b += db; if (v->phase_b >= 1.f) v->phase_b -= 1.f;
            vl = sample * v->pan_l; vr = sample * v->pan_r;
            if (v->amp.stage == ENV_IDLE) {
                v->filter.ic1 = v->filter.ic2 = 0.f;
            }
        }
        if (v->tail_frames) {
            float fade = (float)v->tail_frames / (float)STEAL_FADE;
            /* Convex replacement, not additive tails: repeated retriggers
             * cannot recursively amplify a previously captured transition. */
            vl = vl * (1.f - fade) + v->tail_l * fade;
            vr = vr * (1.f - fade) + v->tail_r * fade;
            --v->tail_frames;
        }
        v->last_l = vl; v->last_r = vr;
        l += vl; r += vr;
    }
    *left = safe_output(l * state.volume);
    *right = safe_output(r * state.volume);
}

void synth_render(float *interleaved_stereo, size_t frames) {
    if (!interleaved_stereo) return;
    for (size_t i = 0; i < frames; ++i)
        render_frame(&interleaved_stereo[i * 2], &interleaved_stereo[i * 2 + 1]);
}

void synth_demo_reset(uint32_t seed) {
    unsigned preset = state.preset;
    synth_init(seed);
    synth_set_preset(preset);
    state.demo_running = 1;
}

static void demo_notes_off(void) {
    for (unsigned i = 0; i < state.demo_note_count; ++i)
        synth_note_off(state.demo_notes[i]);
    state.demo_note_count = 0;
}

static void demo_event(void) {
    unsigned step = state.demo_step;
    unsigned inside = state.demo_position;
    static const uint8_t roots[4] = {48, 44, 51, 46};
    static const uint8_t degrees[8] = {0, 7, 12, 3, 10, 7, 3, 12};
    if (!inside) {
        uint8_t root = roots[step / 8u];
        if (state.preset == 2u) {
            if ((step % 4u) == 0u) {
                demo_notes_off();
                state.demo_note_count = 3;
                state.demo_notes[0] = root;
                state.demo_notes[1] = (uint8_t)(root + 3u);
                state.demo_notes[2] = (uint8_t)(root + 7u);
                for (unsigned j = 0; j < 3; ++j)
                    synth_note_on(state.demo_notes[j], (uint8_t)(78u + j * 7u));
            }
        } else {
            demo_notes_off();
            unsigned offset = state.preset == 0u ? 0u : 12u;
            state.demo_notes[0] = (uint8_t)(root + degrees[step % 8u] + offset);
            state.demo_note_count = 1;
            synth_note_on(state.demo_notes[0], (uint8_t)(76u + ((step * 11u) % 48u)));
        }
        /* Slow, repeatable expression, independent of caller block size. */
        synth_control(1, (uint8_t)(20u + (step % 8u) * 10u));
        synth_control(74, (uint8_t)(48u + (step % 8u) * 5u));
    }
    if (inside == 9000u && (state.preset != 2u || (step % 4u) == 3u))
        demo_notes_off();
}

void synth_demo_render(float *interleaved_stereo, size_t frames) {
    if (!interleaved_stereo) return;
    if (!state.demo_running) { synth_render(interleaved_stereo, frames); return; }
    for (size_t i = 0; i < frames; ++i) {
        demo_event();
        render_frame(&interleaved_stereo[2 * i], &interleaved_stereo[2 * i + 1]);
        /* Bounded counters avoid 64-bit division in the audio hot path. */
        if (++state.demo_position == 12000u) {
            state.demo_position = 0;
            state.demo_step = (state.demo_step + 1u) & 31u;
        }
    }
}

size_t synth_state_bytes(void) { return sizeof(state); }

unsigned synth_active_voices(void) {
    unsigned count = 0;
    for (unsigned i = 0; i < SYNTH_MAX_VOICES; ++i)
        if (state.voice[i].amp.stage != ENV_IDLE || state.voice[i].tail_frames) ++count;
    return count;
}

#ifdef SYNTH_TEST
float synth_test_oscillator(unsigned waveform, float phase, float increment,
                           float pulse_width, int corrected) {
    return oscillator(waveform, phase, increment, pulse_width, corrected);
}

void synth_test_filter_impulse(float cutoff, float q, float *output, size_t count) {
    Filter filter = {0};
    filter_coefficients(&filter, cutoff, q);
    for (size_t i = 0; i < count; ++i) output[i] = filter_next(&filter, i == 0 ? 1.f : 0.f);
}

void synth_test_envelope(float attack, float decay, float sustain, float release,
                         size_t off_frame, float *output, size_t count) {
    Envelope e;
    env_start(&e, attack, decay, sustain, release);
    for (size_t i = 0; i < count; ++i) {
        if (i == off_frame) env_release(&e);
        output[i] = env_next(&e);
    }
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
